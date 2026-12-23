"""jowiphon.py - stand-in for the Jowiphon stage: thermal noise bed + loudness "Law".

Written from the AURA-V spec (white floor + separately shaped 1/f flicker below a
~100 Hz corner; BS.1770 loudness: -24 LUFS "Law", -70 LUFS "Void" gate,
-0.5 dBFS ceiling). It is NOT the author's own Jowiphon code (jowiphon_noise.py /
Jowiphon_Static_Core.c); swap that in for the real thing.

    python3 jowiphon.py in.wav out.wav
"""
import json
import math
import sys
import wave

import numpy as np
from scipy.signal import lfilter

LAW_LUFS, VOID_LUFS, CEILING_DB = -24.0, -70.0, -0.5


def read_wav(path):
    with wave.open(path) as w:
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        x = np.frombuffer(w.readframes(n), "<i2").reshape(-1, ch) / 32768.0
    return x.astype(np.float64), sr


def write_wav(path, x, sr):
    y = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(y.shape[1]); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(y.tobytes())


def k_weight(x, sr):
    """ITU-R BS.1770 K-weighting (high-shelf then RLB high-pass), any sample rate."""
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = math.tan(math.pi * f0 / sr); Vh = 10 ** (G / 20); Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    shelf = ([(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0],
             [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
    f1, Q1 = 38.13547087602444, 0.5003270373238773
    K = math.tan(math.pi * f1 / sr); a0 = 1 + K / Q1 + K * K
    hp = ([1, -2, 1], [1, 2 * (K * K - 1) / a0, (1 - K / Q1 + K * K) / a0])
    return lfilter(*hp, lfilter(*shelf, x, axis=0), axis=0)


def _block_loudness(x, sr, block=0.4, step=0.1):
    y = k_weight(x, sr)
    n, h = int(block * sr), int(step * sr)
    z = np.array([np.mean(y[i:i + n] ** 2, axis=0).sum() for i in range(0, len(y) - n + 1, h)])
    return -0.691 + 10 * np.log10(np.maximum(z, 1e-12)), z


def momentary(x, sr):
    """Momentary loudness (LUFS) every 100 ms."""
    return _block_loudness(x, sr)[0]


def integrated_lufs(x, sr):
    l, z = _block_loudness(x, sr)
    keep = l > VOID_LUFS                      # absolute gate: the "Void"
    if not keep.any():
        return -math.inf
    rel = -0.691 + 10 * math.log10(z[keep].mean()) - 10
    keep &= l > rel                           # relative gate
    return -0.691 + 10 * math.log10(z[keep].mean())


def noise_bed(n, sr, seed=0, white_db=-66.0, flicker_db=-60.0, corner=100.0):
    """Stereo bed: gaussian white floor + 1/f flicker that rolls off above `corner`."""
    out = np.zeros((n, 2))
    for c in range(2):
        r = np.random.default_rng(seed * 2 + c)
        w = r.standard_normal(n)
        w *= 10 ** (white_db / 20) / w.std()
        F = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / sr); f[0] = f[1]
        F *= 1 / np.sqrt(f) * np.where(f > corner, (corner / f) ** 2, 1.0)
        fl = np.fft.irfft(F, n); fl *= 10 ** (flicker_db / 20) / fl.std()
        out[:, c] = w + fl
    return out


def process(x, sr, seed=0):
    """noise bed -> gain to the Law (-24 LUFS) -> ceiling (-0.5 dBFS). Returns (y, report)."""
    before = integrated_lufs(x, sr)
    y = x + noise_bed(len(x), sr, seed)
    rep = {"input_lufs": before, "void_gated": before <= VOID_LUFS}
    if not rep["void_gated"]:
        y = y * 10 ** ((LAW_LUFS - integrated_lufs(y, sr)) / 20)
    peak_db = 20 * math.log10(max(np.abs(y).max(), 1e-12))
    if peak_db > CEILING_DB:
        y = y * 10 ** ((CEILING_DB - peak_db) / 20)
    rep.update(output_lufs=integrated_lufs(y, sr),
               output_peak_dbfs=20 * math.log10(max(np.abs(y).max(), 1e-12)),
               law=LAW_LUFS, void=VOID_LUFS, ceiling=CEILING_DB)
    return y, rep


if __name__ == "__main__":
    x, sr = read_wav(sys.argv[1])
    y, rep = process(x, sr)
    write_wav(sys.argv[2], y, sr)
    print(json.dumps(rep, indent=1))
