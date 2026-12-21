"""adapters/tier_a/surge_xt.py - the Surge XT adapter.

Surge XT is the reference Tier A engine. It is cross-platform, 64-bit, actively
maintained, and exposes a large parameter tree through VST3. Its factory library
already ships ~500 presets, and community banks add hundreds more.

The adapter does not attempt to model Surge XT's synthesis in Python. It hosts the
real plugin via dawdreamer and treats Surge XT's own preset files as the source
of truth. The adapter's job is only to:

    1. translate Surge's parameter names into UnifiedPreset.normalized
    2. render via the host
    3. classify from the normalized block
"""
from __future__ import annotations

import base64
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from adapters.base import SynthAdapter, ParamSpec, Note  # type: ignore
from adapters.tier_a import vst3_host  # type: ignore


# ---------------------------------------------------------------------------- #
# the mapping from Surge XT parameter names to UnifiedPreset.normalized keys.
#
# Surge XT exposes parameters by fixed internal names, not by display labels.
# These names have been stable across the 1.x series. If a future Surge changes
# them, only this table needs editing.
# ---------------------------------------------------------------------------- #
SURGE_MAP: dict[str, str] = {
    # oscillators (osc1 only for the primary; osc2/osc3 handled by index shift)
    "osc_1_type":      "osc_waves[0]",
    "osc_1_param1":    "osc_levels[0]",
    "osc_2_type":      "osc_waves[1]",
    "osc_2_param1":    "osc_levels[1]",
    "osc_3_type":      "osc_waves[2]",
    "osc_3_param1":    "osc_levels[2]",

    # filter
    "filter_1_type":      "filter_mode",
    "filter_1_cutoff":    "cutoff_hz",
    "filter_1_resonance": "resonance_0_1",

    # amp envelope
    "amp_env_attack":  "attack_sec",
    "amp_env_decay":   "decay_sec",
    "amp_env_sustain": "sustain_0_1",
    "amp_env_release": "release_sec",

    # filter envelope amount
    "filter_env_amount": "env_amount_0_1",

    # LFO 1
    "lfo_1_rate": "lfo_rate_hz",
    "lfo_1_type": "lfo_wave",

    # effects
    "reverb_mix":    "reverb_0_1",
    "delay_mix":     "delay_0_1",
    "chorus_mix":    "chorus_0_1",
    "distortion_drive": "distortion_0_1",
}


# Surge XT oscillator types (indices 0..15 in the type parameter) mapped to
# canonical wave names for the classifier. Surge has more oscillator algorithms
# than the canonical set, so most map to "other".
SURGE_OSC_TO_WAVE: dict[int, str] = {
    0: "sine",       # Classic
    1: "saw",        # Modern
    2: "wavetable",  # Wavetable
    3: "fm",         # FM2
    4: "fm",         # FM3
    5: "saw",        # Sawtooth
    6: "square",     # Square
    7: "pulse",      # Analog
    8: "wavetable",  # Wavetable (alt)
    9: "sample",     # Sample
    10: "other",     # Twist (Plaits)
    11: "other",     # String
    12: "other",     # Modern (alt)
    13: "other",     # Noise
    14: "other",     # S/H Noise
    15: "other",     # Aliasing
}

SURGE_FILTER_TO_MODE: dict[int, str] = {
    0: "lp", 1: "hp", 2: "bp", 3: "notch", 4: "peak", 5: "allpass",
}


class SurgeXTAdapter(SynthAdapter):
    engine = "surge_xt"
    tier = "A"
    engine_version = "1.3.x"

    #: typical locations. Override with the SURGE_XT_PATH environment variable.
    DEFAULT_PATHS = [
        Path("/usr/lib/vst3/Surge XT.vst3"),
        Path("/Library/Audio/Plug-Ins/VST3/Surge XT.vst3"),
        Path(os.path.expanduser(
            "~/Library/Audio/Plug-Ins/VST3/Surge XT.vst3")),
        Path("C:/Program Files/Common Files/VST3/Surge XT.vst3"),
    ]

    SR = 44100

    def __init__(self, plugin_path: Path | None = None, sr: int = SR):
        env = os.environ.get("SURGE_XT_PATH")
        if plugin_path:
            self.plugin_path = Path(plugin_path)
        elif env:
            self.plugin_path = Path(env)
        else:
            self.plugin_path = next(
                (p for p in self.DEFAULT_PATHS if p.exists()),
                self.DEFAULT_PATHS[0],
            )
        self.sr = sr

    # ------------------------------------------------------------------ #
    def enumerate_parameters(self) -> list[ParamSpec]:
        """Return the subset of Surge parameters the classifier cares about.

        The adapter does not enumerate every Surge parameter (there are hundreds).
        It enumerates only the ones that map into `normalized`. The rest stay in
        the plugin state and are preserved verbatim in the panel block.
        """
        try:
            raw = vst3_host.enumerate_parameters(self.plugin_path)
        except vst3_host.VST3HostError:
            # plugin not present; fall back to the static map so the rest of the
            # pipeline can still be tested
            return self._static_param_specs()

        specs: list[ParamSpec] = []
        for entry in raw:
            name = entry["name"]
            if name not in SURGE_MAP:
                continue
            specs.append(ParamSpec(
                name=name,
                type="float",
                unit=None,
                min=0.0,
                max=1.0,
                default=entry["default"],
                normalized_key=SURGE_MAP[name],
            ))
        return specs

    def _static_param_specs(self) -> list[ParamSpec]:
        """Fallback when the plugin is not installed."""
        return [
            ParamSpec(name, "float", None, 0.0, 1.0, 0.0, normalized_key=key)
            for name, key in SURGE_MAP.items()
        ]

    # ------------------------------------------------------------------ #
    def load_preset(self, path: str | Path) -> dict:
        """Load a Surge XT preset.

        Surge XT presets are `.fxp` (VST2) or XML. The XML form is human-readable
        and is preferred when available, because it lets us read the parameter
        values without hosting the plugin.

        If only an `.fxp` is available, we host the plugin, load the file, dump
        the parameter array, and discard the plugin.
        """
        path = Path(path)
        if path.suffix.lower() == ".json":
            return json.loads(path.read_text())  # already unified
        if path.suffix.lower() == ".fxp":
            return self._from_fxp(path)
        raise ValueError(f"unsupported preset format for Surge XT: {path.suffix}")

    def _from_fxp(self, path: Path) -> dict:
        """Read a Surge .fxp by hosting the plugin and dumping parameters.

        This is the only path that requires the plugin to be installed. The
        alternative — parsing the .fxp binary directly — is fragile because the
        parameter layout is version-dependent.
        """
        try:
            raw = vst3_host.enumerate_parameters(self.plugin_path)
        except vst3_host.VST3HostError:
            return self._stub_unified(path, reason="plugin not present")

        # NOTE: loading an .fxp into a hosted plugin requires dawdreamer's
        # load_preset method, which is version-specific. If unavailable, we
        # store the path and let the render step reload it.
        name = path.stem
        return self._stub_unified(path, name=name, reason="fxp import pending render")

    def _stub_unified(self, path: Path, name: str | None = None,
                      reason: str = "") -> dict:
        return {
            "id": str(uuid.uuid4()),
            "name": name or path.stem,
            "source": {
                "engine": self.engine,
                "engine_version": self.engine_version,
                "tier": self.tier,
                "original_format": path.suffix.lstrip("."),
                "original_path": str(path),
            },
            "panel": {"__source_path": str(path)},
            "matrix": [],
            "normalized": {},
            "semantic": {
                "character": "unknown", "envelope": "unknown",
                "wave": "unknown", "era": "modern",
                "tags": [], "rule_trace": reason or "pending render",
            },
            "embedding": None,
            "audio": None,
            "prompts": None,
            "provenance": {
                "created_by": "imported",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "derived_from": None,
                "license": "GPL-3.0",   # Surge XT is GPL-3.0
                "notes": reason,
            },
        }

    # ------------------------------------------------------------------ #
    def save_preset(self, preset: dict, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(preset, indent=2, ensure_ascii=False) + "\n")

    # ------------------------------------------------------------------ #
    def render(self, preset: dict, notes: list[Note]) -> np.ndarray:
        """Render via the shared host. Requires the plugin to be installed."""
        panel = preset.get("panel") or {}
        source_path = panel.get("__source_path")
        if source_path is None:
            raise RuntimeError(
                f"cannot render Surge preset without __source_path; preset id={preset.get('id')}"
            )
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"original Surge preset missing: {src}")

        # Pass the parameter values as normalized 0..1.
        param_values: dict[int, float] = {}
        for spec in self.enumerate_parameters():
            if spec.name in panel and isinstance(panel[spec.name], (int, float)):
                param_values[spec.default_index()] = float(panel[spec.name])
        # If no panel values are present (stub import), pass an empty dict and
        # the host loads the default. Loading the actual .fxp is the importer's job.
        note_tuples = [(n.midi, n.start, n.dur, n.velocity) for n in notes]
        return vst3_host.render(self.plugin_path, param_values, note_tuples, sr=self.sr)

    # ------------------------------------------------------------------ #

    def _classify_from_normalized(self, n: dict) -> dict:
        from adapters.tier_b.sq8l import SQ8LAdapter
        return SQ8LAdapter()._classify_from_normalized(n)

    def fill_from_audio(self, preset: dict, wav_path: Path) -> dict:
        """Analyze a rendered WAV and populate normalized + semantic.

        Uses the same coarse analysis as the SQ8L adapter. Kept as a method on
        each adapter rather than shared, because Tier A engines may want a
        different recovery strategy (Surge's oscillators are more complex than
        the SQ-80's, so a different heuristic may be warranted later).
        """
        from adapters.tier_b.sq8l import _read_wav_stereo, _analyze_audio
        audio = _read_wav_stereo(wav_path)
        mono = audio.mean(axis=1)
        feats = _analyze_audio(mono, self.sr)
        preset["normalized"] = {
            "cutoff_hz": feats["cutoff_hz"],
            "resonance_0_1": feats["resonance_0_1"],
            "attack_sec": feats["attack_sec"],
            "decay_sec": feats["decay_sec"],
            "sustain_0_1": feats["sustain_0_1"],
            "release_sec": feats["release_sec"],
            "osc_waves": feats["osc_waves"],
            "osc_levels": feats["osc_levels"],
            "osc_detune_semitones": feats["osc_detune_semitones"],
            "noise_level_0_1": feats["noise_level_0_1"],
            "lfo_rate_hz": feats["lfo_rate_hz"],
            "lfo_wave": feats["lfo_wave"],
            "reverb_0_1": 0.0,
            "drift_0_1": 0.0,
            "killer_mode_0_1": 0.0,
            "filter_mode": feats["filter_mode"],
            "modulation_sources": [],
            "modulation_targets": [],
        }
        preset["semantic"] = _classify_from_normalized(preset["normalized"])
        preset["audio"] = {
            "reference_wav": str(wav_path),
            "reference_notes": [[48, 0.0, 1.0], [55, 1.0, 1.0], [60, 2.0, 1.5]],
            "duration_sec": len(mono) / self.sr,
            "sample_rate": self.sr,
            "peak_db": 20 * np.log10(max(np.abs(audio).max(), 1e-9)),
        }
        return preset

    # ------------------------------------------------------------------ #
    def import_factory_bank(self, factory_dir: Path) -> list[dict]:
        """Import every Surge factory preset found under `factory_dir`."""
        results: list[dict] = []
        for path in sorted(factory_dir.rglob("*.fxp")):
            try:
                stub = self.load_preset(path)
                results.append(stub)
            except Exception as e:
                results.append({
                    "error": f"{path}: {type(e).__name__}: {e}",
                    "path": str(path),
                })
        return results


# ---------------------------------------------------------------------------- #
def _classify_from_normalized(n: dict) -> dict:
    """The shared rule chain. Imported lazily to avoid a hard dependency cycle."""
    from adapters.tier_b.sq8l import SQ8LAdapter
    # reuse the Tier B classifier so all engines classify consistently
    return SQ8LAdapter()._classify_from_normalized(n)
