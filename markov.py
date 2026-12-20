"""markov.py - dependency-free Markov-chain toolkit for generative music.

API follows the one documented in ljrseals-dev/markov-music (WeightedChooser,
MarkovChain, HigherOrderMarkov, musical presets). This is an independent
implementation written from that README, not a copy of its source.

Contract: every sampling call consumes exactly one rng.random() draw.
"""
import bisect
import json
import math
import random

__all__ = [
    "WeightedChooser", "MarkovChain", "HigherOrderMarkov",
    "melodic_chain", "rhythmic_chain", "diatonic_chain", "cadence_chooser",
    "MELODIC_STATES", "MELODIC_WEIGHTS", "RHYTHMIC_STATES", "RHYTHMIC_WEIGHTS",
    "DIATONIC_STATES", "DIATONIC_WEIGHTS", "CADENCE_STATES", "CADENCE_WEIGHTS",
]


def _normalise(weights):
    w = [float(x) for x in weights]
    if any(x < 0 for x in w):
        raise ValueError("weights must be non-negative")
    total = sum(w)
    if total <= 0:  # degenerate row -> uniform
        return tuple(1.0 / len(w) for _ in w)
    return tuple(x / total for x in w)


def _cumulative(probs):
    out, acc = [], 0.0
    for p in probs:
        acc += p
        out.append(acc)
    out[-1] = 1.0  # kill float drift
    return tuple(out)


def _pick(cum, u):
    return min(bisect.bisect_right(cum, u), len(cum) - 1)


# ---------------------------------------------------------------- chooser
class WeightedChooser:
    def __init__(self, items, weights, rng=None):
        items = tuple(items)
        if not items or len(items) != len(weights):
            raise ValueError("items and weights must be equal-length and non-empty")
        self.items = items
        self.probabilities = _normalise(weights)
        self._cum = _cumulative(self.probabilities)
        self._rng = rng if rng is not None else random.Random()

    def __call__(self):
        return self.items[_pick(self._cum, self._rng.random())]

    def sample(self, n):
        return [self() for _ in range(n)]

    def __len__(self):
        return len(self.items)


# ------------------------------------------------------------------ chain
def _enc(s):
    if isinstance(s, tuple):
        return {"__tuple__": [_enc(x) for x in s]}
    return s


def _dec(s):
    if isinstance(s, dict) and "__tuple__" in s:
        return tuple(_dec(x) for x in s["__tuple__"])
    return s


class MarkovChain:
    def __init__(self, states, rows, rng=None, *, already_normalised=False):
        self._states = tuple(states)
        n = len(self._states)
        self._index = {s: i for i, s in enumerate(self._states)}
        if n == 0 or len(self._index) != n:
            raise ValueError("states must be non-empty and unique")
        rows = tuple(tuple(r) for r in rows)
        if len(rows) != n or any(len(r) != n for r in rows):
            raise ValueError("rows must form an n x n matrix")
        if already_normalised:
            self._rows = tuple(tuple(float(x) for x in r) for r in rows)
        else:
            self._rows = tuple(_normalise(r) for r in rows)
        self._cum = tuple(_cumulative(r) for r in self._rows)
        self._rng = rng if rng is not None else random.Random()

    # builders
    @classmethod
    def from_weights(cls, states, weights, rng=None):
        return cls(states, weights, rng)

    @classmethod
    def from_counts(cls, states, counts, rng=None):
        return cls(states, counts, rng)

    @classmethod
    def from_mapping(cls, mapping, rng=None):
        states = []
        for src, dsts in mapping.items():
            for s in (src, *dsts):
                if s not in states:
                    states.append(s)
        rows = [[mapping.get(a, {}).get(b, 0.0) for b in states] for a in states]
        return cls(states, rows, rng)

    @classmethod
    def uniform(cls, states, rng=None):
        n = len(tuple(states))
        return cls(states, [[1.0] * n for _ in range(n)], rng)

    # properties
    @property
    def states(self):
        return self._states

    @property
    def rows(self):
        return self._rows

    @property
    def n(self):
        return len(self._states)

    def index(self, state):
        return self._index[state]

    def state(self, i):
        return self._states[i]

    def __getitem__(self, state):
        return dict(zip(self._states, self._rows[self._index[state]]))

    def entries(self):
        for s, r in zip(self._states, self._rows):
            yield s, tuple(zip(self._states, r))

    # sampling
    def step_index(self, i):
        return _pick(self._cum[i], self._rng.random())

    def step(self, state):
        return self._states[self.step_index(self._index[state])]

    def walk_indices(self, start_i, n):
        out = [start_i]
        for _ in range(n):
            out.append(self.step_index(out[-1]))
        return out

    def walk(self, start, n):
        return [self._states[i] for i in self.walk_indices(self._index[start], n)]

    def sample(self, n, weights=None):
        dist = _normalise(weights) if weights is not None else self.stationary()
        cum = _cumulative(dist)
        return [self._states[_pick(cum, self._rng.random())] for _ in range(n)]

    # analysis
    def stationary(self, tol=1e-12, max_iter=10000):
        n = self.n
        pi = [1.0 / n] * n
        for _ in range(max_iter):
            nxt = [sum(pi[i] * self._rows[i][j] for i in range(n)) for j in range(n)]
            delta = max(abs(a - b) for a, b in zip(nxt, pi))
            pi = nxt
            if delta < tol:
                break
        total = sum(pi)
        return tuple(p / total for p in pi)

    def entropy(self):
        pi = self.stationary()
        h = 0.0
        for i, row in enumerate(self._rows):
            for p in row:
                if p > 0:
                    h -= pi[i] * p * math.log2(p)
        return h

    def expected_return_time(self, state):
        p = self.stationary()[self._index[state]]
        return math.inf if p <= 0 else 1.0 / p

    # serialisation
    def to_dict(self):
        return {"states": [_enc(s) for s in self._states],
                "rows": [list(r) for r in self._rows]}

    @classmethod
    def from_dict(cls, d, rng=None):
        return cls([_dec(s) for s in d["states"]], d["rows"], rng,
                   already_normalised=True)

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f)

    @classmethod
    def load(cls, path, rng=None):
        with open(path) as f:
            return cls.from_dict(json.load(f), rng)


# ------------------------------------------------------------ higher order
class HigherOrderMarkov:
    """Order-k chain; context is a tuple of the last k symbols."""

    def __init__(self, contexts, rows, order, symbols, rng=None):
        self.contexts = tuple(contexts)
        self.symbols = tuple(symbols)
        self.order = order
        self._rows = {c: _normalise(r) for c, r in zip(self.contexts, rows)}
        self._cum = {c: _cumulative(r) for c, r in self._rows.items()}
        self._rng = rng if rng is not None else random.Random()

    @property
    def chain(self):
        return self._rows

    @classmethod
    def from_sequence(cls, seq, order, rng=None, smoothing=0.0):
        seq = list(seq)
        symbols = tuple(dict.fromkeys(seq))
        sidx = {s: i for i, s in enumerate(symbols)}
        counts = {}
        for i in range(len(seq) - order):
            ctx = tuple(seq[i:i + order])
            row = counts.setdefault(ctx, [0.0] * len(symbols))
            row[sidx[seq[i + order]]] += 1.0
        # contexts seen only at the end of the sequence still need a row
        for i in range(max(0, len(seq) - order), len(seq) - order + 1):
            counts.setdefault(tuple(seq[i:i + order]), [0.0] * len(symbols))
        contexts = tuple(counts)
        rows = [[c + smoothing for c in counts[ctx]] for ctx in contexts]
        return cls(contexts, rows, order, symbols, rng)

    def step(self, context):
        context = tuple(context)
        cum = self._cum.get(context)
        if cum is None:
            cum = _cumulative(_normalise([1.0] * len(self.symbols)))
        sym = self.symbols[_pick(cum, self._rng.random())]
        return context[1:] + (sym,)

    def walk(self, start_ctx, n):
        ctx = tuple(start_ctx)
        out = list(ctx)
        for _ in range(n):
            ctx = self.step(ctx)
            out.append(ctx[-1])
        return out


# ------------------------------------------------------------------ presets
MELODIC_STATES = ("I", "ii", "iii", "IV", "V", "vi", "vii")
MELODIC_WEIGHTS = (
    (1, 8, 1, 2, 4, 1, 1),
    (6, 1, 8, 1, 2, 4, 1),
    (1, 8, 1, 8, 1, 2, 4),
    (2, 1, 8, 1, 8, 1, 2),
    (4, 2, 1, 8, 1, 8, 1),
    (1, 4, 2, 1, 8, 1, 8),
    (1, 1, 4, 2, 1, 8, 1),
)

# durations in ticks at 960 PPQ: eighth, quarter, dotted quarter, half, whole
RHYTHMIC_STATES = (480, 960, 1440, 1920, 3840)
RHYTHMIC_WEIGHTS = (
    (3, 6, 2, 2, 1),
    (4, 3, 3, 3, 1),
    (3, 4, 2, 4, 1),
    (2, 3, 2, 3, 4),
    (1, 2, 1, 3, 3),
)

DIATONIC_STATES = MELODIC_STATES
# Row V is tuned to the documented cadential pull: V->I 0.59, V->vi 0.22.
DIATONIC_WEIGHTS = (
    (1, 3, 1, 3, 5, 2, 1),
    (1, 1, 1, 1, 6, 1, 2),
    (1, 1, 1, 3, 2, 5, 1),
    (3, 3, 1, 1, 6, 2, 1),
    (59, 4, 3, 6, 2, 22, 4),
    (1, 4, 1, 5, 4, 1, 1),
    (8, 1, 1, 1, 1, 2, 1),
)

CADENCE_STATES = MELODIC_STATES
CADENCE_WEIGHTS = {
    "verse":   (1, 0, 2, 0, 5, 0, 0),
    "chorus":  (5, 0, 2, 0, 1, 0, 0),
    "bridge":  (0, 3, 3, 3, 0, 0, 0),
    "intro":   (3, 1, 2, 1, 3, 1, 0),
    "outro":   (8, 0, 1, 0, 1, 0, 0),
    "default": (4, 0, 2, 0, 3, 0, 0),
}


def melodic_chain(rng=None):
    return MarkovChain.from_weights(MELODIC_STATES, MELODIC_WEIGHTS, rng)


def rhythmic_chain(rng=None):
    return MarkovChain.from_weights(RHYTHMIC_STATES, RHYTHMIC_WEIGHTS, rng)


def diatonic_chain(rng=None):
    return MarkovChain.from_weights(DIATONIC_STATES, DIATONIC_WEIGHTS, rng)


def cadence_chooser(section_kind="default", rng=None):
    w = CADENCE_WEIGHTS.get(section_kind, CADENCE_WEIGHTS["default"])
    return WeightedChooser(CADENCE_STATES, w, rng)
