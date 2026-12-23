"""visualize.py - dashboard PNG for a composed song, before/after Jowiphon.

    python3 visualize.py --genre 42 -s 7 --form short dry.wav wet.wav out.png
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import spectrogram, welch

import automusic
import jowiphon

COL = {"Pads": "#6fa8a0", "Bass": "#c9a45c", "Lead": "#d98a96", "Drums": "#9a9aa8"}
BG, INK, DIM = "#14110f", "#e8e2d6", "#7d766b"


def song_notes(argv):
    c = automusic.main([*argv, "-o", os.devnull])
    sec = lambda t: t / automusic.PPQ * 60.0 / c.bpm
    return c, [(tr.name, sec(t), sec(d), p) for tr in c.tracks[1:] for t, d, p, v in tr.notes]


def dashboard(notes, dry, wet, sr, out, title):
    plt.rcParams.update({"figure.facecolor": BG, "axes.facecolor": BG, "text.color": INK,
                         "axes.labelcolor": DIM, "xtick.color": DIM, "ytick.color": DIM,
                         "axes.edgecolor": "#2c2723", "font.size": 9})
    fig, ax = plt.subplots(2, 2, figsize=(13, 7.2), constrained_layout=True)
    a = ax[0, 0]
    for name, s, d, p in notes:
        if name == "Drums":
            continue
        a.add_patch(plt.Rectangle((s, p - 0.4), d, 0.8, color=COL[name], lw=0, alpha=.9))
    for name, s, d, p in notes:
        if name == "Drums":
            a.plot([s], [28 + {36: 0, 38: 2, 42: 4}.get(p, 3)], "|", color=COL[name], ms=5)
    a.set(xlim=(0, len(wet) / sr), ylim=(24, 92), title="Notes: pads, bass, lead, drums (bottom)", xlabel="seconds", ylabel="MIDI pitch")
    m = wet.mean(axis=1)
    f, t, S = spectrogram(m, sr, nperseg=2048, noverlap=1536)
    b = ax[1, 0]
    b.pcolormesh(t, f, 10 * np.log10(S + 1e-14), cmap="magma", vmin=-110, vmax=-45, shading="auto")
    b.set(ylim=(30, 8000), yscale="log", title="Spectrogram after Jowiphon (noise bed lifts the floor)", xlabel="seconds", ylabel="Hz")
    c = ax[0, 1]
    for x, lab, col in ((dry, "dry", DIM), (wet, "after Jowiphon", "#c9a45c")):
        c.plot(np.arange(len(jowiphon.momentary(x, sr))) * 0.1, jowiphon.momentary(x, sr), color=col, label=lab, lw=1.4)
    c.axhline(jowiphon.LAW_LUFS, color="#6fa8a0", ls="--", lw=1, label="Law −24 LUFS")
    c.set(ylim=(-60, -5), title="Momentary loudness", xlabel="seconds", ylabel="LUFS"); c.legend(frameon=False)
    d = ax[1, 1]
    for x, lab, col in ((dry, "dry", DIM), (wet, "after Jowiphon", "#c9a45c")):
        fr, P = welch(x.mean(axis=1), sr, nperseg=8192)
        d.semilogx(fr[1:], 10 * np.log10(P[1:] + 1e-18), color=col, label=lab, lw=1.2)
    d.axvline(100, color="#6fa8a0", ls=":", lw=1); d.text(105, d.get_ylim()[0] + 4, "flicker corner 100 Hz", color="#6fa8a0", fontsize=8)
    d.set(xlim=(20, 20000), title="Average spectrum", xlabel="Hz", ylabel="dB/Hz"); d.legend(frameon=False)
    fig.suptitle(title, color=INK, fontsize=13, x=0.01, ha="left")
    fig.savefig(out, dpi=130, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("dry"); ap.add_argument("wet"); ap.add_argument("out")
    ap.add_argument("compose_args", nargs=argparse.REMAINDER, help="after --: automusic args")
    a = ap.parse_args()
    c, notes = song_notes([x for x in a.compose_args if x != "--"])
    dry, sr = jowiphon.read_wav(a.dry); wet, _ = jowiphon.read_wav(a.wet)
    dashboard(notes, dry, wet, sr, a.out, f"{c.scale_name} · {c.bpm} BPM · dry vs Jowiphon")
