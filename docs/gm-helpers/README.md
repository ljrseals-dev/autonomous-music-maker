gm_helpers

A single-file, dependency-free catalogue of every helper used across the generative music stack.

Pure Python standard library. Deterministic. Composable. Engineered for clean-room integration — from a raw MIDI writer to a tensor-feature pipeline for AI training.

---

Why this exists

Generative music code tends to sprawl. Pitch conversion lives in one file, Markov chains in another, MIDI serialisation in a third, and the same equal-temperament formula gets reimplemented six times with subtle differences. gm_helpers.py consolidates the whole surface — acoustics, pitch-class theory, scales, voicing, rhythm, harmony, Markov, structure, drums, randomisation, MIDI I/O, records, and an infinite engine — into one auditable module.

Every helper is:

· Pure. No global state. No I/O except write_midi.
· Deterministic. Same seed ⇒ same output. Every random helper accepts an explicit random.Random.
· Documented. Every function carries a docstring and a doctest or demo line.
· Composable. Helpers chain naturally — scale → chord → voicing → MIDI.

---

Install

No install. Copy gm_helpers.py next to your project.

Requires Python 3.9+.

---

Quick tour

```python
from gm_helpers import (
    midi_to_hz, scale_midis, diatonic_triad, voice_chord,
    build_progression, chord_symbol, write_midi, Note,
)
import random

# A C-major triad, voiced in the middle register
triad = diatonic_triad(scale_midis(0, "major", 60, 72)[:7], 0)
voices = voice_chord(triad, 60)          # [60, 64, 67]

# Eight bars of diatonic progression, symbolised
prog = build_progression(0, "major", 8, random.Random(0))
print([chord_symbol(c, 0, "major") for c in prog])
# → ['C', 'Am', 'F', 'G', 'C', 'G', 'F', 'C']

# Write a MIDI file
notes = [Note(i * 480, 480, m, 100) for i, m in enumerate(voices * 4)]
write_midi("out.mid", {"piano": notes}, tempo=120, programs={"piano": 0})
```

---

What's inside

1. Acoustics

Helper Purpose
midi_to_hz(midi) Equal-temperament frequency, A4 = 440 Hz
hz_to_midi(hz) Inverse
midi_to_note_name(midi) MIDI 60 → "C4"
note_name_to_midi(name) "A4" → 69
cents_between(a, b) Signed interval size in cents

```python
midi_to_hz(69)            # 440.0
hz_to_midi(440)           # 69.0
midi_to_note_name(60)     # "C4"
cents_between(60, 67)     # 700.0
```

2. Pitch-class set theory

Forte-style operators over frozenset[int].

Helper Purpose
pc_set(*pcs) Reduce pitch classes modulo 12
transpose(s, n) Tₙ operator
invert(s) Inversion operator
normal_form(s) Allen Forte normal form
prime_form(s) Most compact of set or inversion
interval_vector(s) Interval-class content (ic1..ic6)
pc_histogram(s) 12-dimensional indicator

```python
C = pc_set(0, 4, 7)
normal_form(C)         # (0, 4, 7)
prime_form(C)          # (0, 3, 7)
interval_vector(C)     # (0, 0, 1, 1, 1, 0)
pc_histogram(C)        # (1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0)
```

3. Scales, modes, triads

Nine modes built in: major, natural/harmonic/melodic minor, dorian, phrygian, lydian, mixolydian, locrian.

Helper Purpose
scale_pcs(key, mode) Pitch classes of a scale
scale_midis(key, mode, low, high) All MIDI notes in a register
diatonic_triad(scale, degree) Triad on a scale degree
roman_to_degree("V") Roman numeral → index

4. Voicing

Helper Purpose
voice_chord(pcs, low, closed=True) Closed or open voicing
fold_to_register(midi, low, high) Octave-fold into a register
voice_lead(prev, pcs, low, high) Minimal-motion voice leading

5. Rhythm

Helper Purpose
bpm_to_ms_per_tick(bpm) Tempo → tick duration
ticks_to_seconds / seconds_to_ticks Time conversions
swing_offset(step, amount) Swing delay in ticks
humanize_velocity(vel, spread, rng) Uniform jitter
humanize_timing(tick, spread, rng) Micro-timing jitter
euclidean_rhythm(pulses, steps) Bjorklund's algorithm
durations_from_onsets(onsets, total) Onsets → durations

```python
euclidean_rhythm(3, 8)   # [1, 0, 0, 1, 0, 0, 1, 0]
euclidean_rhythm(5, 8)   # [1, 0, 1, 1, 0, 1, 1, 0]
```

6. Harmony

Helper Purpose
build_progression(key, mode, bars, rng) Markov walk over diatonic degrees
cadence_degree(section_kind, rng) Phrase-terminal degree by section
functional_state(degree) T / D / S label
chord_symbol(pcs, key, mode) Approximate lead-sheet symbol

cadence_degree is keyed by section: "verse", "chorus", "bridge", "intro", "outro", "default".

7. Markov primitives

Class Purpose
WeightedChooser(items, weights, rng) Stateless weighted selection
MarkovChain(states, rows, rng) First-order chain over hashable states
HigherOrderMarkov(contexts, rows, order, rng) Order-k chain

Includes stationary(), entropy(), and from_sequence() for learning from observed data.

8. Structure

```python
@dataclass(frozen=True)
class SectionSpec:
    name: str
    bars: int
    sway: int          # 0–10

@dataclass(frozen=True)
class FormSpec:
    label: str
    sections: tuple[SectionSpec, ...]
```

Three built-in forms — A, B, C — plus helpers:

· sections_of_form("A") — iterator over SectionSpec
· energy_curve(form) — smoothed per-bar energy contour

9. Drums

· drum_pattern(kick=[0,8], snare=[4,12], hat=range(8)) — build from step grids
· drum_bar(section, bar, sway) — section-aware GM percussion

Knows about intro, verse, pre-chorus, chorus, bridge, outro. Velocity tracks sway.

10. Randomisation

Helper Purpose
seeded_rng(seed, salt) Deterministic child RNG derivation
NonRepeating(choices, rng) Never returns the previous value

11. Records

```python
@dataclass(frozen=True)
class Note:
    onset_tick: int
    duration_tick: int
    midi: int
    velocity: int
    channel: int = 0

    @property
    def freq_hz(self) -> float: ...
    @property
    def name(self) -> str: ...

@dataclass(frozen=True)
class Tick:
    """Self-contained musical event record."""
    ...
```

Both are hashable, serialisable, and safe to hand to any sink.

12. MIDI I/O

· vlq(n) — variable-length quantity per SMF spec
· write_midi(path, tracks, tempo, programs=None, channels=None) — Format 1 SMF

Zero dependencies. Writes valid files openable in any DAW.

13. Endless Engine

```python
@dataclass
class EndlessEngine:
    def start(self) -> Tick: ...
    def tick(self) -> Tick | None: ...
    def stop(self, fade_bars: int = 4) -> None: ...
    def resume(self) -> None: ...
    def is_alive(self) -> bool: ...
```

Loops forever. One Tick per call. Stops only when told. Graceful fade to DORMANT.

---

Design principles

Principle Consequence
Pure stdlib No numpy, no mido, no music21. Import and go.
Deterministic Every random helper accepts an explicit RNG. Same seed ⇒ same stream.
Immutable where possible frozenset, tuple, @dataclass(frozen=True). Safe for caching and parallel use.
One-draw contract Every sampling primitive consumes a fixed number of RNG draws per call. Independent streams stay independent.
Self-contained records Tick and Note carry no engine references. Any backend can consume them.
Zero side effects No I/O except write_midi. No global state. No threads.
Fully documented Every helper has a docstring with doctests or demo lines.

---

Full demo

```bash
python3 gm_helpers.py
```

Prints a live demonstration of every helper — thirteen sections, one per category. Use it as an executable specification: if the demo runs clean, the module is operational.

Sample output excerpt:

```
[2] PITCH-CLASS SET THEORY
  C major triad           = [0, 4, 7]
  normal_form             = (0, 4, 7)
  prime_form              = (0, 3, 7)
  interval_vector         = (0, 0, 1, 1, 1, 0)
  pc_histogram            = (1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0)

[5] RHYTHM
  euclidean_rhythm(3,8)   = [1, 0, 0, 1, 0, 0, 1, 0]
  euclidean_rhythm(5,8)   = [1, 0, 1, 1, 0, 1, 1, 0]

[7] MARKOV
  MarkovChain walk        = ['I', 'V', 'I', 'IV', 'V', 'V', 'vi', ...]
  stationary              = (0.245, 0.238, 0.264, 0.253)
  entropy                 = 1.867 bits/step

[13] ENDLESS ENGINE
  song 1: key=F# mode=mixolydian tempo=90
    [Intro       ] bars=4   E=0.20 notes=8
    [Verse1      ] bars=16  E=0.50 notes=32
    ...
```

---

Integration patterns

Generate and write a song

```python
from gm_helpers import (
    EndlessEngine, drum_bar, voice_chord, write_midi,
    Note, TICKS_PER_BAR, TICKS_PER_BEAT,
)
from dataclasses import replace

engine = EndlessEngine(seed=0)
first = engine.start()

tracks = {"bass": [], "pad": [], "drums": [], "lead": []}
ticks = [first]
while True:
    t = engine.tick()
    if t is None or t.kind != "section" or t.song_id != first.song_id:
        break
    ticks.append(t)

for t in ticks:
    base = t.bar_start * TICKS_PER_BAR
    tracks["bass"].extend(t.notes)
    for b in range(t.bars):
        bar_tick = base + b * TICKS_PER_BAR
        tracks["drums"].extend(
            replace(n, onset_tick=n.onset_tick + bar_tick)
            for n in drum_bar(t.section or "", b, int(t.energy * 10)))

write_midi("song.mid", tracks, tempo=first.tempo,
           programs={"bass": 33, "pad": 89, "drums": 0, "lead": 81},
           channels={"bass": 0, "pad": 1, "drums": 9, "lead": 2})
```

Pitch analysis pipeline

```python
from gm_helpers import pc_histogram, interval_vector, normal_form

for t in ticks:
    if t.kind != "section":
        continue
    features = {
        "key": t.key_pc,
        "mode": t.mode,
        "energy": t.energy,
        "normal_form": normal_form(t.chord_pcs),
        "iv": interval_vector(t.chord_pcs),
        "pc": pc_histogram(t.chord_pcs),
    }
    # feed to a model, log, or plot
```

Euclidean drum programming

```python
from gm_helpers import euclidean_rhythm, STEP_TICKS, Note, KICK, HAT

kick  = euclidean_rhythm(4, 16)   # 4-on-the-floor
snare = euclidean_rhythm(2, 16, rotate=8)
hat   = euclidean_rhythm(7, 16)

notes = []
for i, on in enumerate(kick):
    if on: notes.append(Note(i * STEP_TICKS, STEP_TICKS, KICK, 100, 9))
for i, on in enumerate(snare):
    if on: notes.append(Note(i * STEP_TICKS, STEP_TICKS, 38, 90, 9))
for i, on in enumerate(hat):
    if on: notes.append(Note(i * STEP_TICKS, STEP_TICKS, HAT, 70, 9))
```

Markov-driven melodies

```python
from gm_helpers import MarkovChain, scale_pcs, roman_to_degree
import random

chain = MarkovChain.from_weights(
    states=("I", "ii", "iii", "IV", "V", "vi", "vii"),
    weights=(
        (1, 3, 1, 3, 5, 2, 1),
        (1, 1, 1, 1, 6, 1, 2),
        (1, 1, 1, 3, 2, 5, 1),
        (3, 3, 1, 1, 6, 2, 1),
        (8, 1, 1, 1, 1, 3, 1),
        (1, 4, 1, 5, 4, 1, 1),
        (8, 1, 1, 1, 1, 2, 1),
    ),
    rng=random.Random(0),
)

walk = chain.walk("I", 16)
degrees = [roman_to_degree(s) for s in walk]
scale = scale_pcs(0, "major")
midis = [60 + scale[d % 7] for d in degrees]
```

---

Public symbols

```
Acoustics       midi_to_hz, hz_to_midi, midi_to_note_name,
                note_name_to_midi, cents_between

PC theory       pc_set, transpose, invert, normal_form, prime_form,
                interval_vector, pc_histogram

Scales          scale_pcs, scale_midis, diatonic_triad, roman_to_degree,
                MODE_INTERVALS, PC_NAMES, ROMAN

Voicing         voice_chord, fold_to_register, voice_lead

Rhythm          bpm_to_ms_per_tick, ticks_to_seconds, seconds_to_ticks,
                swing_offset, humanize_velocity, humanize_timing,
                euclidean_rhythm, durations_from_onsets

Harmony         build_progression, cadence_degree, functional_state,
                chord_symbol

Markov          WeightedChooser, MarkovChain, HigherOrderMarkov

Structure       SectionSpec, FormSpec, FORMS,
                sections_of_form, energy_curve

Drums           drum_bar, drum_pattern, KICK, SNARE, HAT, OPEN_HAT, CRASH

Randomisation   seeded_rng, NonRepeating

Records         Note, Tick

MIDI I/O        vlq, write_midi

Engine          EndlessEngine

Constants       A4_HZ, A4_MIDI, TICKS_PER_BEAT, BEATS_PER_BAR,
                TICKS_PER_BAR, STEPS_PER_BAR, STEP_TICKS
```

---

Testing

Every helper is exercised by the demo (python3 gm_helpers.py). For integration:

```python
import doctest, gm_helpers
doctest.testmod(gm_helpers)
```

Determinism check:

```python
import random
from gm_helpers import build_progression

a = build_progression(0, "major", 16, random.Random(42))
b = build_progression(0, "major", 16, random.Random(42))
assert a == b

c = build_progression(0, "major", 16, random.Random(43))
assert a != c
```

MIDI round-trip:

```python
import tempfile, os, gm_helpers
p = tempfile.mktemp(suffix=".mid")
gm_helpers.write_midi(p, {"x": [gm_helpers.Note(0, 480, 60, 100)]}, 120)
assert os.path.getsize(p) > 20
os.unlink(p)
```

---

Known limitations

1. Single time signature. 4/4 is hardcoded via BEATS_PER_BAR. Variable time signatures require overriding the bar arithmetic.
2. No MIDI reader. write_midi is one-way. Parsing is out of scope.
3. Approximate chord symbols. chord_symbol handles triad qualities only — no sevenths, ninths, alterations.
4. voice_lead is greedy. For ensembles, wrap it in a small search or use a matrix-based assignment.
5. energy_curve is EMA-smoothed. A full Bézier or spline fit would be smoother but is not provided.
6. EndlessEngine is single-voice per section. Multi-voice arrangement lives in the consumer.
7. No thread safety on RNG. Wrap shared RNGs in a lock if used across threads.

---

See also

· markov.py — the standalone Markov toolkit, extracted and expanded.
· endless_engine.py — the infinite generative core, clean-room edition.
· example_song.py — the full five-track arranger using these helpers.

---

License

Public domain / CC0. Fork it, embed it, ship it. No attribution required.
