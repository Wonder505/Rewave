# Adapted from Apollo by Kai Li and Yi Luo / Look2Hear (CC BY-SA 4.0).
# Changes and attribution: THIRD_PARTY_NOTICES.md
import argparse
from contextlib import nullcontext
import hashlib
import math
from pathlib import Path
from threading import Lock

from huggingface_hub import hf_hub_download
import numpy as np
import soundfile as sf
import torch
import torch.nn.functional as F

import look2hear.models
from look2hear.audio_quality import estimate_true_peak, mix_adaptively


SAMPLE_RATE = 44_100
DEVICE_CHOICES = ("auto", "cuda", "mps", "cpu")
OFFICIAL_CHECKPOINT = "JusperLee/Apollo"
# The exact published weights: a fixed revision, verified before loading.
OFFICIAL_REVISION = "c68bd80fdd9c0d93d2f4a833cb154624f660a561"
OFFICIAL_SHA256 = "99d9af7f1ff20e63c393035513a655392818d66b4d7fc23d658175c1f15e8d76"
LOCAL_CHECKPOINT_SUFFIXES = {".bin", ".ckpt", ".pt", ".pth"}
DEFAULT_STRENGTH = 70.0
DEFAULT_PEAK_DBFS = -1.0
DEFAULT_PEAK_DBTP = -1.0
DEFAULT_CHUNK_PAD_SECONDS = 0.5


def select_device(requested):
    """Resolve an inference device, preferring CUDA, then MPS, then CPU."""
    if requested == "auto":
        if torch.cuda.is_available():
            return torch.device("cuda")
        if torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")

    if requested == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but is not available.")
    if requested == "mps" and not torch.backends.mps.is_available():
        raise RuntimeError("MPS was requested but is not available.")
    return torch.device(requested)


class ChecksumError(ValueError):
    """The checkpoint is not the file it should be."""


_verified = set()
_verified_lock = Lock()


def verify_checkpoint(path, expected_sha256, *, force=False):
    """Raise unless the file has the expected SHA-256; remembers good files."""
    path = Path(path)
    status = path.stat()
    key = (str(path.resolve()), status.st_size, status.st_mtime_ns, expected_sha256)
    with _verified_lock:
        if key in _verified and not force:
            return path
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != expected_sha256:
        raise ChecksumError(f"Checkpoint checksum mismatch: {path}")
    with _verified_lock:
        _verified.add(key)
    return path


def resolve_checkpoint(reference):
    """Resolve the official remote checkpoint or an existing local file."""
    reference = str(reference)
    if reference == OFFICIAL_CHECKPOINT:
        path = Path(
            hf_hub_download(
                repo_id=OFFICIAL_CHECKPOINT,
                filename="pytorch_model.bin",
                revision=OFFICIAL_REVISION,
            )
        )
        return verify_checkpoint(path, OFFICIAL_SHA256)

    path = Path(reference).expanduser()
    if path.is_file():
        return path
    if path.exists():
        raise IsADirectoryError(f"Checkpoint must be a file, not a directory: {path}")
    if (
        path.suffix.lower() in LOCAL_CHECKPOINT_SUFFIXES
        or path.is_absolute()
        or reference.startswith(("./", "../", "~/"))
    ):
        raise FileNotFoundError(f"Local checkpoint not found: {path}")
    raise ValueError(
        "Unsupported checkpoint source. Use JusperLee/Apollo or an existing "
        "local checkpoint file."
    )


IO_BLOCK_SAMPLES = 1 << 20


def load_audio(file_path):
    # SoundFile uses [samples, channels]; Apollo uses [batch, channels, samples].
    # Read block by block straight into that layout: no second full-size copy.
    with sf.SoundFile(file_path) as reader:
        sample_rate = reader.samplerate
        if sample_rate != SAMPLE_RATE:
            raise ValueError(
                f"Apollo expects {SAMPLE_RATE} Hz audio, got {sample_rate} Hz."
            )
        audio = np.empty((reader.channels, reader.frames), dtype=np.float32)
        position = 0
        for block in reader.blocks(IO_BLOCK_SAMPLES, dtype="float32", always_2d=True):
            end = position + len(block)
            if end > audio.shape[1]:  # Some decoders only estimate the length.
                grown = np.empty((audio.shape[0], max(end, 2 * audio.shape[1])), dtype=np.float32)
                grown[:, :position] = audio[:, :position]
                audio = grown
            audio[:, position:end] = block.T
            position = end
    if position != audio.shape[1]:
        audio = np.ascontiguousarray(audio[:, :position])
    if audio.shape[0] == 0 or audio.shape[1] == 0:
        raise ValueError("Input audio must contain at least one sample and channel.")
    if not np.isfinite(audio).all():
        raise ValueError("Input audio contains NaN or infinite values.")
    return torch.from_numpy(audio).unsqueeze(0), sample_rate


def save_audio(file_path, audio, sample_rate):
    output_path = Path(file_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    audio = audio.detach().squeeze(0).to("cpu")
    with sf.SoundFile(output_path, "w", sample_rate, audio.shape[0], subtype="FLOAT") as writer:
        for start in range(0, audio.shape[-1], IO_BLOCK_SAMPLES):
            writer.write(audio[:, start : start + IO_BLOCK_SAMPLES].T.numpy())


def resolve_chunking(chunk_seconds, overlap_seconds, chunk_pad_seconds=None):
    """Convert optional chunk settings to samples and validate crossfades."""
    if chunk_seconds is None:
        return None, 0, 0
    if chunk_pad_seconds is None:
        chunk_pad_seconds = DEFAULT_CHUNK_PAD_SECONDS
    if not np.isfinite(chunk_seconds) or chunk_seconds <= 0:
        raise ValueError("Chunk duration must be a positive finite number.")
    if not np.isfinite(overlap_seconds) or overlap_seconds < 0:
        raise ValueError("Overlap duration must be a non-negative finite number.")
    if not np.isfinite(chunk_pad_seconds) or chunk_pad_seconds < 0:
        raise ValueError("Chunk pad duration must be a non-negative finite number.")

    chunk_samples = int(round(chunk_seconds * SAMPLE_RATE))
    overlap_samples = int(round(overlap_seconds * SAMPLE_RATE))
    chunk_pad_samples = int(round(chunk_pad_seconds * SAMPLE_RATE))
    if chunk_samples < 1:
        raise ValueError("Chunk duration is shorter than one sample.")
    if overlap_samples * 2 > chunk_samples:
        raise ValueError("Overlap duration must not exceed half the chunk duration.")
    return chunk_samples, overlap_samples, chunk_pad_samples


def validate_chunk_batch_size(chunk_batch_size):
    """Require a fixed positive number of chunks per model forward pass."""
    if (
        isinstance(chunk_batch_size, bool)
        or not isinstance(chunk_batch_size, int)
        or chunk_batch_size < 1
    ):
        raise ValueError("Chunk batch size must be a positive integer.")
    return chunk_batch_size


def chunk_starts(total_samples, chunk_samples, overlap_samples):
    """Return starts that cover the signal without a redundant final chunk."""
    hop_samples = chunk_samples - overlap_samples
    starts = [0]
    while starts[-1] + chunk_samples < total_samples:
        starts.append(starts[-1] + hop_samples)
    return starts


def crossfade_weights(length, overlap_samples, fade_in, fade_out, dtype):
    """Create linear edge weights for normalized overlap-add."""
    weights = torch.ones(length, dtype=dtype)
    fade_samples = min(overlap_samples, length)
    if fade_samples:
        if fade_samples == 1:
            ramp = torch.full((1,), 0.5, dtype=dtype)
        else:
            ramp = torch.linspace(0.0, 1.0, fade_samples, dtype=dtype)
        if fade_in:
            weights[:fade_samples] = ramp
        if fade_out:
            weights[-fade_samples:] = torch.flip(ramp, dims=(0,))
    return weights.view(1, 1, -1)


def run_model(
    model,
    audio,
    device,
    chunk_samples=None,
    overlap_samples=0,
    chunk_batch_size=1,
    chunk_pad_samples=0,
    *,
    on_progress=None,
    on_chunk=None,
):
    """Run full-file or batched normalized overlap-add chunked inference.

    Each chunk is inferred with `chunk_pad_samples` of surrounding audio per
    side, discarded from the output, because model output is wrong near the
    edges of its input.
    """
    chunk_batch_size = validate_chunk_batch_size(chunk_batch_size)

    total_samples = audio.shape[-1]

    def report(completed, count, samples):
        if on_progress is not None:
            on_progress(completed / count)
        if on_chunk is not None:
            on_chunk(completed, count, samples, total_samples)

    if chunk_samples is None or total_samples <= chunk_samples + 2 * chunk_pad_samples:
        output = model(audio.to(device)).detach().to("cpu")
        report(1, 1, total_samples)
        return output

    output_sum = torch.zeros_like(audio, device="cpu")
    weight_sum = torch.zeros((1, 1, total_samples), dtype=audio.dtype)
    starts = chunk_starts(total_samples, chunk_samples, overlap_samples)
    padded_chunk_samples = chunk_samples + 2 * chunk_pad_samples

    for batch_start in range(0, len(starts), chunk_batch_size):
        batch_starts = starts[batch_start : batch_start + chunk_batch_size]
        batch_chunks = []
        valid_lengths = []
        batch_padded_starts = []
        for start in batch_starts:
            end = min(start + chunk_samples, total_samples)
            valid_samples = end - start
            # Real audio pads each side. The file's own edges take none:
            # the first padded chunk begins at the file start and the last
            # ends at the file end, extending further left instead —
            # padding with silence measurably degrades the output near it.
            padded_start = max(0, start - chunk_pad_samples)
            if chunk_pad_samples:
                padded_start = min(padded_start, total_samples - padded_chunk_samples)
            chunk = audio[..., padded_start : padded_start + padded_chunk_samples]
            if chunk.shape[-1] < padded_chunk_samples:
                chunk = F.pad(chunk, (0, padded_chunk_samples - chunk.shape[-1]))
            batch_chunks.append(chunk)
            valid_lengths.append(valid_samples)
            batch_padded_starts.append(padded_start)

        chunk_batch = torch.cat(batch_chunks, dim=0)
        batch_output = model(chunk_batch.to(device)).detach().to("cpu")
        expected_shape = (len(batch_starts), audio.shape[1])
        if batch_output.ndim != 3 or batch_output.shape[:2] != expected_shape:
            raise RuntimeError(
                "Chunk output must preserve the input batch and channel dimensions."
            )
        if batch_output.shape[-1] < padded_chunk_samples:
            raise RuntimeError(
                "Chunk output is shorter than the corresponding input segment."
            )

        for offset, (start, valid_samples, padded_start) in enumerate(
            zip(batch_starts, valid_lengths, batch_padded_starts)
        ):
            end = start + valid_samples
            valid_start = start - padded_start
            chunk_output = batch_output[
                offset : offset + 1, ..., valid_start : valid_start + valid_samples
            ]
            index = batch_start + offset
            weights = crossfade_weights(
                valid_samples,
                overlap_samples,
                fade_in=index > 0,
                fade_out=index < len(starts) - 1,
                dtype=audio.dtype,
            )
            output_sum[..., start:end] += chunk_output * weights
            weight_sum[..., start:end] += weights
        report(batch_start + len(batch_starts), len(starts), min(batch_starts[-1] + chunk_samples, total_samples))

    if torch.any(weight_sum <= 0):
        raise RuntimeError("Chunk overlap-add left uncovered output samples.")
    return output_sum.div_(weight_sum)


def apply_peak_headroom(audio, ceiling_db, *, true_peak=False, in_place=False):
    """Apply one gain to the entire file when its peak exceeds the ceiling."""
    if ceiling_db is None:
        return audio

    if true_peak:
        peak = estimate_true_peak(audio)
    else:
        minimum, maximum = torch.aminmax(audio)
        peak = max(-minimum.item(), maximum.item())
    if not math.isfinite(peak):
        raise RuntimeError("Output audio contains NaN or infinite values.")

    ceiling = 10 ** (ceiling_db / 20)
    if peak <= ceiling:
        return audio
    return audio.mul_(ceiling / peak) if in_place else audio * (ceiling / peak)


_model_cache = {}
_model_lock = Lock()


def load_model(checkpoint_path, device, *, reuse=False):
    """Build Apollo from a checkpoint; optionally keep the last model loaded."""
    status = checkpoint_path.stat()
    key = (str(checkpoint_path.resolve()), status.st_size, status.st_mtime_ns, str(device))
    with _model_lock:
        if reuse and key in _model_cache:
            return _model_cache[key]
        model = look2hear.models.BaseModel.from_pretrain(
            str(checkpoint_path),
            sr=SAMPLE_RATE,
            win=20,
            feature_dim=256,
            layer=6,
        ).to(device).eval()
        if reuse:
            _model_cache.clear()
            _model_cache[key] = model
        return model


def run_inference(
    input_wav,
    output_wav,
    checkpoint,
    requested_device="auto",
    chunk_seconds=None,
    overlap_seconds=1.0,
    chunk_batch_size=1,
    chunk_pad_seconds=None,
    *,
    strength=DEFAULT_STRENGTH,
    peak_dbfs=DEFAULT_PEAK_DBFS,
    adaptive=False,
    peak_dbtp=None,
    on_progress=None,
    on_chunk=None,
    fp16=False,
    expected_sha256=None,
    reuse_model=False,
):
    input_path = Path(input_wav)
    output_path = Path(output_wav)
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Input and output paths must be different.")
    if output_path.exists() and input_path.samefile(output_path):
        raise ValueError("Input and output paths must not reference the same file.")

    chunk_samples, overlap_samples, chunk_pad_samples = resolve_chunking(
        chunk_seconds, overlap_seconds, chunk_pad_seconds
    )
    chunk_batch_size = validate_chunk_batch_size(chunk_batch_size)
    if not math.isfinite(strength) or not 0 <= strength <= 100:
        raise ValueError("Strength must be a finite percentage from 0 to 100.")
    peak_ceiling = peak_dbtp if peak_dbtp is not None else peak_dbfs
    if peak_ceiling is not None and (not math.isfinite(peak_ceiling) or peak_ceiling > 0):
        raise ValueError("Peak ceiling must be a finite value at or below 0 dB.")

    device = torch.device("cpu") if strength == 0 else select_device(requested_device)
    audio, sample_rate = load_audio(input_path)
    output = audio
    if strength > 0:
        checkpoint_path = resolve_checkpoint(checkpoint)
        if expected_sha256 is not None:
            verify_checkpoint(checkpoint_path, expected_sha256)
        model = load_model(checkpoint_path, device, reuse=reuse_model)
        with torch.inference_mode():
            precision = torch.autocast("cuda", dtype=torch.float16) if fp16 and device.type == "cuda" else nullcontext()
            with precision:
                output = run_model(
                    model,
                    audio,
                    device,
                    chunk_samples=chunk_samples,
                    overlap_samples=overlap_samples,
                    chunk_batch_size=chunk_batch_size,
                    chunk_pad_samples=chunk_pad_samples,
                    on_progress=on_progress,
                    on_chunk=on_chunk,
                )
            if output.untyped_storage().data_ptr() == audio.untyped_storage().data_ptr():
                output = output.clone()  # The in-place steps below must not touch the input.
            if output.shape != audio.shape:
                raise RuntimeError("Model output must preserve the input shape.")
            if adaptive:
                output = mix_adaptively(audio, output, strength / 100)
            elif strength < 100:
                # In place: audio + (output - audio) * strength, no extra copy.
                output = output.sub_(audio).mul_(strength / 100).add_(audio)

    with torch.inference_mode():
        output = apply_peak_headroom(
            output, peak_ceiling, true_peak=peak_dbtp is not None, in_place=True
        )
    save_audio(output_path, output, sample_rate)
    return device


def main():
    parser = argparse.ArgumentParser(description="Audio Inference Script")
    parser.add_argument(
        "--in_wav", type=Path, required=True, help="Path to input WAV file"
    )
    parser.add_argument(
        "--out_wav", type=Path, required=True, help="Path to output WAV file"
    )
    parser.add_argument(
        "--checkpoint",
        default=OFFICIAL_CHECKPOINT,
        help="JusperLee/Apollo or an existing local checkpoint file",
    )
    parser.add_argument(
        "--device",
        choices=DEVICE_CHOICES,
        default="auto",
        help="Inference device (auto prefers CUDA, then MPS, then CPU)",
    )
    parser.add_argument(
        "--chunk-seconds",
        type=float,
        default=None,
        help="Optional chunk duration for long audio; disabled by default",
    )
    parser.add_argument(
        "--overlap-seconds",
        type=float,
        default=1.0,
        help="Chunk crossfade duration (default: 1.0; at most half a chunk)",
    )
    parser.add_argument(
        "--chunk-pad-seconds",
        type=float,
        help=f"Context per chunk edge in seconds (default: {DEFAULT_CHUNK_PAD_SECONDS}; 0 disables)",
    )
    parser.add_argument(
        "--chunk-batch-size",
        type=int,
        default=1,
        help="Chunks per model forward pass (default: 1; higher uses more memory)",
    )
    parser.add_argument(
        "--strength",
        type=float,
        default=DEFAULT_STRENGTH,
        help="Apollo mix in percent, 0 to 100 (default: %(default)g)",
    )
    parser.add_argument(
        "--adaptive",
        action="store_true",
        help="Vary the mix over time and frequency, up to the requested strength",
    )
    peak_group = parser.add_mutually_exclusive_group()
    peak_group.add_argument(
        "--peak-dbtp",
        type=float,
        help=f"True peak ceiling in dBTP (default: {DEFAULT_PEAK_DBTP:g})",
    )
    peak_group.add_argument(
        "--peak-dbfs",
        type=float,
        help="Use a sample peak ceiling in dBFS",
    )
    peak_group.add_argument(
        "--no-peak-limit",
        action="store_true",
        help="Disable output level adjustment",
    )
    args = parser.parse_args()
    peak_dbtp = args.peak_dbtp
    if peak_dbtp is None and args.peak_dbfs is None and not args.no_peak_limit:
        peak_dbtp = DEFAULT_PEAK_DBTP

    try:
        device = run_inference(
            args.in_wav,
            args.out_wav,
            args.checkpoint,
            args.device,
            args.chunk_seconds,
            args.overlap_seconds,
            args.chunk_batch_size,
            args.chunk_pad_seconds,
            strength=args.strength,
            peak_dbfs=args.peak_dbfs,
            adaptive=args.adaptive,
            peak_dbtp=peak_dbtp,
        )
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"Inference completed on {device}: {args.out_wav}")


if __name__ == "__main__":
    main()
