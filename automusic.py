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
import math
import random
import struct

import genres
import markov
import styles
import gm_helpers as gm
import invisible_power as ip
from section_clock import SectionClock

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
ADAPTIVE_ORDER = ["intro", "verse", "chorus", "verse", "chorus", "bridge", "chorus", "outro"]
ADAPTIVE_ENERGY = {"intro": 0.15, "verse": 0.4, "chorus": 0.95, "bridge": 0.55, "outro": 0.1}


def adaptive_form(bpm):
    """Section lengths from SectionClock: high-energy sections come out shorter,
    low-energy ones longer. Seconds -> bars, rounded to even bar counts."""
    bar_s = 240.0 / bpm
    clock = SectionClock(base_duration=8 * bar_s, min_factor=0.5, max_factor=1.5)
    form = []
    for kind in ADAPTIVE_ORDER:
        clock.reset(ADAPTIVE_ENERGY[kind])
        bars = 2 * max(1, round(clock.current_section_duration / bar_s / 2))
        form.append((kind, bars))
    return form


# Data-driven drum patterns: instrument -> [(step 0..15, probability)]
# GM drums: 36 kick, 37 rim, 38 snare, 39 clap, 42 closed hat, 46 open hat, 51 ride
_E8 = [(i, 1.0) for i in range(0, 16, 2)]
_E16 = [(i, 1.0) for i in range(16)]
DRUM_PATTERNS = {
    "rock":      dict(k=[(0, 1), (8, 1), (10, .5)], s=[(4, 1), (12, 1)], h=_E8),
    "ballad":    dict(k=[(0, 1), (10, .5)], s=[(12, 1)], h=[(i, 1.0) for i in range(0, 16, 4)]),
    "fourfloor": dict(k=[(0, 1), (4, 1), (8, 1), (12, 1)], c=[(4, 1), (12, 1)],
                      o=[(2, 1), (6, 1), (10, 1), (14, 1)], h=[(i, .5) for i in range(1, 16, 2)]),
    "boombap":   dict(k=[(0, 1), (6, .7), (10, .7)], s=[(4, 1), (12, 1)], h=_E8),
    "rnb":       dict(k=[(0, 1), (7, .5), (10, .8)], c=[(4, 1), (12, 1)], h=_E8),
    "trap":      dict(k=[(0, 1), (7, .5), (10, .6)], s=[(8, 1)], h=[(i, .85) for i in range(16)]),
    "halftime":  dict(k=[(0, 1), (10, .4)], s=[(8, 1)], h=_E8),
    "dembow":    dict(k=[(0, 1), (4, 1), (8, 1), (12, 1)], r=[(3, 1), (6, 1), (11, 1), (14, 1)], h=_E8),
    "onedrop":   dict(k=[(8, 1)], r=[(8, 1)], h=_E8),
    "breakbeat": dict(k=[(0, 1), (10, 1)], s=[(4, 1), (12, 1), (7, .4), (15, .4)], h=_E8),
    "jazz":      dict(k=[(0, .5)], s=[(10, .3)], d=[(0, 1), (4, 1), (6, 1), (8, 1), (12, 1), (14, 1)]),
    "clave":     dict(k=[(0, 1), (8, 1)], s=[(4, .6), (12, .6)], h=[(0, 1), (3, 1), (6, 1), (10, 1), (12, 1)]),
    "metal":     dict(k=[(i, 1) for i in range(0, 16, 2)] + [(i, .6) for i in range(1, 16, 2)],
                      s=[(4, 1), (12, 1)], h=_E8),
    "ska":       dict(k=[(0, 1), (8, 1)], s=[(4, 1), (12, 1)], h=[(2, 1), (6, 1), (10, 1), (14, 1)]),
    "funk":      dict(k=[(0, 1), (3, .5), (10, 1)], s=[(4, 1), (12, 1), (7, .3), (15, .3)], h=_E16),
    "afro":      dict(k=[(0, 1), (7, .5), (10, .8)], s=[(4, .8), (12, .8)], h=_E8 + [(3, .6), (11, .6)]),
    "sparse":    dict(k=[(0, 1)], h=[(2, .8), (6, .8), (10, .8), (14, .8)]),
}
_INST = {"k": (36, 108), "s": (38, 98), "c": (39, 92), "r": (37, 84), "h": (42, 56), "o": (46, 70), "d": (51, 62)}
NO_FILL = {"jazz", "onedrop", "sparse", "ballad"}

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
        self.name = name
        self.notes = []  # (tick, dur_ticks, pitch, vel) for audio rendering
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
        self.notes.append((tick, dur, pitch, vel))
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
    def __init__(self, seed, scale, bpm, root, form, hook=True, swing=0.0,
                 drums="four", lead_scale=1.0, programs=None):
        self.seed, self.scale_name, self.bpm = seed, scale, bpm
        self.swing = swing
        self.drum_style, self.lead_scale = drums, lead_scale
        self.programs = programs
        self._pad = None
        self.scale = SCALES[scale]
        self.root = root
        self.form = adaptive_form(bpm) if form == "adaptive" else FORMS[form]
        # D12 motif orbit: pitch classes relative to the root, quantised to the scale
        self.hook = ip.generate_motif(seed, 4, self.scale)["motif"] if hook else None
        sub = lambda k: gm.seeded_rng(seed, k)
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
        lead_default = r.choice([80, 81, 73, 4])
        pp, bp, lp = self.programs if self.programs else (89, 38, lead_default)
        pads = Track("Pads", 1, pp)
        bass = Track("Bass", 2, bp)
        lead = Track("Lead", 3, lp)
        drums = Track("Drums", 9)
        self.log = []

        chord_deg = 0
        bar_no = 0
        for kind, nbars in self.form:
            cfg = dict(SECTION[kind])
            cfg["lead"] *= self.lead_scale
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
                v = cfg["vel"] * self._dyn(kind, b, nbars, bar_no)

                # pads: whole-bar chord, minimal-motion voice leading (gm_helpers)
                pcs = frozenset(p % 12 for p in tones)
                voiced = (gm.voice_lead(self._pad, pcs, 48, 72) if self._pad
                          else gm.voice_chord(pcs, 48))
                self._pad = voiced
                for p in voiced:
                    pads.note(t0, BAR, p, 58 * v + r.randint(0, 8))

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
                    self._lead_bar(lead, t0, tones, cfg, phrase_end, kind, b, v)
                if cfg["drums"]:
                    self._drums_bar(drums, t0, kind, b, nbars)
                bar_no += 1
        self.tracks = [tempo, pads, bass, lead, drums]
        return self.tracks

    # melody: degrees from melodic chain, durations from rhythmic chain
    def _lead_bar(self, lead, t0, tones, cfg, phrase_end, kind, b, v):
        r = self.rng_x
        if not hasattr(self, "_md"):
            self._md, self._dur, self._pitch = "I", 960, self.note_of(14)
        pos, first = 0, True
        if self.hook and kind in ("chorus", "bridge") and b % 4 == 0:
            return self._hook_bar(lead, t0, kind, v)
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
                      (74 + r.randint(0, 30)) * v)
            self._pitch = pitch
            pos += d
            first = False

    def _dyn(self, kind, b, nbars, bar_no):
        """Dynamics from the golden contour: golden-angle wobble on every bar,
        plus a normalised golden-ratio ramp for intro (build) and outro (fade).
        Consumes no RNG, so seeds stay reproducible."""
        g = 1.0 + 0.08 * math.sin(ip.GoldenContour.golden_angle_phase(bar_no))
        if kind in ("intro", "outro") and nbars > 1:
            tau = nbars / 3.0
            ramp = min(1.0, ip.GoldenContour.normalized_interpolation(b + 1, tau)
                       / ip.GoldenContour.normalized_interpolation(nbars, tau))
            g *= (0.6 + 0.4 * ramp) if kind == "intro" else (1.0 - 0.5 * ramp)
        return g

    def _hook_bar(self, lead, t0, kind, v):
        """Play the D12 motif; the bridge plays its inversion (reflection s_0)."""
        r = self.rng_x
        pcs = self.hook
        if kind == "bridge":
            pcs = [ip.D12Orbit.quantize(ip.D12Orbit.reflection(p, 0), self.scale) for p in pcs]
        pos = 0
        for pc, d in zip(pcs, (1440, 480, 960, 960)):
            target = (self.root + pc) % 12
            pitch = min((12 * o + target for o in range(4, 8)), key=lambda p: abs(p - self._pitch))
            pitch = max(60, min(86, pitch))
            lead.note(t0 + pos + r.randint(-5, 5), d, pitch, (92 + r.randint(0, 20)) * v)
            self._pitch = pitch
            pos += d

    def _alt_drums(self, drums, t0, kind, b, nbars):
        """Play DRUM_PATTERNS[self.drum_style]; chorus louder, fill on a section's last bar."""
        pat = DRUM_PATTERNS.get(self.drum_style)
        if pat is None:  # "none" or unknown
            return
        r = self.rng_d
        loud = {"chorus": 1.1, "verse": 0.92, "bridge": 0.85}.get(kind, 0.9)
        for i in range(16):
            t = (t0 + i * SIXTEENTH + r.randint(-8, 8)
                 + gm.swing_offset(i, self.swing, SIXTEENTH))
            for key, steps in pat.items():
                note, base = _INST[key]
                for step, prob in steps:
                    if step == i and (prob >= 1 or r.random() < prob):
                        drums.note(t, SIXTEENTH, note, (base + r.randint(0, 14)) * loud * (0.8 if key == "h" and i % 4 else 1))
            if b == nbars - 1 and i >= 14 and self.drum_style not in NO_FILL:
                drums.note(t, SIXTEENTH, 38, 70 + r.randint(0, 20))

    def _drums_bar(self, drums, t0, kind, b, nbars):
        r = self.rng_d
        if self.drum_style != "four":
            return self._alt_drums(drums, t0, kind, b, nbars)
        verse_hats = gm.euclidean_rhythm(7, 16, rotate=b % 4)
        for i in range(16):
            t = (t0 + i * SIXTEENTH + r.randint(-6, 6)
                 + gm.swing_offset(i, self.swing, SIXTEENTH))
            if i % 4 == 0:
                drums.note(t, SIXTEENTH, 36, 112 + r.randint(0, 10))
            if i in (4, 12):
                drums.note(t, SIXTEENTH, 38, 98 + r.randint(0, 12))
            if kind == "chorus":
                if i % 2 == 0:
                    drums.note(t, SIXTEENTH, 46 if i == 14 else 42, 62 + r.randint(0, 22))
            elif verse_hats[i]:
                drums.note(t, SIXTEENTH, 42, 55 + r.randint(0, 20))
            if b == nbars - 1 and i >= 12 and r.random() < 0.8:  # fill
                drums.note(t, SIXTEENTH, 38, 70 + (i - 12) * 12)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Autonomous MIDI music maker")
    ap.add_argument("-o", "--out", default="song.mid")
    ap.add_argument("-s", "--seed", type=int)
    ap.add_argument("--form", choices=[*FORMS, "adaptive"], default=None)
    ap.add_argument("--genre", help="one of the 56 genres: name, alias or number 1-56 (see --list-genres)")
    ap.add_argument("--list-genres", action="store_true", help="print the 56-genre catalog and exit")
    ap.add_argument("--swing", type=float, default=None, help="0 straight .. 1 heavy; 0.5 = triplet feel")
    ap.add_argument("--render", action="store_true", help="also render a WAV with the Killer synth")
    ap.add_argument("--prompt", nargs="?", const="Drift Pad", metavar="PRESET",
                    help="also write a Suno/Udio prompt (.prompt.json/.txt) from a Killer preset")
    ap.add_argument("--style", help='Suno-style tags, e.g. "drone ambient, cinematic, hip hop, hazy"')
    ap.add_argument("--no-hook", action="store_true", help="disable the D12 motif hook")
    ap.add_argument("--bpm", type=int)
    ap.add_argument("--scale", choices=SCALES)
    ap.add_argument("--root", type=int, help="MIDI root note (default random 48-53)")
    ap.add_argument("--analyze", action="store_true", help="print chain statistics")
    ap.add_argument("--chords", action="store_true", help="print the chord chart")
    a = ap.parse_args(argv)
    if a.list_genres:
        for g in genres.GENRES:
            print(f"{g.n:2d}  {g.name:26s} {g.bpm[0]:3d}-{g.bpm[1]:3d} BPM  {g.mode:10s} {g.drums:9s} {g.category}")
        return None
    g = None
    if a.genre:
        g = genres.find(a.genre)
        if g is None:
            ap.error(f"unknown genre {a.genre!r}; try --list-genres")
    seed = a.seed if a.seed is not None else random.randrange(10**6)
    pr = random.Random(seed)
    sp = styles.parse_style(a.style) if a.style else {}
    gs = genres.settings(g, seed) if g else {}
    scale = a.scale or gs.get("scale") or sp.get("scale") or pr.choice(list(SCALES))
    bpm = a.bpm or gs.get("bpm") or sp.get("bpm") or pr.choice([84, 92, 100, 110, 120])
    swing = a.swing if a.swing is not None else gs.get("swing", sp.get("swing", 0.0))
    form = a.form or gs.get("form") or "song"
    root = a.root if a.root is not None else pr.choice([48, 50, 52, 53])
    c = Composer(seed, scale, bpm, root, form, hook=not a.no_hook, swing=swing,
                 drums=gs.get("drums") or sp.get("drums", "four"),
                 lead_scale=gs.get("lead_scale", sp.get("lead_scale", 1.0)),
                 programs=gs.get("programs"))
    tracks = c.compose()
    write_midi(a.out, tracks)
    base = a.out[:-4] if a.out.lower().endswith(".mid") else a.out
    bars = sum(n for _, n in c.form)
    print((f"[{g.n}. {g.name}] " if g else "") + f"seed={seed} scale={scale} bpm={bpm} root={root} form={form} "
          f"bars={bars} -> {a.out}")
    if a.render or a.prompt:
        import killer_render
        if a.render:
            print("rendered", killer_render.write_wav(base + ".wav", tracks, bpm, seed))
        if a.prompt:
            if g:
                import heart_bridge  # genre + Killer heart prompt
                from killer_presets import PRESETS
                pr = heart_bridge.genre_prompt(g, c, PRESETS[g.preset], seed)
            else:
                pr = killer_render.song_prompt(c, sp.get("killer_preset", a.prompt) if a.style else a.prompt,
                                               tags=sp.get("tags"))
            print("prompt  ", killer_render.write_prompt(base, pr))
            print("style:", pr["style"])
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
