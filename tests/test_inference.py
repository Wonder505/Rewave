# Adapted from Apollo by Kai Li and Yi Luo / Look2Hear (CC BY-SA 4.0).
# Changes and attribution: ../THIRD_PARTY_NOTICES.md
import datetime
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np
import soundfile as sf
import torch

import inference
from look2hear import audio_quality


class IdentityModel(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.anchor = torch.nn.Parameter(torch.zeros(()))
        self.input_device = None
        self.input_devices = []
        self.input_lengths = []
        self.input_batch_sizes = []

    def forward(self, audio):
        self.input_device = audio.device
        self.input_devices.append(audio.device)
        self.input_lengths.append(audio.shape[-1])
        self.input_batch_sizes.append(audio.shape[0])
        return audio


class ShortOutputModel(IdentityModel):
    def forward(self, audio):
        super().forward(audio)
        return audio[..., :-1]


class _WritesFile:
    """Pickles as a call that would create a file if it ever ran."""

    def __init__(self, path):
        self.path = path

    def __reduce__(self):
        return (Path.touch, (self.path,))


class GainModel(torch.nn.Module):
    def forward(self, audio):
        return 2 * audio


class DegradedEdgesModel(IdentityModel):
    """Identity, except both edges of every input come back wrong.

    This mimics the real model, whose output within ~0.5 s of either edge of
    its input differs from a well-placed prediction — mildly at the start,
    strongly at the end. The marker is infinity so nothing wrong can hide:
    with enough chunk padding it is sliced away before the crossfade
    arithmetic, and with none it floods through the crossfades.
    """

    MARKER = float("inf")

    def __init__(self, degraded_samples):
        super().__init__()
        self.degraded_samples = degraded_samples

    def forward(self, audio):
        audio = super().forward(audio).clone()
        audio[..., : self.degraded_samples] = self.MARKER
        audio[..., -self.degraded_samples :] = self.MARKER
        return audio


class DeviceSelectionTests(unittest.TestCase):
    @mock.patch.object(torch.backends.mps, "is_available", return_value=True)
    @mock.patch.object(torch.cuda, "is_available", return_value=True)
    def test_auto_prefers_cuda_over_mps(self, cuda_available, mps_available):
        self.assertEqual(inference.select_device("auto"), torch.device("cuda"))

    @mock.patch.object(torch.backends.mps, "is_available", return_value=True)
    @mock.patch.object(torch.cuda, "is_available", return_value=False)
    def test_auto_uses_mps_when_cuda_is_unavailable(
        self, cuda_available, mps_available
    ):
        self.assertEqual(inference.select_device("auto"), torch.device("mps"))

    @mock.patch.object(torch.backends.mps, "is_available", return_value=False)
    @mock.patch.object(torch.cuda, "is_available", return_value=False)
    def test_auto_falls_back_to_cpu(self, cuda_available, mps_available):
        self.assertEqual(inference.select_device("auto"), torch.device("cpu"))

    @mock.patch.object(torch.cuda, "is_available", return_value=False)
    def test_explicit_unavailable_cuda_fails(self, cuda_available):
        with self.assertRaisesRegex(RuntimeError, "CUDA was requested"):
            inference.select_device("cuda")

    @mock.patch.object(torch.backends.mps, "is_available", return_value=False)
    def test_explicit_unavailable_mps_fails(self, mps_available):
        with self.assertRaisesRegex(RuntimeError, "MPS was requested"):
            inference.select_device("mps")


class InferenceTests(unittest.TestCase):
    def test_official_checkpoint_downloads_from_trusted_repository(self):
        with mock.patch.object(
            inference,
            "hf_hub_download",
            return_value="/cache/pytorch_model.bin",
        ) as download, mock.patch.object(
            inference, "verify_checkpoint", side_effect=lambda path, digest: path
        ) as verify:
            path = inference.resolve_checkpoint(inference.OFFICIAL_CHECKPOINT)

        self.assertEqual(path, Path("/cache/pytorch_model.bin"))
        download.assert_called_once_with(
            repo_id=inference.OFFICIAL_CHECKPOINT,
            filename="pytorch_model.bin",
            revision=inference.OFFICIAL_REVISION,
        )
        verify.assert_called_once_with(path, inference.OFFICIAL_SHA256)

    def test_official_checkpoint_must_match_its_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            tampered = Path(directory) / "pytorch_model.bin"
            tampered.write_bytes(b"not the published weights")
            with mock.patch.object(inference, "hf_hub_download", return_value=str(tampered)):
                with self.assertRaises(inference.ChecksumError):
                    inference.resolve_checkpoint(inference.OFFICIAL_CHECKPOINT)
            digest = hashlib.sha256(tampered.read_bytes()).hexdigest()
            self.assertEqual(inference.verify_checkpoint(tampered, digest), tampered)

    def test_checkpoint_metadata_loads_without_running_pickled_code(self):
        from look2hear.models.base_model import CheckpointError, load_checkpoint

        with tempfile.TemporaryDirectory() as directory:
            # The published file stores an OmegaConf config and a TorchVersion
            # beside the weights. Objects like these load as inert placeholders.
            metadata = {"created": datetime.date(2024, 9, 12), "torch_version": torch.__version__}
            try:
                from omegaconf import OmegaConf
            except ImportError:
                pass  # No longer a dependency; covered when installed.
            else:
                metadata["model_args"] = OmegaConf.create({"sr": 44100, "win": 20})
            checkpoint = Path(directory) / "apollo.bin"
            torch.save({"model_name": "Apollo", "state_dict": {"weight": torch.ones(2)}, "infos": metadata},
                       checkpoint)
            loaded = load_checkpoint(checkpoint)
            self.assertTrue(torch.equal(loaded["state_dict"]["weight"], torch.ones(2)))

            marker = Path(directory) / "executed"
            hostile = Path(directory) / "hostile.pt"
            torch.save({"model_name": "Apollo", "state_dict": {"weight": torch.ones(2)},
                        "payload": _WritesFile(marker)}, hostile)
            with self.assertRaises(CheckpointError):
                load_checkpoint(hostile)
            self.assertFalse(marker.exists())

    def test_reused_model_is_loaded_once_per_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = root / "checkpoint.bin"
            checkpoint.touch()
            sf.write(root / "input.wav", np.zeros((512, 1), dtype=np.float32), inference.SAMPLE_RATE)
            with mock.patch.object(
                inference.look2hear.models.BaseModel, "from_pretrain", return_value=IdentityModel()
            ) as load:
                for index in range(2):
                    inference.run_inference(root / "input.wav", root / f"out{index}.wav", checkpoint,
                                            "cpu", reuse_model=True)
            self.assertEqual(load.call_count, 1)
            inference._model_cache.clear()

    def test_existing_local_checkpoint_is_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "model.pth"
            checkpoint.touch()
            self.assertEqual(inference.resolve_checkpoint(checkpoint), checkpoint)

    def test_arbitrary_hugging_face_repository_is_rejected(self):
        for reference in ("someone/model", "someone/model.v2"):
            with self.subTest(reference=reference), mock.patch.object(
                inference, "hf_hub_download"
            ) as download:
                with self.assertRaisesRegex(ValueError, "Unsupported checkpoint"):
                    inference.resolve_checkpoint(reference)
                download.assert_not_called()

    def test_missing_local_checkpoint_has_clear_error(self):
        with self.assertRaisesRegex(FileNotFoundError, "Local checkpoint not found"):
            inference.resolve_checkpoint("models/missing.pth")

    def test_checkpoint_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(IsADirectoryError, "must be a file"):
                inference.resolve_checkpoint(directory)

    def test_cpu_inference_preserves_input_and_audio_shape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            output_path = root / "output.wav"
            checkpoint_path = root / "checkpoint.bin"
            checkpoint_path.touch()

            samples = np.linspace(-0.5, 0.5, inference.SAMPLE_RATE)
            stereo = np.stack((samples, -samples), axis=1).astype(np.float32)
            sf.write(input_path, stereo, inference.SAMPLE_RATE, subtype="FLOAT")
            input_digest = hashlib.sha256(input_path.read_bytes()).hexdigest()

            model = IdentityModel()
            with mock.patch.object(
                inference.look2hear.models.BaseModel,
                "from_pretrain",
                return_value=model,
            ):
                device = inference.run_inference(
                    input_path,
                    output_path,
                    checkpoint_path,
                    requested_device="cpu",
                )

            output, sample_rate = sf.read(
                output_path, dtype="float32", always_2d=True
            )
            self.assertEqual(device, torch.device("cpu"))
            self.assertEqual(model.input_device, torch.device("cpu"))
            self.assertEqual(sample_rate, inference.SAMPLE_RATE)
            self.assertEqual(output.shape, stereo.shape)
            self.assertTrue(np.isfinite(output).all())
            self.assertEqual(
                hashlib.sha256(input_path.read_bytes()).hexdigest(), input_digest
            )

    def test_strength_mix_in_full_and_chunked_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            checkpoint_path = root / "checkpoint.bin"
            checkpoint_path.touch()
            stereo = np.tile([[0.2, -0.1], [-0.15, 0.05]], (6, 1)).astype(np.float32)
            sf.write(input_path, stereo, inference.SAMPLE_RATE, subtype="FLOAT")

            settings = (
                ({}, 1.7),
                ({"adaptive": True}, 1.4778846154),
                (
                    {
                        "strength": 40,
                        "chunk_seconds": 4 / inference.SAMPLE_RATE,
                        "overlap_seconds": 1 / inference.SAMPLE_RATE,
                        "chunk_pad_seconds": 0,
                    },
                    1.4,
                ),
                ({"strength": 100, "peak_dbfs": None}, 2.0),
            )
            for options, expected_gain in settings:
                with self.subTest(options=options), mock.patch.object(
                    inference.look2hear.models.BaseModel,
                    "from_pretrain",
                    return_value=GainModel(),
                ):
                    output_path = root / "output.wav"
                    inference.run_inference(
                        input_path, output_path, checkpoint_path, "cpu", **options
                    )
                    output, _ = sf.read(output_path, dtype="float32", always_2d=True)
                    np.testing.assert_allclose(output, stereo * expected_gain, atol=1e-7)

    def test_adaptive_mix_uses_power_in_each_band_and_period(self):
        samples = torch.arange(16384)
        bass = 0.3 * torch.sin(2 * torch.pi * (samples % 128) / 128)
        treble = 0.1 * torch.sin(2 * torch.pi * (samples % 8) / 8)
        source = bass + torch.cat((torch.zeros_like(treble[:8192]), 0.5 * treble[8192:]))
        result = audio_quality.mix_adaptively(
            source.view(1, 1, -1), (0.5 * bass + treble).view(1, 1, -1), 0.7
        )[0, 0]
        first = slice(2048, 6144)
        second = slice(10240, 14336)

        def tone_gain(signal, reference, region):
            return torch.dot(signal[region], reference[region]) / reference[region].square().sum()

        self.assertAlmostEqual(tone_gain(result, bass, first).item(), 0.9125, places=3)
        self.assertAlmostEqual(tone_gain(result, treble, first).item(), 0.175, places=3)
        self.assertAlmostEqual(tone_gain(result, treble, second).item(), 0.73894, places=3)

    def test_adaptive_mix_preserves_context_across_processing_blocks(self):
        generator = torch.Generator().manual_seed(1)
        audio = torch.rand((1, 2, 8192), generator=generator)
        restored = torch.rand((1, 2, 8192), generator=generator)
        whole = audio_quality.mix_adaptively(audio, restored, 0.7)

        with mock.patch.object(audio_quality, "_BLOCK_SAMPLES", 4096):
            blocked = audio_quality.mix_adaptively(audio, restored, 0.7)

        torch.testing.assert_close(blocked, whole, rtol=0, atol=1e-6)

    def test_zero_strength_skips_the_checkpoint_but_applies_headroom(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            output_path = root / "output.wav"
            stereo = np.array([[-1.25, 0.5], [0.6, -0.7]], dtype=np.float32)
            sf.write(input_path, stereo, inference.SAMPLE_RATE, subtype="FLOAT")

            with mock.patch.object(inference, "resolve_checkpoint") as resolve:
                inference.run_inference(
                    input_path, output_path, inference.OFFICIAL_CHECKPOINT, strength=0
                )
            resolve.assert_not_called()
            output, _ = sf.read(output_path, dtype="float32", always_2d=True)

        expected_gain = 10 ** (-1 / 20) / 1.25
        np.testing.assert_allclose(output, stereo * expected_gain, atol=1e-7)

    def test_true_peak_headroom_catches_peaks_between_samples(self):
        tone = torch.tensor([0.75, 0.75, -0.75, -0.75]).repeat(1024)
        ramp = torch.linspace(0, 1, 128)
        tone[:128] *= ramp
        tone[-128:] *= ramp.flip(0)
        audio = torch.stack((tone * 0.5, tone)).unsqueeze(0)
        ceiling = 10 ** (-1 / 20)
        self.assertLess(audio.abs().max().item(), ceiling)
        peak = audio_quality.estimate_true_peak(audio)
        self.assertAlmostEqual(peak, 0.75 * np.sqrt(2), delta=0.002)
        with mock.patch.object(audio_quality, "_BLOCK_SAMPLES", 513):
            self.assertAlmostEqual(audio_quality.estimate_true_peak(audio), peak, places=6)

        leveled = inference.apply_peak_headroom(audio, -1, true_peak=True)
        torch.testing.assert_close(leveled, audio * (ceiling / peak))
        self.assertAlmostEqual(audio_quality.estimate_true_peak(leveled), ceiling, places=6)
        self.assertIs(inference.apply_peak_headroom(audio, -1), audio)

    def test_invalid_output_settings_fail_before_checkpoint_resolution(self):
        settings = (
            ({"strength": -1}, "Strength"),
            ({"strength": 101}, "Strength"),
            ({"strength": float("nan")}, "Strength"),
            ({"peak_dbfs": 1}, "Peak ceiling"),
            ({"peak_dbfs": float("-inf")}, "Peak ceiling"),
            ({"peak_dbtp": float("nan")}, "Peak ceiling"),
        )
        for options, message in settings:
            with self.subTest(options=options), mock.patch.object(
                inference, "resolve_checkpoint"
            ) as resolve:
                with self.assertRaisesRegex(ValueError, message):
                    inference.run_inference(
                        "input.wav", "output.wav", inference.OFFICIAL_CHECKPOINT, **options
                    )
                resolve.assert_not_called()

    def test_chunked_cpu_inference_preserves_samples_and_limits_chunk_size(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            output_path = root / "output.wav"
            checkpoint_path = root / "checkpoint.bin"
            checkpoint_path.touch()

            sample_count = int(inference.SAMPLE_RATE * 1.8)
            samples = np.linspace(-0.5, 0.5, sample_count, dtype=np.float32)
            stereo = np.stack((samples, -samples), axis=1)
            sf.write(input_path, stereo, inference.SAMPLE_RATE, subtype="FLOAT")
            input_digest = hashlib.sha256(input_path.read_bytes()).hexdigest()

            model = IdentityModel()
            with mock.patch.object(
                inference.look2hear.models.BaseModel,
                "from_pretrain",
                return_value=model,
            ):
                device = inference.run_inference(
                    input_path,
                    output_path,
                    checkpoint_path,
                    requested_device="cpu",
                    chunk_seconds=0.5,
                    overlap_seconds=0.1,
                    chunk_batch_size=2,
                    chunk_pad_seconds=0,
                )

            output, sample_rate = sf.read(
                output_path, dtype="float32", always_2d=True
            )
            self.assertEqual(device, torch.device("cpu"))
            self.assertEqual(sample_rate, inference.SAMPLE_RATE)
            self.assertEqual(output.shape, stereo.shape)
            np.testing.assert_allclose(output, stereo, rtol=0, atol=1e-6)
            self.assertGreater(len(model.input_lengths), 1)
            self.assertEqual(
                set(model.input_lengths), {int(inference.SAMPLE_RATE * 0.5)}
            )
            self.assertEqual(model.input_batch_sizes, [2, 2, 1])
            self.assertEqual(set(model.input_devices), {torch.device("cpu")})
            self.assertEqual(
                hashlib.sha256(input_path.read_bytes()).hexdigest(), input_digest
            )

    def test_chunk_padding_discards_degraded_input_edges(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            output_path = root / "output.wav"
            checkpoint_path = root / "checkpoint.bin"
            checkpoint_path.touch()

            sample_count = int(inference.SAMPLE_RATE * 1.8)
            samples = np.linspace(-0.5, 0.5, sample_count, dtype=np.float32)
            stereo = np.stack((samples, -samples), axis=1)
            sf.write(input_path, stereo, inference.SAMPLE_RATE, subtype="FLOAT")

            # 0.5 s chunks, 0.1 s overlap. The model degrades 0.05 s at
            # each edge of its input, and chunk padding of the same 0.05 s
            # discards exactly those samples.
            degraded_seconds = 0.05
            degraded_samples = int(degraded_seconds * inference.SAMPLE_RATE)
            model = DegradedEdgesModel(
                degraded_samples=degraded_samples
            )
            with mock.patch.object(
                inference.look2hear.models.BaseModel,
                "from_pretrain",
                return_value=model,
            ):
                inference.run_inference(
                    input_path,
                    output_path,
                    checkpoint_path,
                    requested_device="cpu",
                    chunk_seconds=0.5,
                    overlap_seconds=0.1,
                    chunk_pad_seconds=degraded_seconds,
                    strength=100,
                    peak_dbfs=None,
                )

            output, _ = sf.read(output_path, dtype="float32", always_2d=True)
            # Padding is real neighboring audio, so the first chunk starts
            # at the file start and its degraded head is kept because there
            # is nothing before the file to pad with. The check therefore
            # starts after the file's first degraded_seconds. The same
            # symmetry applies at the end of the file.
            np.testing.assert_allclose(
                output[degraded_samples:-degraded_samples],
                stereo[degraded_samples:-degraded_samples],
                rtol=0,
                atol=1e-6,
            )

    def test_unpadded_chunks_leak_degraded_edges(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            output_path = root / "output.wav"
            checkpoint_path = root / "checkpoint.bin"
            checkpoint_path.touch()

            sample_count = int(inference.SAMPLE_RATE * 1.8)
            samples = np.linspace(-0.5, 0.5, sample_count, dtype=np.float32)
            stereo = np.stack((samples, -samples), axis=1)
            sf.write(input_path, stereo, inference.SAMPLE_RATE, subtype="FLOAT")

            # The same scenario with chunk padding off: the degraded edges
            # reach the output through the overlap crossfades.
            model = DegradedEdgesModel(
                degraded_samples=int(0.05 * inference.SAMPLE_RATE)
            )
            with mock.patch.object(
                inference.look2hear.models.BaseModel,
                "from_pretrain",
                return_value=model,
            ):
                inference.run_inference(
                    input_path,
                    output_path,
                    checkpoint_path,
                    requested_device="cpu",
                    chunk_seconds=0.5,
                    overlap_seconds=0.1,
                    chunk_pad_seconds=0.0,
                    strength=100,
                    peak_dbfs=None,
                )

            output, _ = sf.read(output_path, dtype="float32", always_2d=True)
            self.assertFalse(np.isfinite(output).all())

    def test_chunk_padding_wider_than_the_hop_reproduces_the_input(self):
        """
        Regression test

        `padded_start` was `start - chunk_pad_samples` for every chunk after
        the first, which goes negative once the padding exceeds the hop, and
        makes slicing index from the end of the file

        The test reproduces the bug, it needs padding wider than the hop,
        so the file has to hold at least two chunks: 0.5 s chunks with
        a 0.1 s overlap leave a 0.4 s hop, and 0.5 s of padding exceeds it.
        The second chunk starts at 0.4 s, giving `padded_start = -0.1 s`.
        """
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            output_path = root / "output.wav"
            checkpoint_path = root / "checkpoint.bin"
            checkpoint_path.touch()

            sample_count = int(inference.SAMPLE_RATE * 1.8)
            samples = np.linspace(-0.5, 0.5, sample_count, dtype=np.float32)
            stereo = np.stack((samples, -samples), axis=1)
            sf.write(input_path, stereo, inference.SAMPLE_RATE, subtype="FLOAT")

            model = IdentityModel()
            with mock.patch.object(
                inference.look2hear.models.BaseModel,
                "from_pretrain",
                return_value=model,
            ):
                inference.run_inference(
                    input_path,
                    output_path,
                    checkpoint_path,
                    requested_device="cpu",
                    chunk_seconds=0.5,
                    overlap_seconds=0.1,
                    chunk_pad_seconds=0.5,
                )

            output, _ = sf.read(output_path, dtype="float32", always_2d=True)
            np.testing.assert_allclose(output, stereo, rtol=0, atol=1e-6)

    def test_short_input_uses_original_full_file_path(self):
        audio = torch.zeros(1, 2, inference.SAMPLE_RATE // 4)
        model = IdentityModel()

        output = inference.run_model(
            model,
            audio,
            torch.device("cpu"),
            chunk_samples=inference.SAMPLE_RATE,
            overlap_samples=inference.SAMPLE_RATE // 4,
        )

        self.assertEqual(model.input_lengths, [audio.shape[-1]])
        self.assertTrue(torch.equal(output, audio))

    def test_default_chunk_context_and_full_file_when_it_fits(self):
        chunk, overlap, pad = inference.resolve_chunking(1, 0.25)
        self.assertEqual(pad, inference.SAMPLE_RATE // 2)
        self.assertEqual(inference.resolve_chunking(1, 0.25, 0), (chunk, overlap, 0))
        audio = torch.zeros(1, 1, chunk + pad)
        model = IdentityModel()

        output = inference.run_model(
            model, audio, torch.device("cpu"), chunk, overlap, chunk_pad_samples=pad
        )

        self.assertEqual(model.input_lengths, [audio.shape[-1]])
        self.assertTrue(torch.equal(output, audio))

    def test_chunk_settings_reject_invalid_durations(self):
        invalid_settings = (
            (0, 0, "positive finite"),
            (float("inf"), 0, "positive finite"),
            (1, -0.1, "non-negative finite"),
            (1, float("nan"), "non-negative finite"),
            (1, 0.6, "half the chunk"),
        )
        for chunk_seconds, overlap_seconds, message in invalid_settings:
            with self.subTest(
                chunk_seconds=chunk_seconds, overlap_seconds=overlap_seconds
            ), self.assertRaisesRegex(ValueError, message):
                inference.resolve_chunking(chunk_seconds, overlap_seconds)

    def test_chunking_rejects_short_model_output(self):
        audio = torch.zeros(1, 2, 100)
        with self.assertRaisesRegex(RuntimeError, "shorter"):
            inference.run_model(
                ShortOutputModel(),
                audio,
                torch.device("cpu"),
                chunk_samples=60,
                overlap_samples=10,
            )

    def test_chunking_handles_a_single_sample_overlap(self):
        audio = torch.arange(8, dtype=torch.float32).reshape(1, 1, -1)
        output = inference.run_model(
            IdentityModel(), audio, torch.device("cpu"), chunk_samples=4, overlap_samples=1
        )

        torch.testing.assert_close(output, audio)

    def test_apollo_preserves_length_for_input_shorter_than_half_a_window(self):
        model = inference.look2hear.models.Apollo(
            sr=inference.SAMPLE_RATE, win=20, feature_dim=8, layer=0
        ).eval()
        audio = torch.zeros(1, 1, 64)
        with torch.inference_mode():
            output = model(audio)

        self.assertEqual(output.shape, audio.shape)
        self.assertTrue(torch.isfinite(output).all())

    def test_chunking_rejects_invalid_batch_size(self):
        audio = torch.zeros(1, 2, 100)
        for batch_size in (0, -1, 1.5, True):
            with self.subTest(batch_size=batch_size), self.assertRaisesRegex(
                ValueError, "positive integer"
            ):
                inference.run_model(
                    IdentityModel(),
                    audio,
                    torch.device("cpu"),
                    chunk_samples=60,
                    overlap_samples=10,
                    chunk_batch_size=batch_size,
                )

    def test_invalid_batch_size_fails_before_checkpoint_download(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            sf.write(
                input_path,
                np.zeros((100, 2), dtype=np.float32),
                inference.SAMPLE_RATE,
            )

            with mock.patch.object(inference, "hf_hub_download") as download:
                with self.assertRaisesRegex(ValueError, "positive integer"):
                    inference.run_inference(
                        input_path,
                        root / "output.wav",
                        inference.OFFICIAL_CHECKPOINT,
                        "cpu",
                        chunk_seconds=1,
                        overlap_seconds=0,
                        chunk_batch_size=0,
                    )
                download.assert_not_called()

    def test_refuses_to_overwrite_input(self):
        path = Path("same.wav")
        with self.assertRaisesRegex(ValueError, "must be different"):
            inference.run_inference(path, path, "checkpoint.bin", "cpu")

    def test_wrong_sample_rate_fails_before_download_or_device_transfer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            sf.write(input_path, np.zeros((100, 2), dtype=np.float32), 48_000)

            with mock.patch.object(
                inference, "hf_hub_download"
            ) as download, mock.patch.object(torch.Tensor, "to") as transfer:
                with self.assertRaisesRegex(ValueError, "expects 44100 Hz"):
                    inference.run_inference(
                        input_path,
                        root / "output.wav",
                        inference.OFFICIAL_CHECKPOINT,
                        "cpu",
                    )
                download.assert_not_called()
                transfer.assert_not_called()

    def test_refuses_hard_link_output_alias(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.wav"
            output_path = root / "output.wav"
            sf.write(
                input_path,
                np.zeros((100, 2), dtype=np.float32),
                inference.SAMPLE_RATE,
            )
            try:
                os.link(input_path, output_path)
            except OSError as error:
                self.skipTest(f"hard links are unavailable: {error}")

            with self.assertRaisesRegex(ValueError, "same file"):
                inference.run_inference(
                    input_path, output_path, "checkpoint.bin", "cpu"
                )


if __name__ == "__main__":
    unittest.main()
