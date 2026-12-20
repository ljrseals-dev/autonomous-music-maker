"""
invisible_power.py
--------------------
Invisible Power engine: a proper D12 (dihedral group of order 24) motif
orbit, plus a real golden-ratio contour generator. Both pieces are pure
functions/classes with no dependency on the arrangement or GUI machinery,
so they can be tested in isolation (critique item #5's request to
"separate the contour generator from the arrangement/state machinery").

--------------------------------------------------------------------------
Critique item #4 -- the D12 orbit
--------------------------------------------------------------------------
The original code:

    p = (a * p + b) % 12          # a=5, b=3

is a modular *affine* recurrence on Z12. It is not a representation of the
dihedral group D12, which has 24 elements: 12 rotations and 12 reflections,

    r_k(p) = (p + k) mod 12
    s_k(p) = (k - p) mod 12

with composition law r_j(r_k(p)) = r_{j+k}(p), s_j(s_k(p)) = r_{j-k}(p), etc.

`D12Orbit` below implements rotations and reflections explicitly as first
-class operations, composes them correctly, and can compute the *actual*
orbit of a pitch class under any subset of the 24 group elements. The
motif generator then walks an explicit, seed-derived sequence of rotations
and reflections (alternating types), rather than a bare affine recurrence,
so what comes out is a genuine D12 orbit walk.

--------------------------------------------------------------------------
Critique item #5 -- the golden contour
--------------------------------------------------------------------------
The original code:

    sin(2*pi*n / PHI)

uses phi only as an arbitrary frequency divisor. `GoldenContour` below
implements the two constructions the critique explicitly suggested:

  * a golden-angle phase progression:      theta_n = 2*pi*n / phi**2
  * a normalized golden-ratio interpolant: c_n = (1-e^(-n/(phi*tau))) /
                                                   (1-e^(-1/(phi*tau)))
"""
from __future__ import annotations
import math
from typing import Sequence, Tuple, List, Dict


# ===========================================================================
# D12 -- proper dihedral group of order 24 acting on pitch-class space Z12
# ===========================================================================

class D12Orbit:
    N = 12

    # ---- the two families of group elements -------------------------------

    @classmethod
    def rotation(cls, p: int, k: int) -> int:
        """r_k(p) = (p + k) mod 12"""
        return (p + k) % cls.N

    @classmethod
    def reflection(cls, p: int, k: int) -> int:
        """s_k(p) = (k - p) mod 12"""
        return (k - p) % cls.N

    @classmethod
    def apply(cls, p: int, k: int, reflect: bool = False) -> int:
        return cls.reflection(p, k) if reflect else cls.rotation(p, k)

    @classmethod
    def group_elements(cls) -> List[Tuple[int, bool]]:
        """All 24 elements of D12, each as a (k, is_reflection) pair."""
        return [(k, False) for k in range(cls.N)] + [(k, True) for k in range(cls.N)]

    @classmethod
    def compose(cls, g1: Tuple[int, bool], g2: Tuple[int, bool]) -> Tuple[int, bool]:
        """Return g1 o g2 (apply g2 first, then g1), as a (k, reflect) pair.
        Verifies the standard dihedral composition rules:
            r_a . r_b = r_{a+b}
            r_a . s_b = s_{a+b}
            s_a . r_b = s_{a-b}
            s_a . s_b = r_{a-b}
        """
        k1, r1 = g1
        k2, r2 = g2
        if not r1 and not r2:
            return ((k1 + k2) % cls.N, False)
        if not r1 and r2:
            return ((k1 + k2) % cls.N, True)
        if r1 and not r2:
            return ((k1 - k2) % cls.N, True)
        # r1 and r2 both reflections
        return ((k1 - k2) % cls.N, False)

    @classmethod
    def identity(cls) -> Tuple[int, bool]:
        return (0, False)

    @classmethod
    def inverse(cls, g: Tuple[int, bool]) -> Tuple[int, bool]:
        k, r = g
        if not r:
            return ((-k) % cls.N, False)
        return (k, True)  # every reflection is its own inverse

    @classmethod
    def orbit(cls, seed: int, generators: Sequence[Tuple[int, bool]] = None) -> List[int]:
        """The set of pitch classes reachable from `seed` under the given
        generators (defaults to the full 24-element group)."""
        gens = generators if generators is not None else cls.group_elements()
        return sorted({cls.apply(seed % cls.N, k, reflect) for (k, reflect) in gens})

    @classmethod
    def quantize(cls, p: int, scale: Sequence[int] = (0, 2, 4, 5, 7, 9, 11)) -> int:
        return min(scale, key=lambda s: min(abs(s - p), 12 - abs(s - p)))

    @classmethod
    def walk(cls, seed: int, ops: Sequence[Tuple[int, bool]]) -> List[int]:
        """Walk an explicit sequence of D12 operations starting from `seed`,
        returning the list of pitch classes visited (this *is* the orbit
        walk -- not an approximation of one)."""
        p = seed % cls.N
        out = []
        for k, reflect in ops:
            p = cls.apply(p, k, reflect)
            out.append(p)
        return out


def deterministic_d12_ops(seed: int, length: int) -> List[Tuple[int, bool]]:
    """Derive a deterministic, seed-dependent sequence of D12 operations
    that alternates rotations and reflections, so the resulting walk uses
    genuine dihedral structure (both symmetry types) rather than only ever
    rotating (which would collapse back to a cyclic-group recurrence)."""
    ops = []
    for i in range(length):
        k = (seed * (i + 1) + 5 * i + 3) % D12Orbit.N
        reflect = (i % 2 == 1)
        ops.append((k, reflect))
    return ops


def generate_motif(seed: int, length: int = 4,
                    scale: Sequence[int] = (0, 2, 4, 5, 7, 9, 11)) -> Dict:
    """Generate a motif via a genuine D12 orbit walk.
    Returns a dict with the raw pitch classes, the quantized (in-scale)
    motif, and the operations used -- fully deterministic given (seed, length).
    """
    ops = deterministic_d12_ops(seed, length)
    raw = D12Orbit.walk(seed, ops)
    quantized = [D12Orbit.quantize(p, scale) for p in raw]
    return {"seed": seed, "ops": ops, "raw_pitch_classes": raw, "motif": quantized}


def pitch_class_to_freq(pitch_class: int, octave: int = 4, a4_freq: float = 440.0) -> float:
    """Convert a pitch class (0=C) at a given octave to a frequency in Hz,
    useful for constraining/quantizing the SoftMod oscillator frequency to
    the motif (critique item #8's suggestion)."""
    # MIDI note number for A4 is 69; C in octave `octave` is midi 12*(octave+1)
    midi = 12 * (octave + 1) + pitch_class
    return a4_freq * (2.0 ** ((midi - 69) / 12.0))


# ===========================================================================
# Golden contour -- real golden-ratio constructions
# ===========================================================================

class GoldenContour:
    PHI = (1 + 5 ** 0.5) / 2

    @classmethod
    def golden_angle_phase(cls, n: float) -> float:
        """theta_n = 2*pi*n / phi**2 -- the golden-angle phase progression."""
        return (2 * math.pi * n) / (cls.PHI ** 2)

    @classmethod
    def normalized_interpolation(cls, n: float, tau: float = 1.0) -> float:
        """c_n = (1 - e^(-n/(phi*tau))) / (1 - e^(-1/(phi*tau)))
        A normalized golden-ratio interpolation contour: monotonically
        increasing, c_0 = 0, c_1 = 1, asymptotically continuing beyond n=1."""
        denom = 1 - math.exp(-1.0 / (cls.PHI * tau))
        if denom == 0:
            return 0.0
        return (1 - math.exp(-n / (cls.PHI * tau))) / denom

    @classmethod
    def contour_value(cls, n: float, amplitude: float = 2.0) -> float:
        """A bounded oscillatory modulation value built from the golden-angle
        phase progression -- suitable for driving a modulation parameter."""
        return amplitude * math.sin(cls.golden_angle_phase(n))

    @classmethod
    def sequence(cls, length: int, amplitude: float = 2.0) -> List[float]:
        return [cls.contour_value(n, amplitude) for n in range(length)]

    @classmethod
    def interpolation_sequence(cls, length: int, tau: float = 1.0) -> List[float]:
        return [cls.normalized_interpolation(n, tau) for n in range(length)]


# ===========================================================================
# Invisible Power specials + combined engine
# ===========================================================================

INVISIBLE_POWER_SPECIALS = {
    "Kimberly Kardashian": {"energy_boost": 1.35, "motif_seed": 11, "label": "KK Invisible Power"},
    "Mrs West": {"energy_boost": 1.45, "motif_seed": 7, "label": "Mrs West Invisible Power"},
}


class InvisiblePowerEngine:
    """Combines the D12 motif orbit and the golden contour into the single
    per-frame "Invisible Power" readout, applying the special per-power
    energy boosts and motif seeds. This class is the only thing the main
    loop talks to; D12Orbit and GoldenContour remain independently testable.
    """

    def __init__(self, default_seed: int = 42, motif_length: int = 4,
                 scale: Sequence[int] = (0, 2, 4, 5, 7, 9, 11)):
        self.default_seed = default_seed
        self.motif_length = motif_length
        self.scale = scale

    def seed_for(self, active_power: str | None) -> int:
        if active_power and active_power in INVISIBLE_POWER_SPECIALS:
            return INVISIBLE_POWER_SPECIALS[active_power]["motif_seed"]
        return self.default_seed

    def energy_boost_for(self, active_power: str | None) -> float:
        if active_power and active_power in INVISIBLE_POWER_SPECIALS:
            return INVISIBLE_POWER_SPECIALS[active_power]["energy_boost"]
        return 1.0

    def generate(self, active_power: str | None = None) -> Dict:
        seed = self.seed_for(active_power)
        motif_data = generate_motif(seed, self.motif_length, self.scale)
        contour = GoldenContour.sequence(self.motif_length)
        return {
            **motif_data,
            "contour": contour,
            "active_power": active_power,
            "energy_boost": self.energy_boost_for(active_power),
        }
