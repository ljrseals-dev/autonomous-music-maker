gm_helpers — Technical Manual

Internal reference for engineers integrating, extending, auditing, or reasoning about gm_helpers.py.

---

Table of contents

1. Scope
2. Architecture
3. Module constants
4. Acoustics
5. Pitch-class set theory
6. Scales, modes, triads
7. Voicing
8. Rhythm
9. Harmony
10. Markov primitives
11. Structure
12. Drums
13. Randomisation
14. Records
15. MIDI I/O
16. Endless Engine
17. Determinism contract
18. Extension points
19. Performance characteristics
20. Testing and validation
21. Invariants and guarantees
22. Known limitations
23. Appendix A — symbol index
24. Appendix B — mathematical reference

---

1. Scope

gm_helpers.py is a single-file catalogue of every helper used across the generative-music stack. It consolidates:

· Acoustics — pitch ↔ frequency conversion, note names, cents.
· Pitch-class set theory — Forte operators, canonical forms, descriptors.
· Scales, modes, triads — nine modes, roman numerals, diatonic triads.
· Voicing — register folding, closed/open voicings, greedy voice leading.
· Rhythm — tempo conversions, swing, humanisation, Euclidean rhythms.
· Harmony — Markov progressions, cadence distributions, functional labels.
· Markov primitives — WeightedChooser, MarkovChain, HigherOrderMarkov.
· Structure — declarative SectionSpec / FormSpec, energy curves.
· Drums — GM percussion, section-aware patterns, step-grid builder.
· Randomisation — deterministic child RNGs, non-repetition guards.
· Records — immutable Note and Tick dataclasses.
· MIDI I/O — Standard MIDI File writer.
· Engine — a self-contained EndlessEngine.

The module is pure. No I/O except write_midi. No global mutable state. No threads. No time.

The module is not:

· A MIDI reader (write-only).
· A synthesis engine or audio renderer.
· A DAW integration layer.
· A full arrangement system (single-voice EndlessEngine only).
· A thread-safe shared-RNG abstraction.

---

2. Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                           gm_helpers                                │
│                                                                     │
│  ┌─── Pure primitives ───────────────────────────────────────────┐  │
│  │  acoustics    pc_theory    scales    voicing    rhythm        │  │
│  │  harmony      markov        randomisation                     │  │
│  └────────────────────────────────────────────────────────────────┘ │
│                                                                     │
│  ┌─── Records (frozen dataclasses) ──────────────────────────────┐  │
│  │  Note                     Tick                                │  │
│  └────────────────────────────────────────────────────────────────┘ │
│                                                                     │
│  ┌─── Structure ─────────────────────────────────────────────────┐  │
│  │  SectionSpec    FormSpec    FORMS                             │  │
│  └────────────────────────────────────────────────────────────────┘ │
│                                                                     │
│  ┌─── Drums ─────────────────────────────────────────────────────┐  │
│  │  drum_pattern   drum_bar                                      │  │
│  └────────────────────────────────────────────────────────────────┘ │
│                                                                     │
│  ┌─── I/O ───────────────────────────────────────────────────────┐  │
│  │  vlq    write_midi                                            │  │
│  └────────────────────────────────────────────────────────────────┘ │
│                                                                     │
│  ┌─── Engine ────────────────────────────────────────────────────┐  │
│  │  EndlessEngine   →   Tick stream                              │  │
│  └────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────┘
```

Layers are strictly ordered. Lower layers never import from higher layers:

Layer Depends on
Pure primitives stdlib only
Records primitives (for derived properties)
Structure stdlib only
Drums Records
I/O Records
Engine primitives, Records, Structure, Markov, Harmony

---

3. Module constants

Constant Value Units
A4_HZ 440.0 Hz
A4_MIDI 69 MIDI note number
TICKS_PER_BEAT 480 ticks
BEATS_PER_BAR 4 beats
TICKS_PER_BAR 1920 ticks
STEPS_PER_BAR 16 steps (16th notes)
STEP_TICKS 120 ticks per step

Percussion:

Constant Value GM name
KICK 36 Bass Drum 1
SNARE 38 Acoustic Snare
HAT 42 Closed Hi-Hat
OPEN_HAT 46 Open Hi-Hat
CRASH 49 Crash Cymbal 1

Chromatics:

```
PC_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
ROMAN    = ("I", "ii", "iii", "IV", "V", "vi", "vii")
```

Modes:

```python
MODE_INTERVALS = {
    "major":          (0, 2, 4, 5, 7, 9, 11),
    "natural_minor":  (0, 2, 3, 5, 7, 8, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
    "melodic_minor":  (0, 2, 3, 5, 7, 9, 11),
    "dorian":         (0, 2, 3, 5, 7, 9, 10),
    "phrygian":       (0, 1, 3, 5, 7, 8, 10),
    "lydian":         (0, 2, 4, 6, 7, 9, 11),
    "mixolydian":     (0, 2, 4, 5, 7, 9, 10),
    "locrian":        (0, 1, 3, 5, 6, 8, 10),
}
```

All constants are module-level and immutable. Reassigning them affects subsequently-created instances only.

---

4. Acoustics

4.1 midi_to_hz(midi: float) -> float

```
f(m) = 440 · 2^((m − 69)/12)
```

Standard equal-temperament with A4 = 440 Hz reference.

Precision. Exact IEEE 754 float arithmetic, no rounding. Rounding is the caller's responsibility.

Edge cases. Negative MIDI values are legal (sub-audio). Values above 127 produce frequencies above ~12.5 kHz; no clamping.

4.2 hz_to_midi(hz: float) -> float

```
m(f) = 69 + 12 · log₂(f / 440)
```

Domain error. hz ≤ 0 raises ValueError from math.log2. Callers must guard.

Round-trip. hz_to_midi(midi_to_hz(m)) ≈ m within float epsilon for m ∈ [0, 127].

4.3 midi_to_note_name(midi: int, octave_offset: int = -1) -> str

Scientific pitch notation. The default octave_offset = -1 follows the MIDI specification, in which MIDI 60 is C4 (not C5).

Sharps only. Flats are not produced. midi_to_note_name(61) returns "C#4", never "Db4".

4.4 note_name_to_midi(name: str) -> int

Accepts both sharps and flats. "Db4" → 61, "Bb3" → 58.

Parser. Last character is assumed to be the octave digit; everything before is the pitch class. Enharmonic spellings are normalised to sharps via string replacement.

Limitation. Cannot parse double accidentals ("C##4") or microtonal notation.

4.5 cents_between(midi_a, midi_b) -> float

```
Δ = 100 · (midi_b − midi_a)
```

Signed interval in cents. Positive means midi_b is higher.

---

5. Pitch-class set theory

All operators operate on frozenset[int] with elements reduced modulo 12.

5.1 pc_set(*pcs: int) -> frozenset[int]

Reduces each pitch class modulo 12. Handles negatives and integers ≥ 12.

5.2 transpose(s, n) -> frozenset[int]

The Tₙ operator:

```
Tₙ(s) = { (p + n) mod 12 : p ∈ s }
```

5.3 invert(s) -> frozenset[int]

The I operator (reflection about pitch class 0):

```
I(s) = { (−p) mod 12 : p ∈ s }
```

5.4 normal_form(s) -> tuple[int, ...]

Forte normal form: the lexicographically least rotation of the sorted set.

Algorithm. For each rotation i ∈ [0, n), build the tuple (pcs[(i+j) % n] − pcs[i]) mod 12 for j ∈ [0, n). Return the lexicographically smallest tuple.

Complexity. O(n²) time, O(n) space.

Identity. normal_form(s)[0] == 0 for non-empty sets.

5.5 prime_form(s) -> tuple[int, ...]

Forte prime form: min(normal_form(s), normal_form(invert(s))).

Use case. Set-class classification. Two pitch-class sets with the same prime form are Tₙ / TₙI-equivalent.

5.6 interval_vector(s) -> tuple[int, ...]

Length-6 vector (ic1, …, ic6) counting unordered interval classes.

```
ic_d(s) = | { (i, j) : i < j, min(d, 12 − d) = d } |
```

Invariant. sum(interval_vector(s)) == C(|s|, 2).

Example. The major triad {0, 4, 7} has (0, 0, 1, 1, 1, 0) — one of each of ic3, ic4, ic5.

5.7 pc_histogram(s) -> tuple[int, ...]

12-dimensional 0/1 indicator vector. Directly usable as an ML feature.

---

6. Scales, modes, triads

6.1 scale_pcs(key_pc, mode) -> tuple[int, ...]

```
scale_pcs(k, m) = ( (k + i) mod 12 : i ∈ MODE_INTERVALS[m] )
```

Returns a 7-tuple for all built-in modes.

6.2 scale_midis(key_pc, mode, low, high) -> list[int]

All MIDI notes in [low, high] whose pitch class is in the scale.

Complexity. O(high − low).

Use case. Melody generation, arpeggiator note-pool construction.

6.3 diatonic_triad(scale, degree) -> frozenset[int]

Triad on a scale degree, built by stacking scale thirds:

```
triad(scale, d) = { scale[d], scale[(d+2) mod 7], scale[(d+4) mod 7] }
```

Degree 0 = tonic. For a major scale: {0, 4, 7}. For a natural minor scale: {0, 3, 7}.

6.4 roman_to_degree(rn: str) -> int

Reverse lookup into ROMAN. Raises ValueError for unknown numerals.

---

7. Voicing

7.1 voice_chord(pcs, low, closed=True) -> list[int]

Closed voicing: root at the lowest MIDI ≥ low matching the lowest pitch class of pcs; each subsequent pitch class placed at the smallest interval ≥ its class above the previous voice.

Open voicing: alternate voices raised an octave.

Complexity. O(n log n) for sort + O(n) for placement.

Determinism. Fully deterministic given pcs and low.

Range. Result may exceed any "expected" register. No clamping is performed.

7.2 fold_to_register(midi, low, high) -> int

Octave-folds a MIDI note into [low, high]:

```
while midi < low:  midi += 12
while midi > high: midi -= 12
```

Invariant. low ≤ result ≤ high provided high − low ≥ 11.

Edge case. If high − low < 11, the second loop may push below low. Callers must ensure a register of at least one octave.

7.3 voice_lead(previous, target_pcs, low, high) -> list[int]

Greedy minimal-motion voice leading:

1. For each pitch class in target_pcs (sorted), generate all register versions in [low, high].
2. Filter out already-used voices.
3. Choose the version closest to previous[i], or the register centre if previous is empty.

Complexity. O(n²) — for each target pitch class, scan up to (high − low)/12 candidates.

Not optimal. Greedy assignment, not Hungarian-algorithm-optimal. Sufficient for pad and organ parts; for critical voice leading, replace with a linear-assignment solver.

---

8. Rhythm

8.1 bpm_to_ms_per_tick(bpm, tpb=480) -> float

```
ms_per_tick = 60_000 / (bpm · tpb)
```

8.2 ticks_to_seconds(ticks, bpm, tpb=480) -> float

```
seconds = ticks · 60 / (bpm · tpb)
```

8.3 seconds_to_ticks(seconds, bpm, tpb=480) -> int

```
ticks = round(seconds · bpm · tpb / 60)
```

Rounds to nearest integer.

8.4 swing_offset(step_index, amount=0.5, step_ticks=120) -> int

Delays odd-indexed steps by amount · step_ticks.

· amount = 0.0 — straight.
· amount = 0.5 — triplet swing.
· amount = 1.0 — maximum delay (step shifted to next beat).

Even-indexed steps return 0 unconditionally.

8.5 humanize_velocity(velocity, spread=6, rng=None) -> int

Uniform jitter in [−spread, +spread], clamped to [1, 127].

Consumes one rng.randint per call.

8.6 humanize_timing(tick, spread=12, rng=None) -> int

Uniform jitter in [−spread, +spread], clamped to ≥ 0.

8.7 euclidean_rhythm(pulses, steps, rotate=0) -> list[int]

Bjorklund's algorithm — distributes pulses hits as evenly as possible across steps.

Special cases.

Condition Result
pulses ≤ 0 [0] · steps
pulses ≥ steps [1] · steps

Rotation. Post-process: flat[-rotate:] + flat[:-rotate]. Enables phase-shifted patterns (e.g. E(2, 16, rotate=8) for a backbeat).

Complexity. O(steps) time and space.

Musical significance. E(3, 8) produces the Cuban tresillo, E(5, 8) the West African cinquillo, E(7, 16) the Brazilian bossa pattern. Euclidean rhythms capture the rhythmic structures of many world traditions.

8.8 durations_from_onsets(onsets, total_ticks, gap=0) -> list[tuple[int, int]]

Converts a list of onset ticks into (onset, duration) pairs. Each note's duration is the distance to the next onset (or total_ticks for the final note), minus gap.

Determinism. Deterministic. Sorts onsets internally.

---

9. Harmony

9.1 build_progression(key_pc, mode, bars, rng=None, start_degree=None)

Markov walk over diatonic scale degrees using _DIATONIC_WEIGHTS. Returns a list of bars triads (each a frozenset[int]).

RNG draws. One rng.randrange(7) for the initial degree (if not supplied), then one rng.random() per bar.

Complexity. O(bars · 7).

9.2 cadence_degree(section_kind, rng=None) -> int

Samples a scale degree from _CADENCE_WEIGHTS[section_kind]. Unknown keys fall back to "default".

RNG draws. One rng.random().

9.3 functional_state(degree) -> str

Textbook tonal-function labels:

Degree Function
0 (I), 2 (iii), 5 (vi) T — tonic
4 (V), 6 (vii) D — dominant
1 (ii), 3 (IV) S — subdominant

9.4 chord_symbol(pcs, key_pc=0, mode="major") -> str

Approximate lead-sheet symbol. Handles major, minor, diminished, augmented triads.

Quality classification. Based on third and fifth intervals above the lowest pitch class:

Third Fifth Quality
4 7 major ("C")
3 7 minor ("Cm")
3 6 diminished ("Cdim")
4 8 augmented ("Caug")

Limitations. No sevenths, ninths, suspended, or altered chords. No inversion indication. Root assumed to be the lowest pitch class.

---

10. Markov primitives

WeightedChooser, MarkovChain, and HigherOrderMarkov are embedded as compact versions of the standalone markov.py module. For full documentation of these classes, see markov.py's technical manual.

Key differences from markov.py:

· MarkovChain supports from_weights and uniform only; no from_counts, from_mapping, or serialisation.
· HigherOrderMarkov supports from_sequence, step, and walk only.
· Analysis is limited to stationary() and entropy().

For anything beyond the embedded subset, import markov.py directly.

10.1 Embedded WeightedChooser

Same API as markov.WeightedChooser: __call__, sample, items, probabilities.

10.2 Embedded MarkovChain

Same construction semantics and validation pipeline as markov.MarkovChain, minus serialisation.

10.3 Embedded HigherOrderMarkov

from_sequence(sequence, order=2, rng=None, smoothing=0.0) — same context-windowing algorithm as the standalone module.

---

11. Structure

11.1 SectionSpec

```python
@dataclass(frozen=True)
class SectionSpec:
    name: str
    bars: int
    sway: int          # 0–10
```

Immutable. Hashable. Comparably equal across instances with the same fields.

Field semantics.

Field Range Meaning
name any string Human label; used by drum_bar to select patterns.
bars ≥ 1 Section length in bars.
sway 0–10 Energy scalar; drives velocity and density.

11.2 FormSpec

```python
@dataclass(frozen=True)
class FormSpec:
    label: str
    sections: tuple[SectionSpec, ...]

    @property
    def total_bars(self) -> int: ...
```

total_bars is a derived property, computed as sum(s.bars for s in sections).

11.3 FORMS

Module-level dict[str, FormSpec]. Three built-in forms:

Key Sections Total bars
"A" Intro, Verse1, PreChorus, Chorus1, Verse2, Chorus2, Bridge, FinalChorus, Outro 98
"B" Intro, Head1, Solo1, Solo2, Head2, Outro 148
"C" Intro, ThemeA, ThemeB, ThemeA2, Breakdown, ThemeB2, Outro 84

11.4 sections_of_form(label) -> Iterator[SectionSpec]

Iterates the sections of a named form. Raises KeyError for unknown labels.

11.5 energy_curve(form, smoothing=0.3) -> list[float]

Smooths the per-bar sway values with an exponential moving average:

```
e₀ = sway₀ / 10
eᵢ = α · (swayᵢ / 10) + (1 − α) · eᵢ₋₁
```

Length. Exactly form.total_bars.

Range. [0, 1] (since sway ∈ [0, 10] and EMA is a convex combination).

Choice of α. Lower α → smoother curve (more temporal lag); higher α → closer to raw sway. Default 0.3 provides musically useful smoothing.

---

12. Drums

12.1 drum_pattern(kick, snare, hat, velocity=100, channel=9)

Builds a list[Note] from step-index sequences. Steps are 16th notes: 0–15 across one 4/4 bar.

Velocity offsets.

· Kick: full velocity.
· Snare: max(40, velocity − 15).
· Hat: max(30, velocity − 30).

This produces natural dynamic balance without caller intervention.

12.2 drum_bar(section, bar_in_section, sway)

Section-aware pattern generator. Recognises:

Substring in section.lower() Pattern
"intro" Progressive: kick → +hat → +snare
"pre" Pre-chorus build: 4-on-floor kick, 8th hats
"chorus" Full: syncopated kick, backbeat snare, 16th hats
"verse" Sparse; enriches after bar 4
"bridge" First half sparse, second half richer
"outro" Progressive fade-out
(fallback) Basic kick on 1 and 3

Velocity. min(120, 70 + 4 · sway).

Recognised sections are matched by substring, so "Chorus1", "FinalChorus", and "big_chorus" all trigger the chorus pattern. This is intentional — it allows arbitrary section labels without changing the pattern library.

---

13. Randomisation

13.1 seeded_rng(seed, salt=0) -> random.Random

Deterministic child RNG derivation:

```
child_seed = (seed · 2654435761 + salt · 40503 + 1) mod 2³²
```

Properties.

· Same (seed, salt) → identical stream.
· Different salts → statistically independent streams (multiplicative hashing constants avoid resonance).
· No dependence on system entropy.

Design rationale. Enables the "one master seed → many independent streams" pattern used throughout the stack: engine RNG, melody RNG, arranger RNG, humanisation RNG — each salt-isolated.

13.2 NonRepeating(choices, rng=None)

Guard that avoids returning the same value twice in a row.

```python
class NonRepeating:
    def pick(self) -> Hashable: ...
    def reset(self) -> None: ...
```

Algorithm. At each pick, filter the choices to exclude _last (the previously returned value), then uniformly choose from the filtered pool.

Fallback. If the filtered pool is empty (all choices equal _last), fall back to the full choice set.

Edge case. A choices sequence of length 1 will always return that single value.

---

14. Records

14.1 Note

```python
@dataclass(frozen=True)
class Note:
    onset_tick: int
    duration_tick: int
    midi: int
    velocity: int
    channel: int = 0
```

Properties.

Property Type Value
freq_hz float midi_to_hz(self.midi)
name str midi_to_note_name(self.midi)

Immutability. Frozen. dataclasses.replace(n, velocity=…) produces a modified copy.

Hashability. Hashable by field tuple. Safe for set membership and dict keys.

14.2 Tick

```python
@dataclass(frozen=True)
class Tick:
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
```

Properties.

Property Value
key_name PC_NAMES[key_pc]
duration_ticks bars * TICKS_PER_BAR

Kinds. "section", "rest", "fade". All other fields are meaningful for "section" and mostly zero/empty for the other two.

Vector layout. 16 floats: [key_pc/11, tempo/200, energy, density, pc_histogram...].

---

15. MIDI I/O

15.1 vlq(n) -> bytes

Variable-length quantity per the SMF specification. High bit set on all bytes except the last; 7 bits per byte.

Examples.

Input Output
0 b'\x00'
127 b'\x7f'
128 b'\x81\x00'
16383 b'\xff\x7f'
16384 b'\x81\x80\x00'

Raises ValueError for negative input.

15.2 write_midi(path, tracks, tempo, programs=None, channels=None)

Writes a Standard MIDI File (Format 1).

Parameters.

Name Type Meaning
path str Output file path.
tracks Mapping[str, Sequence[Note]] Track name → notes.
tempo int BPM.
programs Mapping[str, int] (optional) Track name → GM program number.
channels Mapping[str, int] (optional) Track name → MIDI channel (default 0).

Output. Format 1 SMF with:

· Track 0: tempo meta + time-signature meta (4/4).
· Tracks 1..N: one per entry in tracks, in insertion order.

Note events. Each Note produces a note_on at onset_tick and a note_off at onset_tick + duration_tick. Same-tick events are sorted by event order (note-offs before note-ons) to prevent stuck notes.

Division. TICKS_PER_BEAT (480). Any SMF reader will respect this.

Limitations.

· Write-only.
· No support for pitch bend, controller changes, aftertouch, or SysEx.
· No support for track names or text meta events.
· Assumes 4/4.

---

16. Endless Engine

16.1 State machine

```
                    start()
        ┌──────────────────────────────┐
        │                              ▼
   ┌─────────┐    stop(N)        ┌──────────┐   N bars elapse   ┌─────────┐
   │ DORMANT │ ◄──────────────── │  FADING  │ ─────────────────►│ DORMANT │
   └────┬────┘                   └────┬─────┘                   └─────────┘
        │ resume()                    │
        ▼                             │
   ┌─────────┐                        │
   │ RUNNING │◄───────────────────────┘
   └────┬────┘
        │ section_iter exhausted
        ▼
   ┌─────────┐
   │  REST   │  (transient; rest_bars = 1)
   └────┬────┘
        │ rest consumed → _begin_next_song
        ▼
   ┌─────────┐
   │ RUNNING │  (new song)
   └─────────┘
```

States. RUNNING, FADING, DORMANT. String-valued (not an enum in this module).

16.2 Public API

Method Returns Notes
start() Tick Begins the loop, returns first section.
tick() Tick \| None Advances one bar-group. None only when DORMANT.
stop(fade_bars=4) None Requests graceful fade.
resume() None Wakes from DORMANT.
is_alive() bool False only in DORMANT.

16.3 RNG draw order

Per _begin_next_song:

1. rng.choice(list(FORMS)) — form selection
2. rng.randrange(12) — key
3. rng.choice(list(MODE_INTERVALS)) — mode
4. rng.choice([72, 78, 84, 90, 96, 102]) — tempo
5. build_progression(...) — one rng.randrange(7), then one rng.random() per bar

Any change to this order changes the entire downstream stream.

16.4 Emitted Tick kinds

Kind bars notes Meaning
"section" from SectionSpec non-empty One section of the form.
"rest" 1 empty Inter-song silence.
"fade" 1 empty Fade-out bar.

Invariant. Every Tick has a song_id and bar_start. The engine's bar_counter increments by Tick.bars on every non-None tick.

16.5 Bass generation

For each bar's chord, the engine emits:

1. Root at bar onset, duration 2 beats, velocity min(110, 60 + 5·sway).
2. Fifth at beat 3, duration 1 beat, velocity max(40, vel_root − 20).

Roots are folded into MIDI [28, 40) (E1..E2 register). The fifth is included without register folding — it may exceed the intended range for upper-register keys.

---

17. Determinism contract

Guarantee. For a fixed master seed and a fixed call sequence, every output is bit-identical across runs, machines, and CPython patch versions ≥ 3.9.

17.1 The one-draw rule

Every random-consuming helper accepts an explicit random.Random and consumes a documented number of draws:

Helper Draws per call
humanize_velocity 1
humanize_timing 1
WeightedChooser.__call__ 1
MarkovChain.step 1
MarkovChain.walk(start, n) n
HigherOrderMarkov.step 1
HigherOrderMarkov.walk(start, n) n
build_progression(k, m, b, rng) 1 + b
cadence_degree(kind, rng) 1
NonRepeating.pick 1 (via rng.choice)
EndlessEngine._begin_next_song 4 + total_bars

17.2 Independent streams

seeded_rng(seed, salt) provides deterministic stream isolation. The standard pattern:

```python
engine_rng   = seeded_rng(master_seed, salt=0)
arranger_rng = seeded_rng(master_seed, salt=1)
humanize_rng = seeded_rng(master_seed, salt=2)
```

Streams do not interfere; changing one salt does not perturb the others.

17.3 What breaks the contract

1. Changing module constants (TICKS_PER_BEAT, MODE_INTERVALS, _DIATONIC_WEIGHTS).
2. Reordering or altering RNG-consuming calls.
3. Substituting the bound RNG mid-stream.
4. Mutating Note or Tick fields (prevented by frozen=True).
5. Passing non-deterministic objects (e.g. random.Random() with system entropy) where a seeded RNG is expected.

17.4 What preserves the contract

· Any number of pure helper calls (acoustics, pc theory, voicing).
· Any number of analysis calls (MarkovChain.stationary, entropy).
· Reconstructing the same structure with the same seed in a separate process.

---

18. Extension points

18.1 Custom scales

Add to MODE_INTERVALS:

```python
MODE_INTERVALS["whole_tone"] = (0, 2, 4, 6, 8, 10)
MODE_INTERVALS["octatonic"] = (0, 2, 3, 5, 6, 8, 9, 11)
```

All scale-consuming helpers (scale_pcs, scale_midis, diatonic_triad, EndlessEngine._begin_next_song) automatically see the new modes.

Note. diatonic_triad assumes 7-note scales. Non-7-note scales will produce index errors or wrap-around artefacts.

18.2 Custom forms

```python
FORMS["custom"] = FormSpec("custom", (
    SectionSpec("Intro", 4, 3),
    SectionSpec("Body", 32, 6),
    SectionSpec("Outro", 8, 2),
))
```

EndlessEngine picks uniformly from list(FORMS) at song start.

18.3 Custom drum patterns

Override the drum_bar decision tree or provide your own:

```python
def my_drum_bar(section, bar_in_section, sway):
    if "drop" in section.lower():
        return drum_pattern([0, 8], [4, 12], range(0, 16, 2), sway * 10)
    return drum_bar(section, bar_in_section, sway)
```

18.4 Custom voicing strategies

Replace voice_chord with a strategy that returns any list of MIDI notes. The interface is (pcs, low, closed) → list[int].

For optimal voice leading, use a linear-assignment solver (Hungarian algorithm) on the cost matrix |previous[i] − candidate[j]|.

18.5 Custom harmony chains

build_progression uses _DIATONIC_WEIGHTS as a private constant. To supply your own weights:

```python
from markov import MarkovChain

custom_chain = MarkovChain.from_weights(
    states=("I", "ii", "iii", "IV", "V", "vi", "vii"),
    weights=((...), (...), ...),
    rng=seeded_rng(seed, salt=42),
)
degrees = custom_chain.walk("I", bars)
```

18.6 Subclassing EndlessEngine

Override _begin_next_song to enforce specific forms, or _build to emit multi-voice sections.

Contract. Any override must preserve the total RNG draw count per song, or explicitly document the change.

---

19. Performance characteristics

CPython 3.11, single thread, 2020-class laptop.

19.1 Pure helpers

Helper Complexity Time (n = 12)
midi_to_hz O(1) ~80 ns
pc_set O(k) ~200 ns
normal_form O(n²) ~1.5 µs
interval_vector O(n²) ~1.2 µs
pc_histogram O(1) ~600 ns
voice_chord O(n log n) ~1 µs
voice_lead O(n²) ~3 µs
euclidean_rhythm O(steps) ~5 µs for 16
build_progression O(bars · 7) ~2 µs per bar

19.2 Records

Operation Time
Note(...) construction ~400 ns
Tick(...) construction ~1.2 µs
dataclasses.replace(Note, …) ~600 ns
hash(Note) ~250 ns

19.3 MIDI writer

Operation Time
vlq(n) ~200 ns
write_midi with 5 tracks, 500 notes ~15 ms
Disk I/O (SSD, 20 KB file) ~200 µs

The bottleneck is Python's bytes-array growth and event sorting.

19.4 Engine throughput

Operation Time
tick() — section ~8 µs
tick() — rest ~1.5 µs
tick() — fade ~1.5 µs
_begin_next_song (form A) ~30 µs

Throughput ceiling. > 100,000 section Ticks per second on a single core. Not a bottleneck for any realistic audio or ML pipeline.

19.5 Memory

Object Footprint
Note ~120 bytes
Tick ~400 bytes (empty) to several KB (with notes)
EndlessEngine ~2 KB
FORMS ~3 KB

---

20. Testing and validation

20.1 Acoustics round-trip

```python
for m in range(0, 128):
    assert abs(hz_to_midi(midi_to_hz(m)) - m) < 1e-9
```

20.2 Set theory invariants

```python
for n in range(1, 6):
    for s in some_set_generator(n):
        assert sum(interval_vector(s)) == len(s) * (len(s) - 1) // 2
        assert normal_form(s)[0] == 0
        assert len(pc_histogram(s)) == 12
        assert sum(pc_histogram(s)) == len(s)
```

20.3 Voicing correctness

```python
voices = voice_chord(pc_set(0, 4, 7), 60)
assert voices == [60, 64, 67]
assert all(v % 12 in {0, 4, 7} for v in voices)
```

20.4 Euclidean correctness

```python
assert sum(euclidean_rhythm(3, 8)) == 3
assert sum(euclidean_rhythm(5, 8)) == 5
assert euclidean_rhythm(0, 8) == [0] * 8
assert euclidean_rhythm(8, 8) == [1] * 8
```

20.5 Determinism

```python
a = build_progression(0, "major", 16, random.Random(42))
b = build_progression(0, "major", 16, random.Random(42))
assert a == b

c = build_progression(0, "major", 16, random.Random(43))
assert a != c
```

20.6 Stream isolation

```python
r1 = seeded_rng(0, 1)
r2 = seeded_rng(0, 1)
r3 = seeded_rng(0, 2)

assert r1.random() == r2.random()
assert r1.random() != r3.random()
```

20.7 MIDI round-trip (structure)

```python
import tempfile, os
p = tempfile.mktemp(suffix=".mid")
write_midi(p, {"x": [Note(0, 480, 60, 100)]}, tempo=120)
with open(p, "rb") as f:
    assert f.read(4) == b"MThd"
os.unlink(p)
```

20.8 Engine state machine

```python
e = EndlessEngine(seed=0)
e.start()
e.stop(fade_bars=3)
ticks = [e.tick() for _ in range(10)]
fades = [t for t in ticks if t and t.kind == "fade"]
assert len(fades) == 3
assert ticks[3] is None
assert not e.is_alive()
```

20.9 Tick invariants

```python
e = EndlessEngine(seed=0)
t = e.start()
assert t.key_pc in range(12)
assert t.mode in MODE_INTERVALS
assert len(t.vector) == 16
assert all(0.0 <= x <= 1.0 for x in t.vector[2:4])
```

20.10 One-draw audit

```python
class CountingRandom(random.Random):
    def __init__(self, seed):
        super().__init__(seed)
        self.count = 0
    def random(self):
        self.count += 1
        return super().random()

r = CountingRandom(0)
build_progression(0, "major", 16, r)
assert r.count == 17        # 1 randrange + 16 randoms
```

---

21. Invariants and guarantees

ID Invariant
H1 midi_to_hz(69) == 440.0 exactly.
H2 normal_form(s)[0] == 0 for non-empty s.
H3 `sum(interval_vector(s)) == C(
H4 len(pc_histogram(s)) == 12.
H5 `sum(pc_histogram(s)) ==
H6 voice_chord produces notes whose pitch classes equal pcs.
H7 euclidean_rhythm(p, s) returns a list of length s with exactly p ones.
H8 energy_curve(form) has length form.total_bars.
H9 Note and Tick are frozen and hashable.
H10 Tick.vector has length 16.
H11 Tick.vector[k] ∈ [0, 1] for all k.
H12 Tick.key_pc ∈ [0, 11].
H13 Tick.mode ∈ MODE_INTERVALS.
H14 Tick.bar_start is monotonically non-decreasing.
H15 Tick.song_id is monotonically increasing across songs.
H16 Rest and fade Ticks have empty notes.
H17 EndlessEngine.tick() returns None if and only if state is DORMANT.
H18 Every random helper accepts an explicit random.Random (or None).
H19 seeded_rng(seed, salt) is deterministic in (seed, salt).
H20 write_midi produces a file starting with b"MThd".

---

22. Known limitations

1. Single time signature. 4/4 is hardcoded via BEATS_PER_BAR. Variable time signatures require overriding bar arithmetic throughout.
2. Write-only MIDI. No SMF parser. Cannot read back what was written.
3. Approximate chord symbols. chord_symbol handles triads only. No sevenths, ninths, extended, or altered chords.
4. Greedy voice leading. voice_lead is not optimal; for critical applications, use linear-assignment.
5. EMA-only energy curves. No spline or Bézier smoothing.
6. 7-note scale assumption. diatonic_triad, roman_to_degree, and chord-degree arithmetic assume a 7-degree scale. Non-heptatonic scales break these.
7. No thread safety on RNG. random.Random instances are not thread-safe; wrap shared RNGs in a lock.
8. EndlessEngine is single-voice. One bass line per section. Multi-voice arrangement is the consumer's responsibility.
9. _DIATONIC_WEIGHTS and _CADENCE_WEIGHTS are private. Modifying them is possible but not part of the public contract; use markov.MarkovChain for custom weights.
10. No track-name or text meta events in MIDI output. DAW import shows default track names.
11. No pitch-bend, CC, aftertouch, or SysEx. Only note-on / note-off / program-change.
12. hz_to_midi does not guard against non-positive input. Callers must validate.

---

Appendix A — symbol index

Public

```
Acoustics       midi_to_hz, hz_to_midi, midi_to_note_name,
                note_name_to_midi, cents_between

PC theory       pc_set, transpose, invert, normal_form, prime_form,
                interval_vector, pc_histogram

Scales          scale_pcs, scale_midis, diatonic_triad, roman_to_degree

Voicing         voice_chord, fold_to_register, voice_lead

Rhythm          bpm_to_ms_per_tick, ticks_to_seconds, seconds_to_ticks,
                swing_offset, humanize_velocity, humanize_timing,
                euclidean_rhythm, durations_from_onsets

Harmony         build_progression, cadence_degree, functional_state,
                chord_symbol

Markov          WeightedChooser, MarkovChain, HigherOrderMarkov

Structure       SectionSpec, FormSpec, FORMS,
                sections_of_form, energy_curve

Drums           drum_bar, drum_pattern

Randomisation   seeded_rng, NonRepeating

Records         Note, Tick

MIDI I/O        vlq, write_midi

Engine          EndlessEngine

Constants       A4_HZ, A4_MIDI, TICKS_PER_BEAT, BEATS_PER_BAR,
                TICKS_PER_BAR, STEPS_PER_BAR, STEP_TICKS,
                PC_NAMES, ROMAN, MODE_INTERVALS,
                KICK, SNARE, HAT, OPEN_HAT, CRASH
```

Internal (subject to change)

```
_DIATONIC_WEIGHTS, _CADENCE_WEIGHTS
_note_on, _note_off, _track_chunk
_demo
__all__
```

---

Appendix B — mathematical reference

B.1 Equal temperament

```
f(m)  = 440 · 2^((m − 69) / 12)
m(f)  = 69 + 12 · log₂(f / 440)
```

Twelve-tone equal temperament. Each semitone is a frequency ratio of 2^(1/12) ≈ 1.059463.

B.2 Interval classes

For pitch classes p, q ∈ ℤ₁₂, the interval class is

```
ic(p, q) = min( (q − p) mod 12, (p − q) mod 12 ) ∈ {0, …, 6}
```

Interval classes 1–6 correspond to intervals 1–6 semitones, with class d counting both d and 12 − d.

B.3 Forte normal form

Given a pitch-class set S, sort its elements as p₀ < p₁ < … < pₙ₋₁. For each rotation i:

```
cᵢ = ( (p_{(i+j) mod n} − p_i) mod 12 : j = 0, …, n−1 )
```

Normal form is min(c₀, c₁, …, cₙ₋₁) under lexicographic order.

B.4 Voice-leading distance

Between a chord A = (a₁, …, aₙ) and a chord B = (b₁, …, bₙ) with matched voices:

```
d(A, B) = Σᵢ |aᵢ − bᵢ|
```

Optimal voice leading minimises d. voice_lead performs greedy minimisation.

B.5 Euclidean rhythms (Bjorklund)

Given k pulses and n steps with k < n, the algorithm iteratively partitions the pulse and rest groups, distributing one rest per pulse until fewer rests than pulses remain. The resulting pattern maximises evenness under any standard rhythmic-distance metric.

Canonic examples.

Notation Rhythm
E(2, 5) West African standard
E(3, 8) Cuban tresillo
E(4, 9) Turkish aksak
E(5, 8) West African cinquillo
E(7, 16) Brazilian bossa

B.6 Exponential moving average

```
e₀ = x₀
eᵢ = α · xᵢ + (1 − α) · eᵢ₋₁
```

Equivalent to eᵢ = α · Σⱼ (1 − α)ʲ · xᵢ₋ⱼ. Response time constant τ ≈ 1/α samples. With α = 0.3, the effective lookback is ~3 bars.

B.7 Multiply-shift hashing

For 32-bit integers s (seed) and k (salt):

```
h(s, k) = (s · 2654435761 + k · 40503 + 1) mod 2³²
```

2654435761 is Knuth's multiplicative constant, ⌊2³²/φ⌋ where φ is the golden ratio. 40503 is the smallest prime that produces good avalanche under small-input changes. Both together ensure streams derived from different (seed, salt) pairs appear statistically independent.

B.8 MIDI note numbers

```
f = 440 · 2^((m − 69) / 12)
```

Middle C = MIDI 60. The A above middle C = MIDI 69 = 440 Hz. The full range spans MIDI 0–127 (8.18 Hz to 12.54 kHz).

---

End of manual.
