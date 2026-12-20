"""
audio_renderer.py
-------------------
Offline, sample-accurate stem renderer (critique item #6, plus the clipping
/anti-aliasing/envelope concerns in item #7).

The original renderer sampled a *slowly advancing* GUI-frame-rate simulation
clock (~0.6s of sim time per real second at 60 FPS) into a buffer sized for
60 seconds of *audio* time -- so the file duration was correct but the
modulation inside it was not: 60 seconds of samples represented only ~36
seconds of actual simulated pendulum motion, repeated/aliased into a longer
buffer.

`OfflineRenderer` fixes this by owning its own physics-integration loop,
driven directly by the audio sample clock:

  * `dt_physics` defaults to exactly `1/sample_rate`, so "simulated seconds"
    and "audio seconds" are the same clock -- there is no separate GUI-frame
    clock in the loop at all.
  * The renderer operates on a **deep copy** of whatever DoublePendulum is
    passed in, so it never depends on -- or mutates -- GUI state, and never
    depends on wall-clock time or frame rate.
  * Same starting state + same parameters + same duration => byte-identical
    output, every time (deterministic).
  * A soft limiter prevents integer clipping, a short fade in/out envelope
    avoids start/end clicks, and optional oversampling + a simple decimation
    low-pass reduces aliasing on the generated tone (item #7).
"""
from __future__ import annotations
import copy
import wave
import numpy as np

from pendulum import DoublePendulum


class OfflineRenderer:
    def __init__(self, sample_rate: int = 44100, oversample: int = 4, fade_seconds: float = 0.005):
        assert sample_rate > 0
        assert oversample >= 1
        self.sample_rate = sample_rate
        self.oversample = oversample
        self.fade_seconds = fade_seconds

    def render(self, pendulum: DoublePendulum, duration_seconds: float,
               amp_fn, freq_fn, physics_substeps: int = 1) -> np.ndarray:
        """
        pendulum:  a DoublePendulum -- only its *current state* is used as
                   the starting point. A deep copy is advanced; the caller's
                   instance (e.g. the live GUI pendulum) is never touched.
        amp_fn(pendulum) -> float, expected roughly in [0, 1]
        freq_fn(pendulum) -> float, Hz
        Returns an int16 numpy array of exactly
        round(duration_seconds * sample_rate) samples.

        Rendering is driven entirely by the audio sample clock: each output
        sample corresponds to exactly 1/sample_rate seconds of *simulated*
        pendulum time, regardless of GUI frame rate or wall-clock speed.
        """
        if duration_seconds <= 0:
            return np.zeros(0, dtype=np.int16)

        pend = pendulum.copy()

        render_sr = self.sample_rate * self.oversample
        n_render_samples = int(round(duration_seconds * render_sr))
        dt = 1.0 / render_sr
        sub = max(1, physics_substeps)
        sub_dt = dt / sub

        raw = np.zeros(n_render_samples, dtype=np.float64)
        phase = 0.0
        two_pi = 2.0 * np.pi
        for i in range(n_render_samples):
            for _ in range(sub):
                pend.step(sub_dt)
            amp = float(np.clip(amp_fn(pend), 0.0, 1.0))
            freq = float(freq_fn(pend))
            phase += two_pi * freq / render_sr
            raw[i] = amp * np.sin(phase)

        samples = self._decimate(raw, self.oversample) if self.oversample > 1 else raw
        samples = self._apply_fade(samples)
        samples = self._soft_limit(samples)

        int_samples = np.clip(np.round(samples * 32767.0), -32768, 32767).astype(np.int16)
        return int_samples

    # -- helpers -------------------------------------------------------------

    @staticmethod
    def _decimate(signal: np.ndarray, factor: int) -> np.ndarray:
        """Crude but effective anti-aliasing: box-filter (moving average)
        low-pass at the oversampled rate, then decimate by `factor`."""
        if factor <= 1:
            return signal
        kernel = np.ones(factor) / factor
        filtered = np.convolve(signal, kernel, mode="same")
        return filtered[::factor]

    def _apply_fade(self, samples: np.ndarray) -> np.ndarray:
        n = len(samples)
        fade_n = int(self.fade_seconds * self.sample_rate)
        if fade_n <= 0 or n <= 2 * fade_n:
            return samples
        samples = samples.copy()
        ramp = np.linspace(0.0, 1.0, fade_n)
        samples[:fade_n] *= ramp
        samples[-fade_n:] *= ramp[::-1]
        return samples

    @staticmethod
    def _soft_limit(samples: np.ndarray, ceiling: float = 0.999) -> np.ndarray:
        peak = float(np.max(np.abs(samples))) if samples.size else 0.0
        if peak > ceiling:
            samples = samples / peak * ceiling
        return samples

    def save_wav(self, path: str, int_samples: np.ndarray, channels: int = 1, sampwidth: int = 2):
        with wave.open(path, "w") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(sampwidth)
            wf.setframerate(self.sample_rate)
            wf.writeframes(int_samples.tobytes())
