import torch
import torch.nn.functional as F


_BLOCK_SAMPLES = 262_144
_FFT_SIZE = 1024
_HOP_SAMPLES = 256
_NEIGHBORHOOD_RADIUS = 4
_MINIMUM_MIX = 0.25
_WEAK_SIGNAL_POWER_RATIO = 0.01
_TRUE_PEAK_PHASES = 8
_TRUE_PEAK_RADIUS = 16


def mix_adaptively(audio, restored, strength):
    """Mix the model's correction with a local time-frequency weight."""
    window = torch.hann_window(_FFT_SIZE, dtype=audio.dtype, device=audio.device)
    neighborhood = 2 * _NEIGHBORHOOD_RADIUS + 1
    # Include every analysis frame used for the block, including the frames
    # reached by smoothing. The block and context align with the STFT hop.
    context = _FFT_SIZE + _HOP_SAMPLES * _NEIGHBORHOOD_RADIUS
    total_samples = audio.shape[-1]
    output = torch.empty_like(audio)

    for start in range(0, total_samples, _BLOCK_SAMPLES):
        end = min(start + _BLOCK_SAMPLES, total_samples)
        read_start = max(0, start - context)
        read_end = min(total_samples, end + context)
        original_spectrum = torch.stft(
            audio[0, :, read_start:read_end],
            _FFT_SIZE,
            _HOP_SAMPLES,
            window=window,
            pad_mode="constant",
            return_complex=True,
        )
        restored_spectrum = torch.stft(
            restored[0, :, read_start:read_end],
            _FFT_SIZE,
            _HOP_SAMPLES,
            window=window,
            pad_mode="constant",
            return_complex=True,
        )
        original_power = F.avg_pool2d(
            original_spectrum.abs().square(),
            neighborhood,
            stride=1,
            padding=_NEIGHBORHOOD_RADIUS,
            count_include_pad=False,
        )
        restored_power = F.avg_pool2d(
            restored_spectrum.abs().square(),
            neighborhood,
            stride=1,
            padding=_NEIGHBORHOOD_RADIUS,
            count_include_pad=False,
        )
        # Use more correction when the input has residual energy in a band
        # and Apollo predicts more. For near-empty bands, mix conservatively
        # because the input offers little evidence for the generated detail.
        deficit = (restored_power - original_power).clamp_min_(0)
        deficit /= (restored_power + original_power).clamp_min_(1e-8)
        support = original_power / (
            original_power + _WEAK_SIGNAL_POWER_RATIO * restored_power
        ).clamp_min_(1e-8)
        weight = strength * (_MINIMUM_MIX + (1 - _MINIMUM_MIX) * deficit * support)
        correction = torch.istft(
            weight * (restored_spectrum - original_spectrum),
            _FFT_SIZE,
            _HOP_SAMPLES,
            window=window,
            length=read_end - read_start,
        )
        output[0, :, start:end] = (
            audio[0, :, start:end] + correction[:, start - read_start : end - read_start]
        )

    return output


def estimate_true_peak(audio):
    """Estimate inter-sample peaks with 8× windowed-sinc interpolation."""
    # Evaluate the seven fractional phases separately. The original samples
    # provide the eighth phase. See ITU-R BS.1770-5, Annex 2.
    radius = _TRUE_PEAK_RADIUS
    offsets = torch.arange(1 - radius, radius + 1, dtype=audio.dtype, device=audio.device)
    phases = torch.arange(1, _TRUE_PEAK_PHASES, dtype=audio.dtype, device=audio.device)
    positions = offsets - phases[:, None] / _TRUE_PEAK_PHASES
    kernels = torch.sinc(positions) * torch.cos(torch.pi * positions / (2 * radius)).square()
    kernels = (kernels / kernels.sum(dim=-1, keepdim=True)).unsqueeze(1)

    total_samples = audio.shape[-1]
    peak = audio.new_zeros(())
    for start in range(0, total_samples, _BLOCK_SAMPLES):
        end = min(start + _BLOCK_SAMPLES, total_samples)
        left = start - radius + 1
        right = end + radius
        read_start = max(0, left)
        read_end = min(total_samples, right)
        region = audio[..., read_start:read_end].reshape(-1, 1, read_end - read_start)
        region = F.pad(region, (read_start - left, right - read_end))
        interpolated = F.conv1d(region, kernels)
        peak = torch.maximum(peak, interpolated.abs().amax())
        peak = torch.maximum(peak, audio[..., start:end].abs().amax())

    return peak.item()
