#!/usr/bin/env python3
"""automusic.py - autonomous music maker.

Composes a full multi-section song with Markov chains (markov.py) and writes a
Standard MIDI File. Harmony, melody, rhythm and cadences each use their own
chain, seeded from one master seed, so a seed reproduces a song exactly.

    python3 automusic.py                       # random song -> song.mid
    python3 automusic.py -s 42 --form song -o a.mid
    python3 automusic.py --scale dorian --bpm 100 --analyze
"""
import argparse
import random
import struct

import markov

PPQ = 960
BAR = PPQ * 4
SIXTEENTH = PPQ // 4
DEG = {d: i for i, d in enumerate(markov.MELODIC_STATES)}
SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
}
FORMS = {
    "short": [("intro", 2), ("verse", 4), ("chorus", 4), ("outro", 2)],
    "song": [("intro", 4), ("verse", 8), ("chorus", 8), ("verse", 8),
             ("chorus", 8), ("bridge", 4), ("chorus", 8), ("outro", 4)],
}
# per-section settings: lead note density, drums on, bass on, hat pattern
SECTION = {
    "intro":  dict(lead=0.0,  drums=False, bass=False, vel=0.7),
    "verse":  dict(lead=0.35, drums=True,  bass=True,  vel=0.85),
    "chorus": dict(lead=0.85, drums=True,  bass=True,  vel=1.0),
    "bridge": dict(lead=0.6,  drums=False, bass=True,  vel=0.8),
    "outro":  dict(lead=0.0,  drums=False, bass=True,  vel=0.65),
}


# ---------------------------------------------------------------- MIDI out
def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


class Track:
    def __init__(self, name, channel, program=None):
        self.ch = channel
        self.events = [(0, 0, b"\xff\x03" + vlq(len(name)) + name.encode())]
        if program is not None:
            self.events.append((0, 1, bytes([0xC0 | channel, program])))

    def meta(self, tick, data):
        self.events.append((tick, 0, data))

    def note(self, tick, dur, pitch, vel):
        pitch = max(0, min(127, int(pitch)))
        vel = max(1, min(127, int(vel)))
        tick = max(0, int(tick))
        dur = max(10, int(dur))
        self.events.append((tick, 3, bytes([0x90 | self.ch, pitch, vel])))
        self.events.append((tick + dur - 8, 2, bytes([0x80 | self.ch, pitch, 0])))

    def render(self):
        data, last = b"", 0
        for t, _, msg in sorted(self.events, key=lambda e: (e[0], e[1])):
            data += vlq(t - last) + msg
            last = t
        data += vlq(0) + b"\xff\x2f\x00"
        return b"MTrk" + struct.pack(">I", len(data)) + data


def write_midi(path, tracks):
    head = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ)
    with open(path, "wb") as f:
        f.write(head + b"".join(t.render() for t in tracks))


# ---------------------------------------------------------------- composer
class Composer:
    def __init__(self, seed, scale, bpm, root, form):
        self.seed, self.scale_name, self.bpm = seed, scale, bpm
        self.scale = SCALES[scale]
        self.root = root
        self.form = FORMS[form]
        sub = lambda k: random.Random((seed * 2654435761 + k * 40503) & 0xFFFFFFFF)
        self.rng_h, self.rng_m, self.rng_r = sub(1), sub(2), sub(3)
        self.rng_d, self.rng_c, self.rng_x = sub(4), sub(5), sub(6)
        self.harmony = markov.diatonic_chain(self.rng_h)
        self.melody = markov.melodic_chain(self.rng_m)
        self.rhythm = markov.rhythmic_chain(self.rng_r)

    def note_of(self, idx):
        """Scale-degree index (may exceed 6 / be negative) -> MIDI pitch."""
        return self.root + self.scale[idx % 7] + 12 * (idx // 7)

    def chord(self, deg):
        return [self.note_of(deg + k) for k in (0, 2, 4)]

    @staticmethod
    def nearest(pitch, tones):
        cands = [t + 12 * o for t in tones for o in (-2, -1, 0, 1, 2)]
        return min(cands, key=lambda c: abs(c - pitch))

    def compose(self):
        r = self.rng_x
        tempo = Track("Tempo", 0)
        tempo.meta(0, b"\xff\x51\x03" + struct.pack(">I", 60_000_000 // self.bpm)[1:])
        tempo.meta(0, b"\xff\x58\x04\x04\x02\x18\x08")
        pads = Track("Pads", 1, 89)
        bass = Track("Bass", 2, 38)
        lead = Track("Lead", 3, r.choice([80, 81, 73, 4]))
        drums = Track("Drums", 9)
        self.log = []

        chord_deg = 0
        bar_no = 0
        for kind, nbars in self.form:
            cfg = SECTION[kind]
            cad = markov.cadence_chooser(kind, self.rng_c)
            for b in range(nbars):
                t0 = bar_no * BAR
                phrase_end = (b % 4 == 3) or (b == nbars - 1)
                # --- harmony: Markov walk, cadence chooser at phrase ends
                if bar_no == 0:
                    chord_deg = 0
                elif phrase_end:
                    chord_deg = DEG[cad()]
                else:
                    chord_deg = DEG[self.harmony.step(markov.DIATONIC_STATES[chord_deg])]
                if kind == "outro" and b == nbars - 1:
                    chord_deg = 0
                tones = self.chord(chord_deg)
                self.log.append((kind, bar_no, markov.DIATONIC_STATES[chord_deg]))
                v = cfg["vel"]

                for p in tones:  # pads: whole-bar chord, voiced low
                    pads.note(t0, BAR, p - 12, 58 * v + r.randint(0, 8))

                if cfg["bass"]:
                    root = self.note_of(chord_deg - 14)
                    while root < 33:
                        root += 12
                    fifth = root + 7
                    if kind == "chorus" or kind == "verse":
                        pat = [(0, root), (1, root), (2, fifth), (3, root),
                               (4, root), (5, root), (6, fifth), (7, root)]
                    else:
                        pat = [(0, root), (4, root)]
                    for i, p in pat:
                        if r.random() < 0.9:
                            bass.note(t0 + i * PPQ // 2 + r.randint(-6, 6), PPQ // 2,
                                      p, (92 + r.randint(0, 20)) * v)

                if cfg["lead"] > 0:
                    self._lead_bar(lead, t0, tones, cfg, phrase_end, kind, b)
                if cfg["drums"]:
                    self._drums_bar(drums, t0, kind, b, nbars)
                bar_no += 1
        return [tempo, pads, bass, lead, drums]

    # melody: degrees from melodic chain, durations from rhythmic chain
    def _lead_bar(self, lead, t0, tones, cfg, phrase_end, kind, b):
        r = self.rng_x
        if not hasattr(self, "_md"):
            self._md, self._dur, self._pitch = "I", 960, self.note_of(14)
        pos, first = 0, True
        # sparse lead in verses: play only on the 2nd half of each phrase
        if kind == "verse" and (b % 4) < 2:
            return
        while pos < BAR:
            self._dur = self.rhythm.step(self._dur)
            d = min(self._dur, BAR - pos)
            if not first and r.random() > cfg["lead"] + 0.15:
                pos += d
                continue
            self._md = self.melody.step(self._md)
            deg = DEG[self._md]
            # choose octave nearest to previous pitch -> stepwise contour
            base = self.root + self.scale[deg]
            pitch = min((base + 12 * o for o in range(4, 8)),
                        key=lambda p: abs(p - self._pitch))
            pitch = max(60, min(86, pitch))
            last = pos + d >= BAR
            if first or (phrase_end and last):
                pitch = self.nearest(pitch, tones)  # strong points = chord tones
                pitch = max(60, min(86, pitch))
            lead.note(t0 + pos + r.randint(-5, 5), d, pitch,
                      (74 + r.randint(0, 30)) * cfg["vel"])
            self._pitch = pitch
            pos += d
            first = False

    def _drums_bar(self, drums, t0, kind, b, nbars):
        r = self.rng_d
        for i in range(16):
            t = t0 + i * SIXTEENTH + r.randint(-6, 6)
            if i % 4 == 0:
                drums.note(t, SIXTEENTH, 36, 112 + r.randint(0, 10))
            if i in (4, 12):
                drums.note(t, SIXTEENTH, 38, 98 + r.randint(0, 12))
            if kind == "chorus":
                if i % 2 == 0:
                    drums.note(t, SIXTEENTH, 46 if i == 14 else 42, 62 + r.randint(0, 22))
            elif i % 4 == 0 or i % 4 == 2 and r.random() < 0.5:
                drums.note(t, SIXTEENTH, 42, 55 + r.randint(0, 20))
            if b == nbars - 1 and i >= 12 and r.random() < 0.8:  # fill
                drums.note(t, SIXTEENTH, 38, 70 + (i - 12) * 12)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Autonomous MIDI music maker")
    ap.add_argument("-o", "--out", default="song.mid")
    ap.add_argument("-s", "--seed", type=int)
    ap.add_argument("--form", choices=FORMS, default="song")
    ap.add_argument("--bpm", type=int)
    ap.add_argument("--scale", choices=SCALES)
    ap.add_argument("--root", type=int, help="MIDI root note (default random 48-53)")
    ap.add_argument("--analyze", action="store_true", help="print chain statistics")
    ap.add_argument("--chords", action="store_true", help="print the chord chart")
    a = ap.parse_args(argv)
    seed = a.seed if a.seed is not None else random.randrange(10**6)
    pr = random.Random(seed)
    scale = a.scale or pr.choice(list(SCALES))
    bpm = a.bpm or pr.choice([84, 92, 100, 110, 120])
    root = a.root if a.root is not None else pr.choice([48, 50, 52, 53])
    c = Composer(seed, scale, bpm, root, a.form)
    tracks = c.compose()
    write_midi(a.out, tracks)
    bars = sum(n for _, n in c.form)
    print(f"seed={seed} scale={scale} bpm={bpm} root={root} form={a.form} "
          f"bars={bars} -> {a.out}")
    if a.chords:
        for kind, bar, ch in c.log:
            print(f"{bar:3d} {kind:7s} {ch}")
    if a.analyze:
        for name, ch in (("harmony", c.harmony), ("melody", c.melody), ("rhythm", c.rhythm)):
            import math
            print(f"{name:8s} entropy={ch.entropy():.2f} bits/step (max {math.log2(ch.n):.2f})")
    return c


if __name__ == "__main__":
    main()
