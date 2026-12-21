"""adapters/base.py — the SynthAdapter contract.

Every engine adapter implements exactly four methods. Nothing else is required.
The adapter is the only place in the system that knows engine-specific parameter names.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class ParamSpec:
    """Describes one parameter the engine exposes. Returned by enumerate_parameters()."""
    name: str                 # engine-native name, e.g. "Osc1 Wave"
    type: str                 # "float" | "int" | "enum" | "bool" | "pins"
    unit: str | None          # "hz" | "sec" | "0_1" | "semitones" | None
    min: float | None = None
    max: float | None = None
    default: Any = None
    enum_values: list[str] | None = None
    normalized_key: str | None = None   # maps into UnifiedPreset.normalized, or None if panel-only


@dataclass
class Note:
    """One note event: midi pitch, start time in seconds, duration in seconds."""
    midi: int
    start: float
    dur: float
    velocity: float = 0.8


class SynthAdapter(ABC):
    """The contract. Every tier implements these four methods."""

    #: short engine identifier, e.g. "killer_synth", "surge_xt", "sq8l"
    engine: str = "unnamed"

    #: which tier this adapter belongs to (A-F per the master prompt)
    tier: str = "?"

    #: engine version string, recorded in every UnifiedPreset this adapter emits
    engine_version: str = "0.0.0"

    @abstractmethod
    def enumerate_parameters(self) -> list[ParamSpec]:
        """Return every parameter the engine exposes. Used for normalization maps."""

    @abstractmethod
    def load_preset(self, path: str | Path) -> dict:
        """Load a native preset file and return a UnifiedPreset-shaped dict."""

    @abstractmethod
    def render(self, preset: dict, notes: list[Note]) -> "np.ndarray":
        """Render a UnifiedPreset to stereo float32 PCM at the adapter's sample rate."""

    @abstractmethod
    def save_preset(self, preset: dict, path: str | Path) -> None:
        """Write a UnifiedPreset back to disk. Format is adapter-defined."""
