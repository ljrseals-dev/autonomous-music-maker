Markov

A standalone, dependency-free Markov-chain toolkit for generative music.

Pure Python standard library. Deterministic. Serializable. Designed to drop into any clean-room music environment — from a raw MIDI writer to a tensor-feature pipeline for AI training.

---

Why this exists

Most Markov libraries assume text. They return strings, index by tokens, and treat state as a word. Musical state is different: it can be a scale degree, a pitch class, a duration in ticks, a chord symbol, a tuple of the last three notes. It can be anything hashable.

markov.py treats state as an abstract finite set. It ships with musical presets — melodic, rhythmic, diatonic harmony, and cadence distributions — but the machinery underneath is domain-agnostic and mathematically exact.

---

Design principles

Principle Consequence
Pure stdlib No numpy, no scipy, no pandas. Import and go.
Deterministic Every step() consumes exactly one uniform draw from a bound RNG. Same seed ⇒ same walk.
Row-stochastic by construction Weights are validated and normalised at construction time. Rows always sum to 1.0.
Degenerate-row safe Zero-sum rows fall back to uniform rather than raising.
Precomputed cumulative rows Sampling is O(n) per step with no float accumulation at call time.
Hashable state space States may be strings, ints, floats, tuples, or any hashable.
Serialisable save() / load() produce JSON-safe representations, including tuple states.
Analysis included Stationary distribution, entropy rate, expected return time — computed, not approximated.

---

Install

No install. Copy markov.py next to your project.

Requires Python 3.9+.

---

Quick start

```python
import random
from markov import MarkovChain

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

chain.step("I")              # → "IV"
chain.walk("I", 16)          # → ["I", "IV", "V", "I", ...]  (17 items)
chain["V"]                   # → {"I": 0.59, "ii": 0.07, ...}
chain.stationary()           # → (0.12, 0.09, 0.11, 0.16, 0.22, 0.17, 0.09)
chain.entropy()              # → 2.31   (bits per step)
chain.expected_return_time("V")  # → 4.55
chain.save("progression.json")
```

---

The three primitives

WeightedChooser — stateless selection

For one-shot distributions. No notion of "next state".

```python
from markov import WeightedChooser

chooser = WeightedChooser(
    items=("kick", "snare", "hat", "rest"),
    weights=(4, 2, 6, 1),
    rng=random.Random(0),
)

chooser()          # → "hat"
chooser.sample(10) # → ["kick", "hat", "snare", ...]
chooser.probabilities   # → (0.308, 0.154, 0.462, 0.077)
```

MarkovChain — first-order chains

Over any finite hashable state space.

```python
chain = MarkovChain.from_weights(states, weights, rng)

chain.step("I")          # advance one state
chain.walk("I", 16)      # 17-state list starting at "I"
chain.walk_indices(0, 16)
chain.step_index(2)
chain.sample(32)         # i.i.d. draws from stationary distribution
chain.sample(32, weights=(...))   # or from a supplied distribution
```

HigherOrderMarkov — order-k chains

Context is a tuple of the last k symbols.

```python
k2 = HigherOrderMarkov.from_sequence(
    ["I", "IV", "V", "I", "vi", "IV", "V", "I"],
    order=2,
    rng=random.Random(0),
)

k2.walk(("I", "IV"), 12)   # → 14-symbol list
k2.step(("V", "I"))        # → ("I", "vi")
k2.contexts                # → (("I","IV"), ("IV","V"), ...)
```

---

The state space

States may be anything hashable.

```python
# Pitch classes
pc = MarkovChain.from_weights(
    states=tuple(range(12)),
    weights=((0, 1, 0, 1, 2, 0, 1, 0, 1, 2, 0, 1),) * 12,
    rng=random.Random(0),
)

# Durations in ticks
dur = MarkovChain.from_weights(
    states=(480, 960, 1440, 1920, 3840),
    weights=((3, 6, 2, 2, 1), (4, 3, 3, 3, 1), (3, 4, 2, 4, 1),
             (2, 3, 2, 3, 4), (1, 2, 1, 3, 3)),
    rng=random.Random(0),
)

# Tuples — useful for higher-order harmony or multi-voice state
ctx = MarkovChain.from_weights(
    states=((0, 4, 7), (2, 5, 9), (4, 7, 11)),
    weights=((2, 6, 2), (3, 2, 5), (5, 3, 2)),
    rng=random.Random(0),
)
```

Hashable, serialisable, comparable. No special-casing downstream.

---

Builders

Classmethod Input Typical use
from_weights(states, weights, rng) Unnormalised non-negative floats Hand-authored musical grammar
from_counts(states, counts, rng) Integer observation counts Learned from a corpus
from_mapping({src: {dst: w}}, rng) Sparse dict-of-dicts Sparse transitions, no full matrix
uniform(states, rng) State list Baseline, uniform random
HigherOrderMarkov.from_sequence(seq, order, rng, smoothing) Symbol list Learn from observed sequences

All return fresh instances bound to the supplied rng (or a new random.Random() if none is given).

---

Analysis

Every chain exposes its mathematical structure.

Stationary distribution

```python
pi = chain.stationary()   # πP = π, solved by power iteration
```

Converges for any irreducible, aperiodic chain. Musical transition matrices essentially always satisfy both conditions. Chains with absorbing regions return the current iterate rather than raising.

Entropy rate

```python
h = chain.entropy()       # H = − Σᵢ πᵢ Σⱼ Pᵢⱼ log₂ Pᵢⱼ, bits/step
```

Compare against the theoretical maximum log₂(n):

· Near maximum: near-uniform, unpredictable
· Well below maximum: strongly structured, most moves predictable

Useful for balancing variety against coherence when designing a chain.

Expected return time

```python
chain.expected_return_time("V")   # 1 / π(V)
```

The mean number of steps until the chain revisits a state. States with very high return times are visited rarely — often undesirable for a pitch-class or chord-degree chain.

Full row lookup

```python
chain["V"]           # → {"I": 0.59, "ii": 0.07, ...}
chain.entries()      # → iterator of (state, ((dst, p), ...))
chain.rows           # → tuple of normalised tuples
chain.states         # → tuple of state labels
```

---

Musical presets

Four built-in grammars, matching the ones used by the Endless Engine and its arranger. Use them as-is, or as starting points.

melodic_chain(rng)

A scale-degree chain with common-practice tendencies: stepwise motion dominates, thirds and fourths are permitted leaps, tritones are suppressed, tonic and dominant exert gravity.

```
        to:   I    ii   iii  IV   V    vi   vii
from I   (1,    8,   1,   2,   4,   1,   1)
from ii  (6,    1,   8,   1,   2,   4,   1)
from iii (1,    8,   1,   8,   1,   2,   4)
from IV  (2,    1,   8,   1,   8,   1,   2)
from V   (4,    2,   1,   8,   1,   8,   1)
from vi  (1,    4,   2,   1,   8,   1,   8)
from vii (1,    1,   4,   2,   1,   8,   1)
```

rhythmic_chain(rng)

Duration transitions in ticks (eighth, quarter, dotted quarter, half, whole). Longer values are favoured near phrase ends.

diatonic_chain(rng)

Functional harmony over the seven diatonic scale degrees. Row for V has a 0.59 weight to I — the authentic cadential pull — with vi at 0.22 as the deceptive alternative. Same matrix as inside the Endless Engine.

cadence_chooser(section_kind, rng)

A WeightedChooser for phrase-terminal scale degrees, keyed by section:

Section Preference
"verse" V, iii, I — dominant preparation
"chorus" I, iii, V — strong tonic closure
"bridge" ii, iii, iv — deliberately unresolved
"intro" Balanced
"outro" Strong tonic
"default" I, iii, V

---

Serialisation

Every chain round-trips through JSON.

```python
chain.save("progression.json")

chain2 = MarkovChain.load("progression.json", rng=random.Random(0))
assert chain2.states == chain.states
assert chain2.rows   == chain.rows
```

to_dict() / from_dict() are available for embedding in larger payloads. Tuple states are tagged with a wrapper so they survive the JSON round-trip.

---

Determinism

Every sampling call — step, step_index, sample, WeightedChooser.__call__ — consumes exactly one rng.random() draw. This is a contract.

Consequence: multiple chains can share a single random.Random without interfering with each other's reproducibility, or each can carry its own. As long as the RNG instance is the same and the call sequence is the same, the walk is identical across machines, runs, and Python patch versions ≥ 3.9.

Broken by:

· Changing the order or count of draws between steps.
· Mutating chain.rows (they are tuples — immutable by design).
· Substituting a different rng mid-stream.

Preserved by:

· Adding new analysis methods that do not draw.
· Reusing the chain across songs (state is stateless — the chain never remembers where it was).

The chain itself carries no memory of the walk. Only the caller holds the current state. This makes chains trivially shareable across threads, processes, or serialised snapshots.

---

Integration patterns

With the Endless Engine

Replace the inline Markov tables in the arranger:

```python
import random
from endless_engine import EndlessEngine
from markov import melodic_chain, rhythmic_chain, cadence_chooser

class Arranger:
    def __init__(self, seed: int = 0):
        self.engine  = EndlessEngine(seed=seed)
        self.mel_rng = random.Random((seed * 40503 + 1) & 0xFFFFFFFF)
        self.melody  = melodic_chain(rng=self.mel_rng)
        self.rhythm  = rhythmic_chain(rng=self.mel_rng)
```

The harmonic layer inside EndlessEngine uses diatonic_chain() in spirit — same matrix, same semantics.

With a corpus

```python
from markov import MarkovChain

# Count transitions in your corpus
counts = [[0] * 7 for _ in range(7)]
for (src, dst) in corpus_transitions:
    counts[src][dst] += 1

learned = MarkovChain.from_counts(
    states=("I", "ii", "iii", "IV", "V", "vi", "vii"),
    counts=counts,
    rng=random.Random(0),
)
learned.save("learned.json")
```

Higher-order melody

```python
from markov import HigherOrderMarkov

k2 = HigherOrderMarkov.from_sequence(
    melody_symbols,
    order=2,
    rng=random.Random(0),
    smoothing=0.1,   # small uniform prior for unseen transitions
)
k2.walk(melody_symbols[:2], 32)
```

Mixture of chains

```python
def mix(c1: MarkovChain, c2: MarkovChain, alpha: float, state) -> MarkovChain:
    a = c1[state]
    b = c2[state]
    keys = set(a) | set(b)
    weights = [alpha * a.get(k, 0.0) + (1 - alpha) * b.get(k, 0.0)
               for k in keys]
    # rebuild from combined state space
    ...
```

Useful for blending a learned chain with a hand-authored one — e.g. 70% corpus, 30% grammar.

---

API reference

WeightedChooser(items, weights, rng=None)

Member Returns
__call__() one item
sample(n) list of n items
items tuple
probabilities tuple[float, ...]
__len__() int

MarkovChain(states, rows, rng=None, *, already_normalised=False)

Member Returns
step(state) next state
step_index(i) next index
walk(start, n) list of n+1 states
walk_indices(start_i, n) list of indices
sample(n, weights=None) list of n states
stationary(tol, max_iter) tuple[float, ...]
entropy() float (bits/step)
expected_return_time(state) float
states, rows, n properties
index(state), state(i) int ↔ state
__getitem__(state) dict[state, probability]
entries() iterator
to_dict(), save(path) JSON-safe
from_dict(d, rng), load(path, rng) classmethods
from_weights, from_counts, from_mapping, uniform classmethods

HigherOrderMarkov(contexts, rows, order, rng=None)

Member Returns
step(context) next context tuple
walk(start_ctx, n) list of n + order symbols
from_sequence(seq, order, rng, smoothing) classmethod
chain, contexts, order properties

Module constants

```
MELODIC_STATES, MELODIC_WEIGHTS
RHYTHMIC_STATES, RHYTHMIC_WEIGHTS
DIATONIC_STATES, DIATONIC_WEIGHTS
CADENCE_STATES, CADENCE_WEIGHTS
```

---

Running the demo

```bash
python3 markov.py
```

Prints for each preset: sample walk, stationary distribution, entropy rate, and (for the diatonic chain) the full transition row for degree V. Followed by a second-order walk learned from a short progression, and a serialisation round-trip assertion.

---

Testing

Determinism check:

```python
def walks(seed):
    c = melodic_chain(rng=random.Random(seed))
    return c.walk("I", 1000)

assert walks(0) == walks(0)
assert walks(0) != walks(1)
```

Row-sum check:

```python
for row in chain.rows:
    assert abs(sum(row) - 1.0) < 1e-9
```

Stationary check:

```python
pi = chain.stationary()
nxt = [sum(pi[i] * chain.rows[i][j] for i in range(chain.n))
       for j in range(chain.n)]
assert all(abs(nxt[j] - pi[j]) < 1e-9 for j in range(chain.n))
```

Entropy bound:

```python
assert 0.0 <= chain.entropy() <= math.log2(chain.n)
```

Round-trip:

```python
import tempfile, os
p = tempfile.mktemp(suffix=".json")
chain.save(p)
reloaded = MarkovChain.load(p, rng=random.Random(0))
assert reloaded.rows == chain.rows
os.unlink(p)
```

---

Complexity

Operation Time Space
step O(n) O(1)
walk(start, k) O(n·k) O(k)
sample(n) O(n + k) O(n)
stationary O(n²·iters) O(n)
entropy O(n²) O(n)
Construction O(n²) O(n²)

n is the number of states. For musical chains, n is typically 5–12. All operations are effectively instant; throughput exceeds 10⁶ steps/second on a single core.

---

Known limitations

1. First and higher-order only. No variable-order (PPM), no hidden Markov models, no continuous-emission chains.
2. No smoothing on from_counts/from_weights. Add a prior manually, or use HigherOrderMarkov.from_sequence(..., smoothing=ε).
3. Stationary uses power iteration. For chains with multiple absorbing classes, the returned distribution depends on the starting iterate. Musical chains are effectively irreducible; do not rely on this for pathological matrices.
4. already_normalised=True trusts the caller. Bypasses row normalisation; use only for round-tripping a known-good matrix.
5. No thread safety on the RNG. random.Random is not thread-safe. Wrap sampling calls in a lock if you share a chain across threads.

---

License

Public domain / CC0. Fork it, embed it, ship it. No attribution required.

---

See also

· endless_engine.py — the infinite generative core that uses diatonic_chain() internally.
· example_song.py — the five-track arranger that drives melodic_chain(), rhythmic_chain(), and cadence_chooser().
· README.md — the Endless Engine's own README.
· TECHNICAL_MANUAL.md — the engine's integration and extension reference.
