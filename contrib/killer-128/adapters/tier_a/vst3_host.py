"""adapters/tier_a/vst3_host.py - the shared VST3/CLAP hosting layer.

Tier A plugins are all 64-bit, cross-platform, and expose their parameter trees
through the VST3 SDK (or CLAP). dawdreamer can host them in-process and gives us
both parameter access and offline rendering, so we do not need a subprocess host
like the SQ8L adapter did.

This module is intentionally thin. It exposes exactly three things:

    enumerate_parameters(plugin_path)      -> [(index, name, default, min, max, unit), ...]
    load_preset_state(plugin_path, path)   -> bytes
    render(plugin_path, state, notes, sr)  -> np.ndarray (N, 2) float32

Everything else is the adapter's job.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

try:
    import dawdreamer as daw  # type: ignore
except ImportError:
    daw = None


class VST3HostError(RuntimeError):
    pass


def _require_dawdreamer() -> None:
    if daw is None:
        raise VST3HostError(
            "dawdreamer is required for Tier A adapters. "
            "Install with: pip install dawdreamer"
        )


# ---------------------------------------------------------------------------- #
def enumerate_parameters(plugin_path: Path) -> list[dict]:
    """Return one dict per parameter, in plugin order.

    Fields: index, name, default, min, max, unit, normalized_key (None).
    The `normalized_key` is filled in by each adapter, not here.
    """
    _require_dawdreamer()
    engine = daw.RenderEngine(44100, 512)
    processor = engine.make_plugin_processor("probe", str(plugin_path))
    count = processor.get_plugin_parameter_size()
    out = []
    for i in range(count):
        out.append({
            "index": i,
            "name": processor.get_parameter_name(i),
            "default": processor.get_parameter(i),
            "min": 0.0,
            "max": 1.0,
            "unit": None,
            "normalized_key": None,
        })
    return out


# ---------------------------------------------------------------------------- #
def render(
    plugin_path: Path,
    parameter_values: dict[int, float],
    notes: list[tuple[int, float, float, float]],
    sr: int = 44100,
    tail_sec: float = 2.0,
) -> np.ndarray:
    """Render a note sequence offline.

    parameter_values: {parameter_index: normalized_value_0_1}
    notes:            [(midi, start_sec, dur_sec, velocity_0_1), ...]

    Returns (N, 2) float32.
    """
    _require_dawdreamer()
    engine = daw.RenderEngine(sr, 512)
    processor = engine.make_plugin_processor("synth", str(plugin_path))

    for idx, val in parameter_values.items():
        processor.set_parameter(idx, float(val))

    total_dur = (max((s + d) for _, s, d, _ in notes) if notes else 1.0) + tail_sec
    total_samples = int(total_dur * sr)
    engine.set_data(np.zeros((2, total_samples), dtype=np.float32))

    processor.clear_midi()
    for midi, start, dur, vel in notes:
        processor.add_midi_note(
            midi, int(np.clip(vel, 0.0, 1.0) * 127),
            float(start), float(start + dur),
        )

    engine.render(total_dur)
    audio = engine.get_audio()  # (2, N)
    return audio.T.astype(np.float32)


# ---------------------------------------------------------------------------- #
def preset_paths(plugin_path: Path) -> list[Path]:
    """Best-effort discovery of factory presets near a plugin binary.

    Each Tier A plugin stores factory presets differently. This helper looks in
    the common locations and returns whatever it finds; the adapter filters.
    """
    candidates: list[Path] = []
    base = plugin_path.parent
    for name in ("presets", "Presets", "patches", "Patches", "Factory"):
        d = base / name
        if d.is_dir():
            candidates.extend(p for p in d.rglob("*")
                              if p.is_file() and p.suffix.lower() in (".vstpreset", ".fxp", ".xml"))
    # also look one level up (common for VST3 bundles)
    parent = base.parent
    for name in ("presets", "Presets"):
        d = parent / name
        if d.is_dir():
            candidates.extend(p for p in d.rglob("*")
                              if p.is_file() and p.suffix.lower() in (".vstpreset", ".fxp", ".xml"))
    return sorted(set(candidates))
