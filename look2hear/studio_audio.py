import base64
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import numpy as np
import soundfile as sf

from look2hear.studio_i18n import tr


BANDS = ((0, 4000), (4000, 8000), (8000, 12000), (12000, 16000), (16000, 22051))
SPECTRUM_FLOOR = -90.0
SPECTRUM_TOP = -12.0
BLOCK = 65536
DEPTHS = {"16": "PCM_16", "24": "PCM_24", "float": "FLOAT"}
MIME = {"wav": "audio/wav", "flac": "audio/flac", "mp3": "audio/mpeg"}
CONTAINERS = {".wav": "wav", ".mp3": "mp3", ".m4a": "mov", ".flac": "flac"}


def source_metadata(path, normalized, name):
    """Describe the uploaded file. Best effort: never fails the restoration."""
    info = sf.info(normalized)
    rate, seconds = info.samplerate, info.duration
    try:
        original = sf.info(path)
        rate, seconds = original.samplerate, original.duration
    except sf.LibsndfileError:
        try:
            import av

            container = CONTAINERS.get(Path(path).suffix.lower())
            with av.open(str(path), format=container, options={"protocol_whitelist": "file"}) as media:
                stream = media.streams.audio[0]
                rate = stream.rate
                if stream.duration is not None:
                    seconds = float(stream.duration * stream.time_base)
        except ImportError:
            executable = shutil.which("ffprobe")
            if executable:
                try:
                    result = subprocess.run(
                        [executable, "-v", "error", "-select_streams", "a:0", "-show_entries",
                         "stream=sample_rate", "-of", "default=nokey=1:noprint_wrappers=1", str(path)],
                        capture_output=True, text=True, timeout=30,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    if result.stdout.strip().isdigit():
                        rate = int(result.stdout.strip())
                except (OSError, subprocess.SubprocessError):
                    pass
        except Exception:
            pass  # The decoded audio already has what processing needs.
    return {"format": Path(name).suffix[1:].upper(), "rate": rate, "duration": seconds, "channels": info.channels,
            "bitrate": round(path.stat().st_size * 8 / seconds / 1000) if seconds else None}


def scan_audio(path, check):
    """Envelope and sample peak over the entire track, using bounded reads."""
    peaks = []
    with sf.SoundFile(path) as reader:
        boundaries = np.linspace(0, len(reader), min(420, len(reader)) + 1, dtype=int)
        for count in np.diff(boundaries):
            check()
            peak = 0.0
            while count:
                amount = min(count, BLOCK)
                samples = reader.read(amount, dtype="float32", always_2d=True)
                peak = max(peak, float(np.abs(samples).max(initial=0)))
                count -= amount
            peaks.append(peak)
    peak = max(peaks, default=0.0)
    return {"wave": [round(min(peak, 1.0), 4) for peak in peaks],
            "peak": round(20 * float(np.log10(peak)), 2) if peak > 0 else None}


def spectrogram_pair(source, restored, check):
    fft_size, hop, rows = 2048, 1024, 128
    window = np.hanning(fft_size).astype(np.float32)
    with sf.SoundFile(source) as before, sf.SoundFile(restored) as after:
        duration = before.frames / before.samplerate
        frames = (before.frames + hop - 1) // hop
        width = min(600, frames)
        frequencies = np.fft.rfftfreq(fft_size, 1 / before.samplerate)
        power = np.zeros((2, width, len(frequencies)), dtype=np.float32)
        counts = np.zeros(width, dtype=np.int64)
        for start in range(0, frames, 64):
            check()
            count = min(64, frames - start)
            columns = np.arange(start, start + count) * width // frames
            np.add.at(counts, columns, 1)
            for side, reader in enumerate((before, after)):
                reader.seek(start * hop)
                samples = reader.read((count - 1) * hop + fft_size, dtype="float32", always_2d=True, fill_value=0)
                segments = np.lib.stride_tricks.sliding_window_view(samples, fft_size, axis=0)[::hop]
                spectrum = np.fft.rfft(segments * window, axis=-1) * (2.0 / window.sum())
                np.add.at(power[side], columns, (np.abs(spectrum) ** 2).mean(axis=1))
        power /= counts[None, :, None]

    # Identical colour scale and sample positions for both images.
    grouped = power[..., :1024].reshape(2, width, rows, -1).max(axis=-1)
    db = np.clip(10 * np.log10(np.maximum(grouped, 1e-12)), SPECTRUM_FLOOR, SPECTRUM_TOP)
    pixels = ((db - SPECTRUM_FLOOR) * (255 / (SPECTRUM_TOP - SPECTRUM_FLOOR))).astype(np.uint8)
    images = [base64.b64encode(grid.T[::-1].tobytes()).decode("ascii") for grid in pixels]

    bands = []
    band_powers = np.empty((2, width, len(BANDS)), dtype=np.float32)
    for band, (low, high) in enumerate(BANDS):
        band_powers[..., band] = power[..., (frequencies >= low) & (frequencies < high)].sum(axis=-1)
        levels = 10 * np.log10(np.maximum(band_powers[..., band].mean(axis=1), 1e-9))
        bands.append({"low": low, "high": min(22050, high), "before": round(float(levels[0]), 1),
                      "after": round(float(levels[1]), 1), "delta": round(float(levels[1] - levels[0]), 1)})

    changes = []
    count = max(1, min(width, int(np.ceil(duration / 3))))
    edges = np.linspace(0, width, count + 1, dtype=int)
    for start, end in zip(edges[:-1], edges[1:]):
        energy = band_powers[:, start:end].mean(axis=1)
        delta = 10 * np.log10(np.maximum(energy[1], 1e-9) / np.maximum(energy[0], 1e-9))
        delta[energy.max(axis=0) < 1e-7] = 0
        band = int(np.argmax(np.abs(delta)))
        if abs(delta[band]) >= 0.3:
            changes.append({"start": start * duration / width, "end": end * duration / width, "band": band,
                            "delta": round(float(delta[band]), 1)})
    changes.sort(key=lambda item: abs(item["delta"]), reverse=True)
    return {"width": width, "height": rows, "duration": duration, "nyquist": 22050,
            "floor": SPECTRUM_FLOOR, "top": SPECTRUM_TOP, "before": images[0], "after": images[1],
            "bands": bands, "changes": changes[:5]}


def compare_reference(source, restored, reference):
    """SI-SDR improvement against a sample-aligned clean WAV."""
    with sf.SoundFile(source) as before, sf.SoundFile(restored) as after, sf.SoundFile(reference) as target:
        if target.format not in {"WAV", "WAVEX", "RF64"}:
            raise ValueError(tr("Выберите эталон в формате WAV.", "Choose a WAV file as the reference."))
        if (target.samplerate, target.frames, target.channels) != (before.samplerate, before.frames, before.channels):
            raise ValueError(tr("Эталон должен совпадать по длительности, числу каналов и частоте 44,1 кГц.",
                                "The reference must match the track's length and channels, at 44.1 kHz."))
        target_energy = 0.0
        dot = np.zeros(2, dtype=np.float64)
        energy = np.zeros(2, dtype=np.float64)
        for desired in target.blocks(blocksize=BLOCK, dtype="float64", always_2d=True):
            if not np.isfinite(desired).all():
                raise ValueError(tr("В эталоне есть некорректные отсчёты.", "The reference contains invalid samples."))
            target_energy += float(np.sum(desired * desired))
            for index, reader in enumerate((before, after)):
                actual = reader.read(len(desired), dtype="float64", always_2d=True)
                dot[index] += np.sum(actual * desired)
                energy[index] += np.sum(actual * actual)
    if target_energy <= 1e-12 or np.any(energy <= 1e-12):
        raise ValueError(tr("В тишине SI-SDR не определяется.", "SI-SDR can't be measured on silence."))
    signal = dot ** 2 / target_energy
    score = 10 * np.log10(np.maximum(signal, 1e-12) / np.maximum(energy - signal, energy * 1e-12))
    return {"before": round(float(score[0]), 2), "after": round(float(score[1]), 2),
            "delta": round(float(score[1] - score[0]), 2)}


def encode_audio(source, destination, settings, source_rate, check):
    format_name = settings["format"]
    rate = source_rate if settings["rate"] == "source" else int(settings["rate"])
    subtype = DEPTHS[settings["depth"]]
    with sf.SoundFile(source) as reader:
        if format_name == "mp3" and (reader.channels > 2 or rate not in {8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000}):
            raise ValueError(tr("Для MP3 выберите моно или стерео и поддерживаемую частоту, например 44,1 или 48 кГц.",
                                "For MP3, choose mono or stereo and a supported sample rate, like 44.1 or 48 kHz."))
        if format_name == "mp3" and rate < 32000:
            raise ValueError(tr("Для MP3 с выбранным битрейтом используйте частоту 44,1 или 48 кГц.",
                                "For MP3 at this bitrate, use 44.1 or 48 kHz."))
        if rate == reader.samplerate and format_name != "mp3":
            with sf.SoundFile(destination, "w", rate, reader.channels, format=format_name.upper(), subtype=subtype) as writer:
                for block in reader.blocks(blocksize=BLOCK, dtype="float32", always_2d=True):
                    check()
                    writer.write(block)
        else:
            try:
                import av
            except ImportError:
                export_with_ffmpeg(source, destination, settings, rate, check)
                return rate
            layout = av.AudioLayout(f"{reader.channels}c")
            resample = av.AudioResampler(format="fltp", layout=layout, rate=rate)

            def frames():
                for block in reader.blocks(blocksize=BLOCK, dtype="float32", always_2d=True):
                    check()
                    frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(block.T), format="fltp", layout=layout.name)
                    frame.sample_rate = reader.samplerate
                    yield from resample.resample(frame)
                yield from resample.resample(None)

            if format_name == "mp3":
                with av.open(str(destination), "w", format="mp3") as output:
                    stream = output.add_stream("libmp3lame", rate=rate)
                    stream.layout = layout.name
                    stream.bit_rate = int(settings["bitrate"]) * 1000
                    for frame in frames():
                        output.mux(stream.encode(frame))
                    output.mux(stream.encode(None))
            else:
                with sf.SoundFile(destination, "w", rate, reader.channels, format=format_name.upper(), subtype=subtype) as writer:
                    for frame in frames():
                        writer.write(frame.to_ndarray().T)
    return rate


def export_with_ffmpeg(source, destination, settings, rate, check):
    executable = shutil.which("ffmpeg")
    if not executable:
        raise ValueError(tr("Для перекодирования при запуске из исходников нужен FFmpeg.",
                            "Running from source needs FFmpeg to convert the file."))
    format_name = settings["format"]
    depth = settings["depth"]
    if format_name == "mp3":
        codec = ["-c:a", "libmp3lame", "-b:a", f"{settings['bitrate']}k"]
    elif format_name == "flac":
        codec = ["-c:a", "flac", "-sample_fmt", {"16": "s16", "24": "s32"}[depth], "-bits_per_raw_sample", depth]
    else:
        codec = ["-c:a", {"16": "pcm_s16le", "24": "pcm_s24le", "float": "pcm_f32le"}[depth]]
    with subprocess.Popen(
        [executable, "-nostdin", "-v", "error", "-y", "-i", str(source), "-ar", str(rate), *codec, str(destination)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        try:
            while process.poll() is None:
                check()
                try:
                    process.wait(timeout=.1)
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                process.kill()
        if process.returncode:
            raise ValueError(tr("FFmpeg не смог экспортировать файл с выбранными параметрами.",
                                "FFmpeg couldn't export the file with these settings."))


def export_name(name, settings):
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(name).stem).strip(" .") or "Rewave"
    suffix = "_enhanced" if settings["suffix"] else ""
    return f"{stem}{suffix}.{settings['format']}"


def save_to_folder(source, folder, filename, check):
    """Copy to a sibling temporary file, then publish without overwriting."""
    requested = Path(folder) / filename
    with tempfile.NamedTemporaryFile(dir=folder, prefix=".rewave-", suffix=".tmp", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            with source.open("rb") as reader:
                while block := reader.read(1024 * 1024):
                    check()
                    handle.write(block)
            handle.close()
            check()
            candidate = requested
            copy = 2
            while True:
                try:
                    if os.name == "nt":
                        temporary.rename(candidate)
                    else:
                        os.link(temporary, candidate)
                    return candidate
                except FileExistsError:
                    candidate = requested.with_stem(f"{requested.stem} ({copy})")
                    copy += 1
        finally:
            handle.close()
            temporary.unlink(missing_ok=True)
