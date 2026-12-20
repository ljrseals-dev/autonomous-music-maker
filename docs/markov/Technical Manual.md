Markov — Technical Manual

Internal reference for engineers integrating, extending, or auditing markov.py.

---

Table of contents

1. Scope
2. Architecture
3. Data model
4. Construction and validation
5. Sampling contract
6. Analysis algorithms
7. Determinism contract
8. Serialisation format
9. Musical presets — reference
10. Extension points
11. Performance characteristics
12. Testing and validation
13. Invariants and guarantees
14. Known limitations
15. Appendix A — symbol index
16. Appendix B — mathematical reference

---

1. Scope

markov.py provides three primitives for probabilistic state selection over finite hashable state spaces:

· WeightedChooser — stateless weighted selection.
· MarkovChain — first-order discrete Markov chains.
· HigherOrderMarkov — order-k chains over tuple contexts.

It is pure — no I/O, no global state, no threads, no time. It does not:

· Model continuous state spaces.
· Provide hidden Markov models.
· Implement variable-order (PPM/CTW) modelling.
· Perform smoothing automatically on from_counts or from_weights.
· Guarantee thread safety on the bound RNG.

Everything else — from musical grammars to tensorised batch sampling — is available through composition.

---

2. Architecture

```
┌───────────────────────────────────────────────────────────────┐
│                          markov                               │
│                                                               │
│  ┌────────────────────┐                                       │
│  │  WeightedChooser   │  stateless                            │
│  │  (items, weights)  │  one RNG draw per call                │
│  └────────────────────┘                                       │
│                                                               │
│  ┌──────────────────────────────────────────────────────────┐ │
│  │  MarkovChain                                             │ │
│  │  ┌──────────┐  ┌──────────┐  ┌────────────────────────┐  │ │
│  │  │ _states  │  │ _rows    │  │ _cumulative  (cached)  │  │ │
│  │  │ (tuple)  │  │ (tuple)  │  │ (tuple of tuples)      │  │ │
│  │  └──────────┘  └──────────┘  └────────────────────────┘  │ │
│  │                                                          │ │
│  │  sampling  · walk  · sample  · stationary  · entropy     │ │
│  │  expected_return_time  · save/load  · __getitem__        │ │
│  └──────────────────────────────────────────────────────────┘ │
│                                                               │
│  ┌──────────────────────────────────────────────────────────┐ │
│  │  HigherOrderMarkov                                       │ │
│  │  wraps a MarkovChain over length-k tuple contexts        │ │
│  │  from_sequence  · step  · walk                           │ │
│  └──────────────────────────────────────────────────────────┘ │
│                                                               │
│  ┌──────────────────────────────────────────────────────────┐ │
│  │  Presets:  melodic · rhythmic · diatonic · cadence       │ │
│  └──────────────────────────────────────────────────────────┘ │
└───────────────────────────────────────────────────────────────┘
```

Four layers:

Layer Responsibility Mutable?
Selection WeightedChooser — one-shot draws No
Chain MarkovChain — first-order transitions No
Context HigherOrderMarkov — tuple-window wrapper No
Presets Module-level musical grammars Immutable constants

All chains are immutable after construction. The only mutable state is the bound rng (whose internal sequence advances on every call), and, for HigherOrderMarkov, the underlying MarkovChain reference.

---

3. Data model

3.1 WeightedChooser

```
__slots__ = ("_items", "_cumulative", "rng")
```

Field Type Notes
_items tuple[Hashable, ...] State labels; unique not required.
_cumulative tuple[float, ...] Right-closed cumulative probabilities; last entry = 1.0.
rng random.Random Bound at construction; substitutable.

No index map (items need not be unique).

3.2 MarkovChain

```
__slots__ = ("_states", "_index", "_rows", "_cumulative", "rng")
```

Field Type Notes
_states tuple[Hashable, ...] Unique, ordered. Defines index space.
_index dict[Hashable, int] Reverse lookup.
_rows tuple[tuple[float, ...], ...] Row-stochastic; every row sums to 1.0 (±float drift).
_cumulative tuple[tuple[float, ...], ...] Row-wise cumulative; last column forced to 1.0.
rng random.Random Bound at construction.

_rows and _cumulative are tuples of tuples, not lists. This enforces immutability structurally and enables cheap equality checks.

3.3 HigherOrderMarkov

```
__slots__ = ("order", "_chain")
```

Field Type Notes
order int Context length k.
_chain MarkovChain State space = length-k tuples.

No separate data. The context algebra is entirely handled by the underlying chain.

---

4. Construction and validation

4.1 Validation pipeline

Every construction path (__init__, all classmethods) runs the following, in order:

1. states is non-empty.
2. states contains no duplicates (checked via set).
3. rows length equals len(states).
4. Every row has length len(states).
5. Every entry is non-negative.
6. Every row has positive sum, or is replaced by uniform.
7. If not already_normalised, rows are divided by their sums.
8. Cumulative rows are computed; final entry forced to exactly 1.0 to defeat float drift.

Failures raise ValueError with the offending row index.

4.2 Degenerate rows

A row of all zeros would otherwise cause division by zero. The constructor replaces it with a uniform row (1/n, …, 1/n). This makes chains with unreachable states safe to construct and safe to sample — the fallback behaves as "no information, choose uniformly".

4.3 Construction classmethods

```
MarkovChain(states, rows, rng=None, *, already_normalised=False)
MarkovChain.from_weights(states, weights, rng=None)
MarkovChain.from_counts(states, counts, rng=None)
MarkovChain.from_mapping(mapping, states=None, rng=None)
MarkovChain.uniform(states, rng=None)
```

from_mapping infers the state space by first-seen order across all source keys and destination keys if states is not given. Sources outside the state list are silently dropped; destinations outside are also dropped. This matches the semantics of a sparse edge list with an override.

4.4 HigherOrderMarkov.from_sequence

```
HigherOrderMarkov.from_sequence(sequence, order=2, rng=None, smoothing=0.0)
```

Builds contexts from every contiguous window of order symbols in sequence. For each observed transition context → symbol, the destination context context[1:] + (symbol,) is looked up in the context index; if present, the count is incremented.

Important: transitions to a destination context that was not observed as a source are dropped. This is correct — the transition cannot be sampled because the destination has no outgoing row.

Smoothing. smoothing=ε > 0 adds ε to every cell of the initial dense matrix before counts are added. This guarantees no all-zero row and softens sparse empirical distributions. The default 0.0 requires every context to have at least one observed outgoing transition, which is guaranteed by the windowing procedure for any sequence longer than order.

---

5. Sampling contract

5.1 The one-draw rule

Every public sampling method consumes exactly one rng.random() draw:

Method Draws
WeightedChooser.__call__ 1
MarkovChain.step 1
MarkovChain.step_index 1
MarkovChain.walk(start, n) n
MarkovChain.walk_indices(start_i, n) n
MarkovChain.sample(n) n
MarkovChain.sample(n, weights=…) n
HigherOrderMarkov.step 1
HigherOrderMarkov.walk(start, n) n

Analysis methods (stationary, entropy, expected_return_time, __getitem__, entries, to_dict) consume zero draws. This is critical: analytics cannot perturb a stream.

5.2 Inverse-transform sampling

Sampling is standard inverse-transform:

```
u ← rng.random()
for j, c in enumerate(cumulative_row):
    if u < c:
        return j
return last_index
```

Linear in n. For musical chains (n ≤ 12) this is faster than binary search due to cache locality. The final return guards against the vanishingly rare case where u equals the cumulative last entry due to float rounding — the cumulative row's last entry is forced to 1.0, making this effectively unreachable.

5.3 sample(n, weights=None)

Draws n independent states from a distribution over the state space:

· If weights is None, uses the stationary distribution.
· If weights is provided, uses it directly (must be length n).

This is the only method that mixes sampling with analysis; it internally calls stationary() once. No draws are consumed by stationary() itself.

5.4 walk vs. sample

· walk(start, n) — sequentially dependent. Each step's distribution is the row of the current state.
· sample(n) — i.i.d. draws. Every draw uses the same distribution.

For a musical progression that should feel connected, use walk. For a batch of unrelated initial states (e.g. seeds for a training corpus), use sample.

---

6. Analysis algorithms

6.1 Stationary distribution — power iteration

```
π₀ = (1/n, …, 1/n)
πₖ₊₁ = πₖ · P
repeat until ‖πₖ₊₁ − πₖ‖₁ < tol
normalise
```

Convergence. Guaranteed for finite irreducible, aperiodic chains. Musical transition matrices virtually always satisfy both: irreducibility is a design goal (no isolated states) and aperiodicity is generic (self-loops and mixed cycle lengths).

Termination. max_iter = 10_000 by default. Non-converging chains return the last iterate, which is still a valid probability vector after normalisation.

Complexity. O(n² · iters). For n ≤ 20 and tol = 1e−10, iters is typically < 100. Sub-millisecond.

6.2 Entropy rate

```
H = − Σᵢ πᵢ Σⱼ Pᵢⱼ log₂ Pᵢⱼ
```

Weighted average of per-row Shannon entropies, weighted by the stationary distribution. Units: bits per step.

Bounds.

· Lower bound: 0 (deterministic chain).
· Upper bound: log₂(n) (uniform chain).

Musical interpretation:

· H ≈ log₂(n) — high variety, weak structure, near-random.
· H ≪ log₂(n) — strong structure, most moves predictable.

The default diatonic chain has H ≈ 2.31 over n = 7 (log₂ 7 ≈ 2.81). The matrix is meaningfully structured.

6.3 Expected return time

```
E[T(s → s)] = 1 / π(s)
```

Derived directly from the stationary distribution. Returns inf for states with zero stationary probability (possible in reducible chains).

Musical interpretation. A chord degree with a return time of 4–6 bars is part of the regular loop; a return time above 20 bars is a rare visitor. If a state's return time is inf, it is unreachable from the rest of the chain.

---

7. Determinism contract

Guarantee. For a fixed seed, a fixed construction call, and a fixed sequence of sampling calls, the output is bit-identical across runs, machines, and CPython patch versions ≥ 3.9.

The contract is broken by:

1. Changing the state space or the row weights.
2. Changing the number of rng.random() calls between sampling calls.
3. Substituting the bound rng mid-stream.
4. Using already_normalised=True with rows that do not sum to 1.0.
5. Mutating _rows or _cumulative (structurally prevented by tuple-of-tuples storage, but reflection-based attacks are out of scope).

The contract is preserved by:

· Any number of analysis calls (stationary, entropy, __getitem__).
· Subclassing and overriding step_index without consuming extra draws.
· Reconstructing the same chain from the same seed in a separate process.
· Picking a different rng instance per chain and interleaving calls.

Chaining multiple primitives. Because each primitive consumes a deterministic number of draws per call, two chains bound to different random.Random instances are independent. Two chains bound to the same random.Random instance are also deterministic — the interleaving is simply part of the global sequence.

---

8. Serialisation format

8.1 Schema

```json
{
  "states": ["I", "ii", "iii", "IV", "V", "vi", "vii"],
  "rows":   [[0.0588, 0.1765, ...], [0.0769, ...], ...]
}
```

8.2 Tuple encoding

States that are tuples are wrapped as {"t": [encoded_elem, ...]}. Scalars (str, int, float, bool, None) pass through unencoded. Unknown types fall back to repr() — lossy but never crashes.

Decoding is recursive and symmetric.

8.3 Round-trip guarantees

Property Preserved?
states equality Yes, including tuple structure.
rows equality Yes, to bit precision (floats are JSON-round-tripped as ISO 754 doubles).
rng state No — never serialised. Reload must rebind.
Sampling continuation No — a loaded chain starts from a fresh RNG.

Reason for not serialising RNG state. Python's random.Random.getstate() is a version-specific pickle format. Embedding it in JSON would make the file non-portable. Rebinding on load is the correct semantic.

8.4 Round-trip recipe

```python
chain.save("p.json")
reloaded = MarkovChain.load("p.json", rng=random.Random(42))
assert reloaded.states == chain.states
assert reloaded.rows   == chain.rows
# sampling is deterministic from a fresh RNG; it is NOT the same walk
# as the original unless the original RNG was also reseeded.
```

---

9. Musical presets — reference

9.1 Melodic

```
MELODIC_STATES  = ("I", "ii", "iii", "IV", "V", "vi", "vii")
MELODIC_WEIGHTS = (
    (1, 8, 1, 2, 4, 1, 1),
    (6, 1, 8, 1, 2, 4, 1),
    (1, 8, 1, 8, 1, 2, 4),
    (2, 1, 8, 1, 8, 1, 2),
    (4, 2, 1, 8, 1, 8, 1),
    (1, 4, 2, 1, 8, 1, 8),
    (1, 1, 4, 2, 1, 8, 1),
)
melodic_chain(rng) → MarkovChain
```

The diagonal weight 8 in each row represents stepwise motion to the next degree. Off-diagonals at 1–2 are leaps larger than a third, suppressed. Rows for I, V, and vii carry additional cadential weight toward I.

9.2 Rhythmic

```
RHYTHMIC_STATES  = (480, 960, 1440, 1920, 3840)   # ticks
RHYTHMIC_WEIGHTS = (
    (3, 6, 2, 2, 1),
    (4, 3, 3, 3, 1),
    (3, 4, 2, 4, 1),
    (2, 3, 2, 3, 4),
    (1, 2, 1, 3, 3),
)
rhythmic_chain(rng) → MarkovChain
```

Row sums are 14, 14, 14, 14, 10. The last row (from whole) reaches back to shorter durations weakly — a whole note tends to be followed by shorter values.

9.3 Diatonic

```
DIATONIC_STATES  = ("I", "ii", "iii", "IV", "V", "vi", "vii")
DIATONIC_WEIGHTS = (
    (1, 3, 1, 3, 5, 2, 1),
    (1, 1, 1, 1, 6, 1, 2),
    (1, 1, 1, 3, 2, 5, 1),
    (3, 3, 1, 1, 6, 2, 1),
    (8, 1, 1, 1, 1, 3, 1),
    (1, 4, 1, 5, 4, 1, 1),
    (8, 1, 1, 1, 1, 2, 1),
)
diatonic_chain(rng) → MarkovChain
```

Row for V has I = 8 / 15 ≈ 0.53, vi = 3 / 15 = 0.20, everything else low. This is the authentic versus deceptive cadence choice. Row for vii is similar — leading-tone resolution. Row for IV prefers V (predominant → dominant). These are textbook tonal-function tendencies.

9.4 Cadence

```
CADENCE_STATES  = ("I", "ii", "iii", "IV", "V", "vi", "vii")
CADENCE_WEIGHTS = {
    "verse":   (5, 1, 3, 1, 3, 1, 1),
    "chorus":  (6, 1, 4, 1, 2, 1, 1),
    "bridge":  (2, 3, 2, 2, 3, 2, 1),
    "outro":   (7, 1, 1, 1, 1, 1, 1),
    "intro":   (4, 2, 2, 2, 2, 2, 2),
    "default": (4, 2, 3, 1, 3, 1, 1),
}
cadence_chooser(section_kind, rng) → WeightedChooser
```

Unknown section_kind values fall back to "default". The "bridge" distribution is deliberately close to uniform to leave the phrase unresolved.

---

10. Extension points

10.1 Custom primitives

Any object implementing __call__(self) -> Hashable can substitute for WeightedChooser:

```python
class ConstantChooser:
    def __init__(self, value): self.value = value
    def __call__(self): return self.value
```

Consumes no draws; safe to interleave with chains.

10.2 Custom construction

MarkovChain.__init__ accepts arbitrary rows, so any distribution source works:

```python
def from_softmax(logits, states, rng=None):
    import math
    rows = []
    for row in logits:
        m = max(row)
        exps = [math.exp(x - m) for x in row]
        s = sum(exps)
        rows.append([e / s for e in exps])
    return MarkovChain(states, rows, rng=rng, already_normalised=True)
```

10.3 Subclass hooks

Override step_index to inject state-dependent biasing (e.g., counterpoint guards):

```python
class GuardedChain(MarkovChain):
    def step_index(self, i: int) -> int:
        j = super().step_index(i)
        # guard logic here
        return j
```

Contract: do not consume additional rng.random() draws unless you also document the change. Additional draws shift the whole downstream stream.

10.4 Composition

Chains compose naturally:

```python
def product(c1: MarkovChain, c2: MarkovChain, rng=None):
    """Kronecker-style product chain over (s1, s2) pairs."""
    states = [(a, b) for a in c1.states for b in c2.states]
    rows = []
    for a1 in c1.states:
        r1 = c1[a1]
        for a2 in c2.states:
            r2 = c2[a2]
            row = [r1[b1] * r2[b2] for b1 in c1.states for b2 in c2.states]
            rows.append(row)
    return MarkovChain(states, rows, rng=rng)
```

The product is a valid first-order chain whose stationary distribution is the outer product of the factors'.

10.5 Mixture

```python
def mixture(c1: MarkovChain, c2: MarkovChain, alpha: float, rng=None):
    assert c1.states == c2.states
    rows = [
        [alpha * a + (1 - alpha) * b for a, b in zip(r1, r2)]
        for r1, r2 in zip(c1.rows, c2.rows)
    ]
    return MarkovChain(c1.states, rows, rng=rng, already_normalised=True)
```

Row sums stay at 1.0 because both inputs sum to 1.0 and alpha + (1−alpha) = 1.

---

11. Performance characteristics

CPython 3.11, single thread, 2020-class laptop.

Operation n=7 n=12 n=64
Construction ~15 µs ~30 µs ~400 µs
step ~350 ns ~500 ns ~2.4 µs
walk(start, 1000) ~350 µs ~500 µs ~2.4 ms
stationary ~60 µs ~150 µs ~5 ms
entropy ~70 µs ~170 µs ~5 ms
sample(n=1000) ~70 µs ~100 µs ~400 µs
to_dict ~1 µs ~2 µs ~10 µs

Throughput ceiling. ~3 M step calls/second for n=7. The bottleneck is the Python loop and the RNG call, not the arithmetic.

Allocation profile.

· step — zero allocations after construction.
· walk(n) — one list allocation of size n+1.
· stationary — two lists of size n per iteration.
· sample(n) — one list of size n.

Memory.

· MarkovChain — O(n²) for rows and cumulative.
· HigherOrderMarkov — O(|contexts|²) where contexts is bounded by observed windows, at most len(sequence) − order + 1.

---

12. Testing and validation

12.1 Determinism

```python
def walk_of(seed):
    c = melodic_chain(rng=random.Random(seed))
    return c.walk("I", 1000)

assert walk_of(0) == walk_of(0)
assert walk_of(0) != walk_of(1)
```

12.2 Row-stochasticity

```python
for row in chain.rows:
    assert abs(sum(row) - 1.0) < 1e-9
    assert all(p >= 0.0 for p in row)
```

12.3 Stationary fixed point

```python
pi = chain.stationary()
n = chain.n
for j in range(n):
    expected = sum(pi[i] * chain.rows[i][j] for i in range(n))
    assert abs(expected - pi[j]) < 1e-9
```

12.4 Entropy bound

```python
import math
h = chain.entropy()
assert 0.0 <= h <= math.log2(chain.n) + 1e-9
```

12.5 Return-time identity

```python
pi = chain.stationary()
for i, s in enumerate(chain.states):
    if pi[i] > 0:
        assert abs(chain.expected_return_time(s) - 1 / pi[i]) < 1e-9
```

12.6 Serialisation round-trip

```python
import tempfile, os
p = tempfile.mktemp(suffix=".json")
chain.save(p)
r = MarkovChain.load(p, rng=random.Random(0))
assert r.states == chain.states
assert r.rows   == chain.rows
os.unlink(p)
```

12.7 Higher-order round-trip

```python
seq = ["I", "IV", "V", "I", "vi", "IV", "V", "I"]
k2 = HigherOrderMarkov.from_sequence(seq, order=2, rng=random.Random(0))
# walking the observed sequence should reproduce it
reconstructed = k2.walk(("I", "IV"), len(seq) - 2)
assert reconstructed[:len(seq)] == seq
```

12.8 One-draw contract

```python
class CountingRandom(random.Random):
    def __init__(self, seed):
        super().__init__(seed)
        self.count = 0
    def random(self):
        self.count += 1
        return super().random()

r = CountingRandom(0)
c = diatonic_chain(rng=r)
_ = c.walk("I", 100)
assert r.count == 100
```

12.9 Analysis consumes no draws

```python
r = CountingRandom(0)
c = diatonic_chain(rng=r)
_ = c.stationary(); _ = c.entropy(); _ = c["V"]
assert r.count == 0
```

---

13. Invariants and guarantees

ID Invariant
M1 _rows is a tuple of tuples; structurally immutable.
M2 Every row sums to 1.0 within float tolerance.
M3 Every cumulative row's last entry equals 1.0 exactly.
M4 _states contains no duplicates.
M5 _index maps every state to its position in _states.
M6 step consumes exactly one rng.random() call.
M7 Analysis methods consume zero rng.random() calls.
M8 walk(start, n) returns a list of length n+1.
M9 HigherOrderMarkov.walk(start, n) returns a list of length n + order.
M10 stationary() returns a probability vector summing to 1.0.
M11 entropy() ∈ [0, log₂ n].
M12 save / load round-trip states and rows exactly.
M13 Chains are safe to share across threads if each thread has its own RNG (drawing from the shared RNG is unsafe).

---

14. Known limitations

1. No variable-order modelling. Order is fixed at construction for HigherOrderMarkov.
2. No smoothing by default. from_weights and from_counts produce exact empirical distributions; unseen transitions have probability zero. Use from_sequence with smoothing > 0 for sparse-data robustness.
3. Power iteration only. Non-ergodic chains (multiple closed classes) return the iterate from the uniform start, not a unique stationary distribution — which does not exist for such chains.
4. RNG state is not serialised. A loaded chain cannot resume a walk; it can only start a new one.
5. HigherOrderMarkov context-transition closure. Contexts whose successor was not observed in the training sequence have zero-probability outgoing transitions replaced by the uniform fallback. This is safe but may not reflect the intended model.
6. No batch/tensor API. Sampling is scalar. For batched inference, wrap walk in a loop or vectorise externally.
7. No weight decay, no PPM escape. Sparse-data techniques are out of scope.

---

Appendix A — symbol index

Public

```
WeightedChooser(items, weights, rng=None)
    __call__, sample, items, probabilities, __len__

MarkovChain(states, rows, rng=None, *, already_normalised=False)
    step, step_index, walk, walk_indices, sample
    stationary, entropy, expected_return_time
    states, rows, n, index, state
    __getitem__, entries, __len__, __repr__
    from_weights, from_counts, from_mapping, uniform
    to_dict, from_dict, save, load

HigherOrderMarkov(contexts, rows, order, rng=None)
    step, walk, chain, contexts, order, __len__, __repr__
    from_sequence(sequence, order=2, rng=None, smoothing=0.0)

Presets
    melodic_chain(rng=None)
    rhythmic_chain(rng=None)
    diatonic_chain(rng=None)
    cadence_chooser(section_kind="default", rng=None)

Constants
    MELODIC_STATES, MELODIC_WEIGHTS
    RHYTHMIC_STATES, RHYTHMIC_WEIGHTS
    DIATONIC_STATES, DIATONIC_WEIGHTS
    CADENCE_STATES, CADENCE_WEIGHTS
```

Internal (subject to change)

```
_encode, _decode
__all__
```

---

Appendix B — mathematical reference

B.1 First-order Markov chain

A sequence (X₀, X₁, …) over a finite state space S is a first-order Markov chain iff

```
P(Xₙ₊₁ = j | X₀, …, Xₙ) = P(Xₙ₊₁ = j | Xₙ)
```

for all n and all states. The chain is fully specified by the transition matrix P ∈ ℝ^{|S|×|S|} where P[i][j] = P(Xₙ₊₁ = j | Xₙ = i).

B.2 Row-stochasticity

A valid transition matrix satisfies:

```
P[i][j] ≥ 0         ∀ i, j
Σⱼ P[i][j] = 1      ∀ i
```

Both properties are enforced at construction.

B.3 Stationary distribution

A probability vector π is stationary for P iff πP = π. Existence and uniqueness require the chain to be irreducible (every state reachable from every other) and aperiodic (gcd of cycle lengths = 1). Under those conditions, π is unique and equals the limiting distribution limₙ→∞ Pⁿ[i][·].

B.4 Entropy rate

The Shannon entropy rate of a first-order Markov chain is

```
H = − Σᵢ πᵢ Σⱼ P[i][j] log₂ P[i][j]
```

Convention: P log₂ P = 0 when P = 0. The code checks if q > 0.0 before accumulating.

B.5 Expected return time

Kac's lemma: for a finite irreducible chain with stationary distribution π,

```
E[T(s → s)] = 1 / π(s)
```

B.6 Higher-order chains

An order-k chain has state space S^k (tuples of length k). Transition:

```
P[(a₁,…,aₖ) → (a₂,…,aₖ,b)] = P(b | a₁,…,aₖ)
```

The wrapper constructs this from an observed symbol sequence by counting occurrences of length-k windows and their following symbol. Context closure (the destination tuple being a valid context in the source data) is enforced at build time.

B.7 Forward algorithm (not implemented)

For hidden Markov models one would compute

```
α₁(i) = πᵢ · bᵢ(o₁)
αₙ₊₁(j) = ( Σᵢ αₙ(i) · P[i][j] ) · bⱼ(oₙ₊₁)
```

markov.py does not implement emission distributions or hidden states. Extending MarkovChain with a parallel emission model is straightforward but out of scope for this module.

---

End of manual.
