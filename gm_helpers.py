#!/usr/bin/env python3
"""
gm_helpers.py — Generative Music Helpers
========================================
A single, self-contained catalogue of every helper used across the
Endless Engine stack.

Every helper is:
  • pure (no I/O except write_midi / read_midi)
  • deterministic given an RNG (or RNG-free)
  • documented with docstring, signature, and inline rationale
  • demonstrated in the __main__ block

Categories
----------
    acoustics          — pitch ↔ frequency, cents, note names
    pc_theory          — pitch-class set operators
    scales             — scales, modes, triads, roman numerals
    voicing            — registers, closed voicing, voice leading
    rhythm             — tempo, ticks, swing, humanisation, Euclidean
    harmony            — progressions, cadences, functional labels
    markov             — WeightedChooser, MarkovChain, HigherOrderMarkov
    structure          — SectionSpec, FormSpec, energy curves
    drums              — GM percussion, section-aware patterns
    randomisation      — NonRepeating, seeded child RNGs
    midi_io            — Standard MIDI File writer
    records            — Note, Tick
    engine             — EndlessEngine

Run as a script to execute every demo:

    python3 gm_helpers.py
"""

from __future__ import annotations

import math
import random
import struct
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Hashable, Iterator, Mapping, Optional, Sequence

__all__ = [
    # acoustics
    "midi_to_hz", "hz_to_midi", "midi_to_note_name", "note_name_to_midi",
    "cents_between",
    # pc_theory
    "pc_set", "transpose", "invert", "normal_form", "prime_form",
    "interval_vector", "pc_histogram",
    # scales
    "MODE_INTERVALS", "PC_NAMES", "scale_pcs", "scale_midis",
    "diatonic_triad", "roman_to_degree", "ROMAN",
    # voicing
    "voice_chord", "fold_to_register", "voice_lead",
    # rhythm
    "bpm_to_ms_per_tick", "ticks_to_seconds", "seconds_to_ticks",
    "swing_offset", "humanize_velocity", "humanize_timing",
    "euclidean_rhythm", "durations_from_onsets",
    # harmony
    "build_progression", "cadence_degree", "functional_state", "chord_symbol",
    # markov
    "WeightedChooser", "MarkovChain", "HigherOrderMarkov",
    # structure
    "SectionSpec", "FormSpec", "FORMS", "sections_of_form", "energy_curve",
    # drums
    "drum_bar", "drum_pattern", "KICK", "SNARE", "HAT", "OPEN_HAT",
    # randomisation
    "NonRepeating", "seeded_rng",
    # midi_io
    "vlq", "write_midi", "Note",
    # engine
    "Tick", "EndlessEngine",
]


# ═══════════════════════════════════════════════════════════════════════
# CONSTANTS
# ═══════════════════════════════════════════════════════════════════════

A4_HZ: float = 440.0
A4_MIDI: int = 69
TICKS_PER_BEAT: int = 480
BEATS_PER_BAR: int = 4
TICKS_PER_BAR: int = TICKS_PER_BEAT * BEATS_PER_BAR
STEPS_PER_BAR: int = 16
STEP_TICKS: int = TICKS_PER_BAR // STEPS_PER_BAR

PC_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

MODE_INTERVALS = {
    "major":         (0, 2, 4, 5, 7, 9, 11),
    "natural_minor": (0, 2, 3, 5, 7, 8, 10),
    "harmonic_minor":(0, 2, 3, 5, 7, 8, 11),
    "melodic_minor": (0, 2, 3, 5, 7, 9, 11),
    "dorian":        (0, 2, 3, 5, 7, 9, 10),
    "phrygian":      (0, 1, 3, 5, 7, 8, 10),
    "lydian":        (0, 2, 4, 6, 7, 9, 11),
    "mixolydian":    (0, 2, 4, 5, 7, 9, 10),
    "locrian":       (0, 1, 3, 5, 6, 8, 10),
}

ROMAN = ("I", "ii", "iii", "IV", "V", "vi", "vii")

# GM percussion
KICK     = 36
SNARE    = 38
HAT      = 42
OPEN_HAT = 46
CRASH    = 49


# ═══════════════════════════════════════════════════════════════════════
# 1. ACOUSTICS
# ═══════════════════════════════════════════════════════════════════════

def midi_to_hz(midi: float) -> float:
    """Equal-temperament frequency: A4 = 440 Hz.

    f(m) = 440 · 2^((m − 69)/12)

    >>> round(midi_to_hz(69), 3)
    440.0
    >>> round(midi_to_hz(60), 3)          # middle C
    261.626
    """
    return A4_HZ * (2.0 ** ((midi - A4_MIDI) / 12.0))


def hz_to_midi(hz: float) -> float:
    """Inverse of `midi_to_hz`.

    >>> round(hz_to_midi(440.0), 6)
    69.0
    """
    return A4_MIDI + 12.0 * math.log2(hz / A4_HZ)


def midi_to_note_name(midi: int, octave_offset: int = -1) -> str:
    """Scientific pitch notation. Middle C (60) → "C4" by convention
    when octave_offset = -1 (the MIDI spec's own preference).

    >>> midi_to_note_name(60)
    'C4'
    >>> midi_to_note_name(69)
    'A4'
    """
    pc = midi % 12
    octave = (midi // 12) + octave_offset + 1
    return f"{PC_NAMES[pc]}{octave}"


def note_name_to_midi(name: str) -> int:
    """Inverse of `midi_to_note_name`.

    >>> note_name_to_midi("C4")
    60
    >>> note_name_to_midi("A4")
    69
    """
    name = name.strip()
    pc_str = name[:-1] if name[-1].isdigit() else name
    octave = int(name[-1]) if name[-1].isdigit() else 4
    pc_str = pc_str.replace("Db", "C#").replace("Eb", "D#")
    pc_str = pc_str.replace("Gb", "F#").replace("Ab", "G#").replace("Bb", "A#")
    return (octave + 1) * 12 + PC_NAMES.index(pc_str)


def cents_between(midi_a: float, midi_b: float) -> float:
    """Signed interval size in cents from `midi_a` to `midi_b`.

    >>> round(cents_between(60, 67), 3)   # perfect fifth
    700.0
    """
    return 100.0 * (midi_b - midi_a)


# ═══════════════════════════════════════════════════════════════════════
# 2. PITCH-CLASS SET THEORY
# ═══════════════════════════════════════════════════════════════════════

def pc_set(*pcs: int) -> frozenset[int]:
    """Reduce pitch classes modulo 12.

    >>> sorted(pc_set(0, 4, 7))
    [0, 4, 7]
    >>> sorted(pc_set(13, 16, -5))
    [1, 4, 7]
    """
    return frozenset(p % 12 for p in pcs)


def transpose(s: frozenset[int], n: int) -> frozenset[int]:
    """Tₙ — transposition operator.

    >>> sorted(transpose(pc_set(0, 4, 7), 2))
    [2, 6, 9]
    """
    return frozenset((p + n) % 12 for p in s)


def invert(s: frozenset[int]) -> frozenset[int]:
    """I — inversion operator (reflection about pitch class 0).

    >>> sorted(invert(pc_set(0, 4, 7)))
    [0, 5, 8]
    """
    return frozenset((-p) % 12 for p in s)


def normal_form(s: frozenset[int]) -> tuple[int, ...]:
    """Allen Forte normal form — the most compact rotation of the sorted set.

    >>> normal_form(pc_set(0, 4, 7))
    (0, 4, 7)
    >>> normal_form(pc_set(2, 5, 9))
    (2, 5, 9)
    """
    if not s:
        return ()
    pcs = sorted(s)
    n = len(pcs)
    best: Optional[tuple[int, ...]] = None
    for i in range(n):
        cand = tuple((pcs[(i + j) % n] - pcs[i]) % 12 for j in range(n))
        if best is None or cand < best:
            best = cand
    return best  # type: ignore[return-value]


def prime_form(s: frozenset[int]) -> tuple[int, ...]:
    """Forte prime form — the most compact form of the set or its inversion.

    >>> prime_form(pc_set(0, 4, 7))
    (0, 3, 7)
    """
    a = normal_form(s)
    b = normal_form(invert(s))
    return min(a, b) if a and b else (a or b)


def interval_vector(s: frozenset[int]) -> tuple[int, ...]:
    """Interval-class content (ic1..ic6).

    >>> interval_vector(pc_set(0, 4, 7))    # major triad
    (0, 0, 1, 1, 1, 0)
    """
    iv = [0] * 6
    pcs = sorted(s)
    for i in range(len(pcs)):
        for j in range(i + 1, len(pcs)):
            ic = (pcs[j] - pcs[i]) % 12
            ic = min(ic, 12 - ic)
            if 1 <= ic <= 6:
                iv[ic - 1] += 1
    return tuple(iv)


def pc_histogram(s: frozenset[int]) -> tuple[int, ...]:
    """12-dimensional 0/1 indicator vector.

    >>> pc_histogram(pc_set(0, 4, 7))
    (1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0)
    """
    return tuple(1 if i in s else 0 for i in range(12))


# ═══════════════════════════════════════════════════════════════════════
# 3. SCALES, MODES, TRIADS
# ═══════════════════════════════════════════════════════════════════════

def scale_pcs(key_pc: int, mode: str) -> tuple[int, ...]:
    """Return the pitch classes of a scale.

    >>> scale_pcs(0, "major")
    (0, 2, 4, 5, 7, 9, 11)
    """
    return tuple((key_pc + i) % 12 for i in MODE_INTERVALS[mode])


def scale_midis(key_pc: int, mode: str,
                low: int, high: int) -> list[int]:
    """All MIDI notes in `[low, high]` that belong to the scale.

    >>> scale_midis(0, "major", 60, 72)
    [60, 62, 64, 65, 67, 69, 71, 72]
    """
    pcs = set(scale_pcs(key_pc, mode))
    return [m for m in range(low, high + 1) if m % 12 in pcs]


def diatonic_triad(scale: Sequence[int], degree: int) -> frozenset[int]:
    """Triad on a scale degree (0-indexed).

    >>> diatonic_triad(scale_pcs(0, "major"), 0)
    frozenset({0, 4, 7})
    """
    return frozenset({
        scale[degree % 7],
        scale[(degree + 2) % 7],
        scale[(degree + 4) % 7],
    })


def roman_to_degree(rn: str) -> int:
    """Roman numeral to scale degree index.

    >>> roman_to_degree("V")
    4
    """
    if rn in ROMAN:
        return ROMAN.index(rn)
    raise ValueError(f"unknown roman numeral: {rn!r}")


# ═══════════════════════════════════════════════════════════════════════
# 4. VOICING
# ═══════════════════════════════════════════════════════════════════════

def voice_chord(pcs: frozenset[int], low: int,
                closed: bool = True) -> list[int]:
    """Voice the given pitch classes starting at or above `low`.

    Closed voicing: every voice within an octave of the lowest.
    Open voicing: alternate voices raised an octave.

    >>> voice_chord(pc_set(0, 4, 7), 60)         # C major above middle C
    [60, 64, 67]
    >>> voice_chord(pc_set(0, 4, 7), 60, closed=False)
    [60, 64, 79]
    """
    if not pcs:
        return []
    pcs_sorted = sorted(pcs)
    root = low + ((pcs_sorted[0] - low) % 12)
    voices = [root]
    for pc in pcs_sorted[1:]:
        prev_pc = voices[-1] % 12
        step = (pc - prev_pc) % 12 or 12
        voices.append(voices[-1] + step)
    if not closed:
        voices = [v + 12 if i % 2 else v for i, v in enumerate(voices)]
    return voices


def fold_to_register(midi: int, low: int, high: int) -> int:
    """Fold a MIDI note into `[low, high]` by octave transposition.

    >>> fold_to_register(30, 60, 72)
    66
    """
    while midi < low:
        midi += 12
    while midi > high:
        midi -= 12
    return midi


def voice_lead(previous: Sequence[int], target_pcs: frozenset[int],
               low: int, high: int) -> list[int]:
    """Minimal-motion voice leading from `previous` into a chord.

    For each pitch class in `target_pcs`, choose the register version
    closest to some voice in `previous`. Simple greedy assignment —
    sufficient for pad and organ parts.

    >>> voice_lead([60, 64, 67], pc_set(5, 9, 0), 55, 79)
    [65, 69, 72]
    """
    out: list[int] = []
    used: set[int] = set()
    for pc in sorted(target_pcs):
        candidates = [fold_to_register(m, low, high)
                      for m in range(pc + low - (low % 12), high + 1, 12)]
        candidates = [c for c in candidates if low <= c <= high and c not in used]
        if not candidates:
            continue
        anchor = previous[len(out) % len(previous)] if previous else (low + high) // 2
        best = min(candidates, key=lambda c: abs(c - anchor))
        out.append(best)
        used.add(best)
    return out


# ═══════════════════════════════════════════════════════════════════════
# 5. RHYTHM
# ═══════════════════════════════════════════════════════════════════════

def bpm_to_ms_per_tick(bpm: float, tpb: int = TICKS_PER_BEAT) -> float:
    """Milliseconds per tick at a given tempo.

    >>> round(bpm_to_ms_per_tick(120), 4)
    1.0417
    """
    return 60_000.0 / (bpm * tpb)


def ticks_to_seconds(ticks: int, bpm: float,
                     tpb: int = TICKS_PER_BEAT) -> float:
    """Convert a tick duration to seconds.

    >>> round(ticks_to_seconds(480, 120), 3)
    0.5
    """
    return ticks * 60.0 / (bpm * tpb)


def seconds_to_ticks(seconds: float, bpm: float,
                     tpb: int = TICKS_PER_BEAT) -> int:
    """Convert a time span in seconds to a tick duration.

    >>> seconds_to_ticks(0.5, 120)
    480
    """
    return int(round(seconds * bpm * tpb / 60.0))


def swing_offset(step_index: int, amount: float = 0.5,
                 step_ticks: int = STEP_TICKS) -> int:
    """Delay applied to odd-numbered subdivisions for swing feel.

    `amount` ∈ [0, 1]: 0 = straight, 0.5 = triplet swing, 1 = max.
    Only odd steps are delayed.

    >>> swing_offset(1, amount=0.5)
    60
    >>> swing_offset(2, amount=0.5)
    0
    """
    if step_index % 2 == 0:
        return 0
    return int(amount * step_ticks)


def humanize_velocity(velocity: int, spread: int = 6,
                      rng: Optional[random.Random] = None) -> int:
    """Add uniform jitter to a velocity value.

    >>> v = humanize_velocity(100, spread=4, rng=random.Random(0))
    >>> 96 <= v <= 104
    True
    """
    rng = rng or random.Random()
    return max(1, min(127, velocity + rng.randint(-spread, spread)))


def humanize_timing(tick: int, spread: int = 12,
                    rng: Optional[random.Random] = None) -> int:
    """Add small timing jitter to an onset tick.

    >>> t = humanize_timing(0, spread=4, rng=random.Random(0))
    >>> -4 <= t <= 4
    True
    """
    rng = rng or random.Random()
    return max(0, tick + rng.randint(-spread, spread))


def euclidean_rhythm(pulses: int, steps: int,
                     rotate: int = 0) -> list[int]:
    """Bjorklund's algorithm — distribute `pulses` as evenly as
    possible across `steps`.

    >>> euclidean_rhythm(3, 8)
    [1, 0, 0, 1, 0, 0, 1, 0]
    >>> euclidean_rhythm(5, 8)
    [1, 0, 1, 1, 0, 1, 1, 0]
    """
    if pulses >= steps:
        return [1] * steps
    if pulses <= 0:
        return [0] * steps

    pattern: list[list[int]] = [[1] for _ in range(pulses)]
    rest: list[list[int]] = [[0] for _ in range(steps - pulses)]

    while len(rest) > 1:
        take = min(len(pattern), len(rest))
        for i in range(take):
            pattern[i] = pattern[i] + rest[i]
        rest = rest[take:]
        if len(pattern) > len(rest):
            pattern, rest = rest, pattern
    flat = [x for group in pattern + rest for x in group]
    if rotate:
        rotate = rotate % steps
        flat = flat[-rotate:] + flat[:-rotate]
    return flat


def durations_from_onsets(onsets: Sequence[int],
                          total_ticks: int,
                          gap: int = 0) -> list[tuple[int, int]]:
    """Convert a list of onset ticks into `(onset, duration)` pairs.

    >>> durations_from_onsets([0, 480, 960], 1440)
    [(0, 480), (480, 480), (960, 480)]
    """
    if not onsets:
        return []
    sorted_onsets = sorted(onsets)
    out: list[tuple[int, int]] = []
    for i, o in enumerate(sorted_onsets):
        nxt = sorted_onsets[i + 1] if i + 1 < len(sorted_onsets) else total_ticks
        out.append((o, max(1, nxt - o - gap)))
    return out


# ═══════════════════════════════════════════════════════════════════════
# 6. HARMONY
# ═══════════════════════════════════════════════════════════════════════

_DIATONIC_WEIGHTS = (
    (1, 3, 1, 3, 5, 2, 1),
    (1, 1, 1, 1, 6, 1, 2),
    (1, 1, 1, 3, 2, 5, 1),
    (3, 3, 1, 1, 6, 2, 1),
    (8, 1, 1, 1, 1, 3, 1),
    (1, 4, 1, 5, 4, 1, 1),
    (8, 1, 1, 1, 1, 2, 1),
)

_CADENCE_WEIGHTS = {
    "verse":   (5, 1, 3, 1, 3, 1, 1),
    "chorus":  (6, 1, 4, 1, 2, 1, 1),
    "bridge":  (2, 3, 2, 2, 3, 2, 1),
    "outro":   (7, 1, 1, 1, 1, 1, 1),
    "intro":   (4, 2, 2, 2, 2, 2, 2),
    "default": (4, 2, 3, 1, 3, 1, 1),
}


def build_progression(key_pc: int, mode: str, bars: int,
                      rng: Optional[random.Random] = None,
                      start_degree: Optional[int] = None
                      ) -> list[frozenset[int]]:
    """Diatonic chord sequence via first-order Markov walk.

    >>> rng = random.Random(0)
    >>> prog = build_progression(0, "major", 8, rng)
    >>> all(isinstance(c, frozenset) for c in prog)
    True
    """
    rng = rng or random.Random()
    scale = scale_pcs(key_pc, mode)
    degree = rng.randrange(7) if start_degree is None else start_degree % 7
    out: list[frozenset[int]] = []
    for _ in range(bars):
        out.append(diatonic_triad(scale, degree))
        row = _DIATONIC_WEIGHTS[degree]
        total = sum(row)
        r = rng.random() * total
        acc = 0.0
        for i, w in enumerate(row):
            acc += w
            if r < acc:
                degree = i
                break
    return out


def cadence_degree(section_kind: str,
                   rng: Optional[random.Random] = None) -> int:
    """Choose a phrase-terminal scale degree appropriate to a section.

    >>> d = cadence_degree("chorus", random.Random(0))
    >>> 0 <= d <= 6
    True
    """
    rng = rng or random.Random()
    weights = _CADENCE_WEIGHTS.get(section_kind, _CADENCE_WEIGHTS["default"])
    total = sum(weights)
    r = rng.random() * total
    acc = 0.0
    for i, w in enumerate(weights):
        acc += w
        if r < acc:
            return i
    return 0


def functional_state(degree: int) -> str:
    """Tonal function (T / D / S) of a scale degree.

    >>> functional_state(0)     # I → tonic
    'T'
    >>> functional_state(4)     # V → dominant
    'D'
    >>> functional_state(3)     # IV → subdominant
    'S'
    """
    if degree in (0, 2, 5):
        return "T"
    if degree in (4, 6):
        return "D"
    return "S"


def chord_symbol(pcs: frozenset[int], key_pc: int = 0,
                 mode: str = "major") -> str:
    """Approximate lead-sheet symbol for a diatonic triad.

    >>> chord_symbol(pc_set(0, 4, 7), 0, "major")
    'C'
    >>> chord_symbol(pc_set(2, 5, 9), 0, "major")
    'Dm'
    """
    scale = scale_pcs(key_pc, mode)
    root_pc = min(pcs)
    third = (sorted(pcs)[1] - root_pc) % 12 if len(pcs) > 1 else 4
    fifth = (sorted(pcs)[2] - root_pc) % 12 if len(pcs) > 2 else 7
    quality = ""
    if third == 4 and fifth == 7:
        quality = ""
    elif third == 3 and fifth == 7:
        quality = "m"
    elif third == 3 and fifth == 6:
        quality = "dim"
    elif third == 4 and fifth == 8:
        quality = "aug"
    return f"{PC_NAMES[root_pc]}{quality}"


# ═══════════════════════════════════════════════════════════════════════
# 7. MARKOV PRIMITIVES  (see markov.py for full manual)
# ═══════════════════════════════════════════════════════════════════════

class WeightedChooser:
    """Stateless weighted selection. One RNG draw per call."""

    __slots__ = ("_items", "_cumulative", "rng")

    def __init__(self, items, weights, rng=None):
        items = tuple(items)
        weights = tuple(float(w) for w in weights)
        if not items or len(items) != len(weights):
            raise ValueError("items and weights must be equal length, non-empty")
        total = sum(weights)
        if total <= 0:
            raise ValueError("total weight must be positive")
        cum = []
        acc = 0.0
        for w in weights:
            acc += w / total
            cum.append(acc)
        cum[-1] = 1.0
        self._items = items
        self._cumulative = tuple(cum)
        self.rng = rng or random.Random()

    def __call__(self) -> Hashable:
        r = self.rng.random()
        for item, c in zip(self._items, self._cumulative):
            if r < c:
                return item
        return self._items[-1]

    def sample(self, n: int) -> list:
        return [self() for _ in range(n)]

    @property
    def items(self): return self._items

    @property
    def probabilities(self):
        prev, out = 0.0, []
        for c in self._cumulative:
            out.append(c - prev)
            prev = c
        return tuple(out)


class MarkovChain:
    """First-order discrete Markov chain over hashable states."""

    __slots__ = ("_states", "_index", "_rows", "_cumulative", "rng")

    def __init__(self, states, rows, rng=None, *, already_normalised=False):
        states = tuple(states)
        n = len(states)
        if n == 0 or len(set(states)) != n:
            raise ValueError("states must be unique and non-empty")
        if len(rows) != n:
            raise ValueError(f"expected {n} rows")
        normalised, cumulative = [], []
        for i, row in enumerate(rows):
            row = tuple(float(x) for x in row)
            if len(row) != n:
                raise ValueError(f"row {i} has wrong length")
            if any(x < 0 for x in row):
                raise ValueError(f"row {i} has negative weight")
            total = sum(row)
            if total <= 0:
                row = tuple(1.0 / n for _ in range(n))
                total = 1.0
            if not already_normalised:
                row = tuple(x / total for x in row)
            acc = 0.0
            cum = []
            for x in row:
                acc += x
                cum.append(acc)
            cum[-1] = 1.0
            normalised.append(row)
            cumulative.append(tuple(cum))
        self._states = states
        self._index = {s: i for i, s in enumerate(states)}
        self._rows = tuple(normalised)
        self._cumulative = tuple(cumulative)
        self.rng = rng or random.Random()

    @classmethod
    def from_weights(cls, states, weights, rng=None):
        return cls(states, weights, rng=rng)

    @classmethod
    def uniform(cls, states, rng=None):
        states = tuple(states)
        n = len(states)
        row = tuple(1.0 / n for _ in range(n))
        return cls(states, tuple(row for _ in range(n)),
                   rng=rng, already_normalised=True)

    @property
    def states(self): return self._states

    @property
    def rows(self): return self._rows

    @property
    def n(self): return len(self._states)

    def __getitem__(self, state):
        i = self._index[state]
        return dict(zip(self._states, self._rows[i]))

    def step(self, state):
        i = self._index[state]
        r = self.rng.random()
        for j, c in enumerate(self._cumulative[i]):
            if r < c:
                return self._states[j]
        return self._states[-1]

    def walk(self, start, n):
        out = [start]
        cur = start
        for _ in range(n):
            cur = self.step(cur)
            out.append(cur)
        return out

    def stationary(self, tol=1e-10, max_iter=10_000):
        n = self.n
        pi = [1.0 / n] * n
        for _ in range(max_iter):
            nxt = [0.0] * n
            for i, p in enumerate(pi):
                if p:
                    row = self._rows[i]
                    for j in range(n):
                        nxt[j] += p * row[j]
            delta = sum(abs(nxt[j] - pi[j]) for j in range(n))
            pi = nxt
            if delta < tol:
                break
        s = sum(pi) or 1.0
        return tuple(x / s for x in pi)

    def entropy(self):
        pi = self.stationary()
        h = 0.0
        for i, p in enumerate(pi):
            if p == 0: continue
            row_h = 0.0
            for q in self._rows[i]:
                if q > 0:
                    row_h -= q * math.log2(q)
            h += p * row_h
        return h


class HigherOrderMarkov:
    """Order-k chain over tuple contexts."""

    __slots__ = ("order", "_chain")

    def __init__(self, contexts, rows, order, rng=None):
        if order < 1:
            raise ValueError("order must be >= 1")
        for c in contexts:
            if len(c) != order:
                raise ValueError(f"contexts must have length {order}")
        self.order = order
        self._chain = MarkovChain(contexts, rows, rng=rng)

    @classmethod
    def from_sequence(cls, sequence, order=2, rng=None, smoothing=0.0):
        seq = tuple(sequence)
        if len(seq) <= order:
            raise ValueError("sequence too short for order")
        counts: dict = {}
        for i in range(len(seq) - order):
            ctx = seq[i:i + order]
            counts.setdefault(ctx, {}).setdefault(seq[i + order], 0)
            counts[ctx][seq[i + order]] += 1.0
        contexts = tuple(counts.keys())
        idx = {c: i for i, c in enumerate(contexts)}
        n = len(contexts)
        rows = [[smoothing] * n for _ in range(n)]
        for ctx, dist in counts.items():
            i = idx[ctx]
            tail = ctx[1:]
            for sym, cnt in dist.items():
                j = idx.get(tail + (sym,))
                if j is not None:
                    rows[i][j] += cnt
        return cls(contexts, rows, order=order, rng=rng)

    def step(self, context):
        return self._chain.step(context)

    def walk(self, start, n):
        symbols = list(start)
        ctx = start
        for _ in range(n):
            ctx = self._chain.step(ctx)
            symbols.append(ctx[-1])
        return symbols

    def __len__(self): return len(self._chain)


# ═══════════════════════════════════════════════════════════════════════
# 8. STRUCTURE
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class SectionSpec:
    """Declarative section: name, bars, energy (0–10)."""
    name: str
    bars: int
    sway: int


@dataclass(frozen=True)
class FormSpec:
    """Declarative song form: an ordered tuple of sections."""
    label: str
    sections: tuple[SectionSpec, ...]

    @property
    def total_bars(self) -> int:
        return sum(s.bars for s in self.sections)


FORMS: dict[str, FormSpec] = {
    "A": FormSpec("A", (
        SectionSpec("Intro", 4, 2), SectionSpec("Verse1", 16, 5),
        SectionSpec("PreChorus", 8, 7), SectionSpec("Chorus1", 16, 8),
        SectionSpec("Verse2", 16, 4), SectionSpec("Chorus2", 16, 8),
        SectionSpec("Bridge", 8, 7), SectionSpec("FinalChorus", 16, 10),
        SectionSpec("Outro", 8, 2),
    )),
    "B": FormSpec("B", (
        SectionSpec("Intro", 8, 3), SectionSpec("Head1", 32, 6),
        SectionSpec("Solo1", 32, 7), SectionSpec("Solo2", 32, 7),
        SectionSpec("Head2", 32, 6), SectionSpec("Outro", 8, 2),
    )),
    "C": FormSpec("C", (
        SectionSpec("Intro", 8, 2), SectionSpec("ThemeA", 16, 4),
        SectionSpec("ThemeB", 16, 5), SectionSpec("ThemeA2", 16, 4),
        SectionSpec("Breakdown", 8, 3), SectionSpec("ThemeB2", 16, 5),
        SectionSpec("Outro", 8, 2),
    )),
}


def sections_of_form(label: str) -> Iterator[SectionSpec]:
    """Iterate the sections of a named form.

    >>> [s.name for s in sections_of_form("A")][:3]
    ['Intro', 'Verse1', 'PreChorus']
    """
    yield from FORMS[label].sections


def energy_curve(form: FormSpec, smoothing: float = 0.3) -> list[float]:
    """Smooth energy curve derived from a form's sway values.

    Applies an exponential moving average to produce a continuous
    energy contour (0–1) across the song.

    >>> len(energy_curve(FORMS["A"])) == FORMS["A"].total_bars
    True
    """
    raw = []
    for s in form.sections:
        raw.extend([s.sway / 10.0] * s.bars)
    out: list[float] = []
    prev = raw[0] if raw else 0.0
    for x in raw:
        prev = smoothing * x + (1 - smoothing) * prev
        out.append(prev)
    return out


# ═══════════════════════════════════════════════════════════════════════
# 9. DRUMS
# ═══════════════════════════════════════════════════════════════════════

def drum_pattern(kick: Sequence[int] = (), snare: Sequence[int] = (),
                 hat: Sequence[int] = (), velocity: int = 100,
                 channel: int = 9) -> list["Note"]:
    """Build a drum bar from step-index sequences.

    Steps are 16th notes: 0–15 across one 4/4 bar.

    >>> ns = drum_pattern(kick=[0, 8], snare=[4, 12], hat=[0, 4, 8, 12])
    >>> len(ns)
    8
    """
    notes: list[Note] = []
    for step in kick:
        notes.append(Note(step * STEP_TICKS, STEP_TICKS, KICK, velocity, channel))
    for step in snare:
        notes.append(Note(step * STEP_TICKS, STEP_TICKS, SNARE,
                          max(40, velocity - 15), channel))
    for step in hat:
        notes.append(Note(step * STEP_TICKS, STEP_TICKS, HAT,
                          max(30, velocity - 30), channel))
    return notes


def drum_bar(section: str, bar_in_section: int, sway: int) -> list["Note"]:
    """Section-aware drum pattern.

    >>> len(drum_bar("Chorus1", 0, 8)) >= 16
    True
    """
    s = section.lower()
    kick:  list[int] = []
    snare: list[int] = []
    hat:   list[int] = []

    if "intro" in s:
        if bar_in_section >= 1: kick = [0]
        if bar_in_section >= 2: hat = [8]
        if bar_in_section >= 3: snare = [12]
    elif "pre" in s:
        kick, snare, hat = [0, 4, 8, 12], [4, 12], list(range(0, 16, 2))
    elif "chorus" in s:
        kick, snare, hat = [0, 3, 8, 11], [4, 12], list(range(16))
    elif "verse" in s:
        kick = [0, 8]
        if bar_in_section >= 4:
            snare = [4, 12]
            hat = list(range(0, 16, 2))
    elif "bridge" in s:
        if bar_in_section < 4:
            kick = [0]
        else:
            kick, hat = [0, 8], [0, 4, 8, 12]
    elif "outro" in s:
        if bar_in_section < 2: kick = [0]
        if bar_in_section < 3: hat = [0]
    else:
        kick = [0, 8]

    vel = min(120, 70 + sway * 4)
    return drum_pattern(kick, snare, hat, vel)


# ═══════════════════════════════════════════════════════════════════════
# 10. RANDOMISATION
# ═══════════════════════════════════════════════════════════════════════

def seeded_rng(seed: int, salt: int = 0) -> random.Random:
    """Derive a child RNG deterministically from a parent seed and a salt.

    Different salts produce independent streams; the same (seed, salt)
    always produces the same stream.

    >>> a = seeded_rng(0, 1); b = seeded_rng(0, 1); c = seeded_rng(0, 2)
    >>> a.random() == b.random()
    True
    >>> a.random() == c.random()
    False
    """
    return random.Random((seed * 2654435761 + salt * 40503 + 1) & 0xFFFFFFFF)


class NonRepeating:
    """Guard that avoids returning the most recently returned value.

    >>> g = NonRepeating(["A", "B", "C"], random.Random(0))
    >>> first = g.pick()
    >>> second = g.pick()
    >>> first != second
    True
    """

    def __init__(self, choices: Sequence[Hashable],
                 rng: Optional[random.Random] = None) -> None:
        if not choices:
            raise ValueError("choices must be non-empty")
        self.choices = tuple(choices)
        self.rng = rng or random.Random()
        self._last: Optional[Hashable] = None

    def pick(self) -> Hashable:
        pool = [c for c in self.choices if c != self._last]
        if not pool:
            pool = list(self.choices)
        self._last = self.rng.choice(pool)
        return self._last

    def reset(self) -> None:
        self._last = None


# ═══════════════════════════════════════════════════════════════════════
# 11. RECORDS
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class Note:
    """A single MIDI note event. Immutable."""

    onset_tick: int
    duration_tick: int
    midi: int
    velocity: int
    channel: int = 0

    @property
    def freq_hz(self) -> float:
        return midi_to_hz(self.midi)

    @property
    def name(self) -> str:
        return midi_to_note_name(self.midi)


@dataclass(frozen=True)
class Tick:
    """A self-contained musical event record emitted by the engine."""

    song_id: int
    kind: str
    section: Optional[str]
    bar_start: int
    bars: int
    tempo: int
    key_pc: int
    mode: str
    chord_pcs: frozenset[int]
    interval_vector: tuple[int, ...]
    pc_histogram: tuple[int, ...]
    energy: float
    density: float
    notes: tuple[Note, ...]
    vector: tuple[float, ...]

    @property
    def key_name(self) -> str:
        return PC_NAMES[self.key_pc]

    @property
    def duration_ticks(self) -> int:
        return self.bars * TICKS_PER_BAR


# ═══════════════════════════════════════════════════════════════════════
# 12. MIDI I/O
# ═══════════════════════════════════════════════════════════════════════

def vlq(n: int) -> bytes:
    """Variable-length quantity per Standard MIDI File spec.

    >>> vlq(0)
    b'\\x00'
    >>> vlq(127)
    b'\\x7f'
    >>> vlq(128)
    b'\\x81\\x00'
    """
    if n < 0:
        raise ValueError("VLQ must be non-negative")
    out = bytearray([n & 0x7F])
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.reverse()
    return bytes(out)


def _note_on(ch: int, midi: int, vel: int) -> bytes:
    return bytes([0x90 | (ch & 0x0F), midi & 0x7F, max(1, vel) & 0x7F])


def _note_off(ch: int, midi: int) -> bytes:
    return bytes([0x80 | (ch & 0x0F), midi & 0x7F, 0x40])


def _track_chunk(events: list[tuple[int, int, bytes]]) -> bytes:
    events.sort(key=lambda e: (e[0], e[1]))
    body = bytearray()
    last = 0
    for tick, _order, payload in events:
        body += vlq(tick - last)
        body += payload
        last = tick
    body += vlq(0) + b"\xFF\x2F\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def write_midi(path: str, tracks: Mapping[str, Sequence[Note]],
               tempo: int, programs: Optional[Mapping[str, int]] = None,
               channels: Optional[Mapping[str, int]] = None) -> None:
    """Write a Standard MIDI File (Format 1).

    `tracks` maps a track name to a list of Notes.
    `programs` optionally maps a track name to a GM program number.
    `channels` optionally maps a track name to a MIDI channel.

    >>> import tempfile, os
    >>> p = tempfile.mktemp(suffix=".mid")
    >>> write_midi(p, {"piano": [Note(0, 480, 60, 100, 0)]}, tempo=120)
    >>> os.path.getsize(p) > 0
    True
    >>> os.unlink(p)
    """
    programs = programs or {}
    channels = channels or {}

    us_per_qn = int(60_000_000 / tempo)
    meta = [
        (0, 0, b"\xFF\x51\x03" + us_per_qn.to_bytes(3, "big")),
        (0, 0, b"\xFF\x58\x04\x04\x02\x18\x08"),
    ]
    chunks = [_track_chunk(meta)]

    for name, notes in tracks.items():
        ch = channels.get(name, 0)
        events: list[tuple[int, int, bytes]] = []
        if name in programs:
            events.append((0, 0, bytes([0xC0 | (ch & 0x0F),
                                        programs[name] & 0x7F])))
        for n in notes:
            events.append((n.onset_tick, 1, _note_on(ch, n.midi, n.velocity)))
            events.append((n.onset_tick + n.duration_tick, 0,
                           _note_off(ch, n.midi)))
        chunks.append(_track_chunk(events))

    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), TICKS_PER_BEAT)
    with open(path, "wb") as f:
        f.write(header)
        for c in chunks:
            f.write(c)


# ═══════════════════════════════════════════════════════════════════════
# 13. ENGINE — minimal infinite generator
# ═══════════════════════════════════════════════════════════════════════

class EndlessEngine:
    """Loops forever. One Tick per call. Stops only when told."""

    RUNNING = "running"; FADING = "fading"; DORMANT = "dormant"

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = random.Random(seed)
        self.state = self.RUNNING
        self.song_id = 0
        self.bar_counter = 0
        self.rest_bars = 0
        self.fade_bars = 0
        self._iter: Optional[Iterator[Tick]] = None
        self._song_key = 0
        self._song_mode = "major"
        self._song_tempo = 90
        self._song_chords: tuple[frozenset[int], ...] = ()

    def start(self) -> Tick:
        self._begin_next_song()
        return next(self._iter)  # type: ignore[arg-type]

    def tick(self) -> Optional[Tick]:
        if self.state == self.DORMANT: return None
        if self.state == self.FADING:  return self._emit_fade()
        if self.rest_bars > 0:         return self._emit_rest()
        try:
            t = next(self._iter)  # type: ignore[arg-type]
        except StopIteration:
            self._end_song()
            return self._emit_rest()
        self.bar_counter += t.bars
        return t

    def stop(self, fade_bars: int = 4) -> None:
        self.fade_bars = max(1, fade_bars)
        self.state = self.FADING

    def resume(self) -> None:
        if self.state == self.DORMANT:
            self.state = self.RUNNING
            self._begin_next_song()

    def is_alive(self) -> bool:
        return self.state != self.DORMANT

    def _begin_next_song(self) -> None:
        self.song_id += 1
        form = self.rng.choice(list(FORMS))
        self._song_key = self.rng.randrange(12)
        self._song_mode = self.rng.choice(list(MODE_INTERVALS))
        self._song_tempo = self.rng.choice([72, 78, 84, 90, 96, 102])
        self._song_chords = tuple(build_progression(
            self._song_key, self._song_mode,
            FORMS[form].total_bars, self.rng))
        self._iter = self._sections(FORMS[form])

    def _end_song(self) -> None:
        self.rest_bars = 1
        self._iter = None

    def _sections(self, form: FormSpec) -> Iterator[Tick]:
        cursor = 0
        for spec in form.sections:
            chords = self._song_chords[cursor:cursor + spec.bars]
            cursor += spec.bars
            yield self._build(spec, chords)

    def _build(self, spec: SectionSpec,
               chords: tuple[frozenset[int], ...]) -> Tick:
        bar_start = self.bar_counter
        t0 = bar_start * TICKS_PER_BAR
        notes: list[Note] = []
        for i, pcs in enumerate(chords):
            root_pc = min(pcs)
            root = 28 + ((root_pc - 28) % 12)
            onset = t0 + i * TICKS_PER_BAR
            vel = min(110, 60 + spec.sway * 5)
            notes.append(Note(onset, TICKS_PER_BEAT * 2, root, vel))
        union = frozenset().union(*chords) if chords else frozenset()
        pch = pc_histogram(union); iv = interval_vector(union)
        energy = min(1.0, spec.sway / 10.0)
        density = min(1.0, len(notes) / (spec.bars * 2.5))
        vector = (
            self._song_key / 11.0, self._song_tempo / 200.0,
            energy, density, *[float(x) for x in pch],
        )
        return Tick(
            song_id=self.song_id, kind="section", section=spec.name,
            bar_start=bar_start, bars=spec.bars, tempo=self._song_tempo,
            key_pc=self._song_key, mode=self._song_mode,
            chord_pcs=union, interval_vector=iv, pc_histogram=pch,
            energy=energy, density=density,
            notes=tuple(notes), vector=vector,
        )

    def _emit_rest(self) -> Tick:
        bar_start = self.bar_counter
        self.bar_counter += 1
        self.rest_bars -= 1
        if self.rest_bars <= 0 and self.state == self.RUNNING:
            self._begin_next_song()
        return Tick(
            song_id=self.song_id, kind="rest", section=None,
            bar_start=bar_start, bars=1, tempo=self._song_tempo,
            key_pc=self._song_key, mode=self._song_mode,
            chord_pcs=frozenset(), interval_vector=(0,) * 6,
            pc_histogram=(0,) * 12, energy=0.0, density=0.0,
            notes=(), vector=(0.0,) * 16,
        )

    def _emit_fade(self) -> Tick:
        remaining = self.fade_bars
        bar_start = self.bar_counter
        self.bar_counter += 1
        self.fade_bars -= 1
        if self.fade_bars <= 0:
            self.state = self.DORMANT
        return Tick(
            song_id=self.song_id, kind="fade", section=None,
            bar_start=bar_start, bars=1, tempo=self._song_tempo,
            key_pc=self._song_key, mode=self._song_mode,
            chord_pcs=frozenset(), interval_vector=(0,) * 6,
            pc_histogram=(0,) * 12, energy=remaining / 4.0, density=0.0,
            notes=(), vector=(0.0,) * 16,
        )


# ═══════════════════════════════════════════════════════════════════════
# DEMO
# ═══════════════════════════════════════════════════════════════════════

def _demo() -> None:
    print("=" * 72)
    print("Generative Music Helpers — live demonstration")
    print("=" * 72)

    # --- 1. Acoustics ------------------------------------------------
    print("\n[1] ACOUSTICS")
    print(f"  midi_to_hz(69)          = {midi_to_hz(69):.3f} Hz")
    print(f"  hz_to_midi(440)         = {hz_to_midi(440):.6f}")
    print(f"  midi_to_note_name(60)   = {midi_to_note_name(60)}")
    print(f"  cents_between(60, 67)   = {cents_between(60, 67):.2f}")

    # --- 2. PC theory ------------------------------------------------
    print("\n[2] PITCH-CLASS SET THEORY")
    C = pc_set(0, 4, 7)
    print(f"  C major triad           = {sorted(C)}")
    print(f"  normal_form             = {normal_form(C)}")
    print(f"  prime_form              = {prime_form(C)}")
    print(f"  interval_vector         = {interval_vector(C)}")
    print(f"  pc_histogram            = {pc_histogram(C)}")

    # --- 3. Scales ---------------------------------------------------
    print("\n[3] SCALES, MODES, TRIADS")
    c_major = scale_pcs(0, "major")
    print(f"  C major                 = {c_major}")
    print(f"  diatonic_triad(deg=4)   = {sorted(diatonic_triad(c_major, 4))}")
    print(f"  roman_to_degree('V')    = {roman_to_degree('V')}")
    print(f"  scale_midis(0, maj, 60, 72) = {scale_midis(0, 'major', 60, 72)}")

    # --- 4. Voicing --------------------------------------------------
    print("\n[4] VOICING")
    print(f"  voice_chord(C, 60)      = {voice_chord(C, 60)}")
    print(f"  voice_chord(C, 60, open)= {voice_chord(C, 60, closed=False)}")
    print(f"  fold_to_register(30,60,72) = {fold_to_register(30, 60, 72)}")
    print(f"  voice_lead([60,64,67], G)  = {voice_lead([60, 64, 67], pc_set(7, 11, 2), 55, 79)}")

    # --- 5. Rhythm ---------------------------------------------------
    print("\n[5] RHYTHM")
    print(f"  bpm_to_ms_per_tick(120) = {bpm_to_ms_per_tick(120):.4f} ms")
    print(f"  ticks_to_seconds(480,120) = {ticks_to_seconds(480, 120):.4f} s")
    print(f"  swing_offset(1, 0.5)    = {swing_offset(1, 0.5)} ticks")
    print(f"  euclidean_rhythm(3,8)   = {euclidean_rhythm(3, 8)}")
    print(f"  euclidean_rhythm(5,8)   = {euclidean_rhythm(5, 8)}")
    pairs = durations_from_onsets([0, 480, 960], 1440)
    print(f"  durations_from_onsets   = {pairs}")

    # --- 6. Harmony --------------------------------------------------
    print("\n[6] HARMONY")
    rng = random.Random(0)
    prog = build_progression(0, "major", 8, rng)
    print(f"  build_progression (8)   = "
          f"{[chord_symbol(c, 0, 'major') for c in prog]}")
    print(f"  cadence_degree('chorus')= {cadence_degree('chorus', random.Random(0))}")
    print(f"  functional_state(0)     = {functional_state(0)}")
    print(f"  functional_state(4)     = {functional_state(4)}")

    # --- 7. Markov ---------------------------------------------------
    print("\n[7] MARKOV")
    chooser = WeightedChooser(("a", "b", "c"), (3, 1, 1), rng=random.Random(0))
    print(f"  WeightedChooser sample  = {chooser.sample(8)}")
    chain = MarkovChain.from_weights(
        ("I", "IV", "V", "vi"),
        ((1, 4, 5, 1), (2, 2, 5, 1), (6, 1, 1, 2), (1, 5, 4, 1)),
        rng=random.Random(0))
    print(f"  MarkovChain walk        = {chain.walk('I', 10)}")
    print(f"  stationary              = "
          f"{tuple(round(x, 3) for x in chain.stationary())}")
    print(f"  entropy                 = {chain.entropy():.3f} bits/step")

    seq = ["I", "IV", "V", "I", "vi", "IV", "V", "I"]
    k2 = HigherOrderMarkov.from_sequence(seq, order=2, rng=random.Random(0))
    print(f"  HigherOrderMarkov walk  = {k2.walk(('I', 'IV'), 8)}")

    # --- 8. Structure ------------------------------------------------
    print("\n[8] STRUCTURE")
    form = FORMS["A"]
    print(f"  Form A sections         = {[s.name for s in form.sections]}")
    print(f"  Form A total bars       = {form.total_bars}")
    curve = energy_curve(form)
    print(f"  energy_curve sample     = "
          f"{[round(x, 2) for x in curve[::12]]}")

    # --- 9. Drums ----------------------------------------------------
    print("\n[9] DRUMS")
    for section in ("Intro", "Verse1", "Chorus1", "Bridge", "Outro"):
        notes = drum_bar(section, 2, 7)
        kinds = {}
        for n in notes:
            kinds[n.midi] = kinds.get(n.midi, 0) + 1
        print(f"  drum_bar({section:<8}) = "
              f"{{{', '.join(f'{k}:{v}' for k, v in sorted(kinds.items()))}}}")

    # --- 10. Randomisation -------------------------------------------
    print("\n[10] RANDOMISATION")
    print(f"  seeded_rng(0,1).random  = {seeded_rng(0, 1).random():.6f}")
    print(f"  seeded_rng(0,1).random  = {seeded_rng(0, 1).random():.6f}  (same)")
    print(f"  seeded_rng(0,2).random  = {seeded_rng(0, 2).random():.6f}  (different)")
    g = NonRepeating(["A", "B", "C"], random.Random(0))
    print(f"  NonRepeating ×6         = {[g.pick() for _ in range(6)]}")

    # --- 11. Records -------------------------------------------------
    print("\n[11] RECORDS")
    n = Note(0, 960, 60, 100)
    print(f"  Note(0, 960, 60, 100)   = onset={n.onset_tick} "
          f"dur={n.duration_tick} midi={n.midi} "
          f"hz={n.freq_hz:.2f} name={n.name}")

    # --- 12. MIDI I/O ------------------------------------------------
    print("\n[12] MIDI I/O")
    print(f"  vlq(0)                  = {vlq(0)!r}")
    print(f"  vlq(127)                = {vlq(127)!r}")
    print(f"  vlq(128)                = {vlq(128)!r}")
    print(f"  vlq(16383)              = {vlq(16383)!r}")

    # --- 13. Engine --------------------------------------------------
    print("\n[13] ENDLESS ENGINE")
    engine = EndlessEngine(seed=0)
    first = engine.start()
    print(f"  song {first.song_id}: key={first.key_name} "
          f"mode={first.mode} tempo={first.tempo}")
    for _ in range(6):
        t = engine.tick()
        if t is None: break
        if t.kind == "section":
            print(f"    [{t.section:<12}] bars={t.bars:<3} "
                  f"E={t.energy:.2f} notes={len(t.notes)}")
    engine.stop(fade_bars=2)
    while engine.is_alive():
        engine.tick()
    print("  engine dormant")

    print("\n" + "=" * 72)
    print("Demo complete. All helpers operational.")
    print("=" * 72)


if __name__ == "__main__":
    _demo()
