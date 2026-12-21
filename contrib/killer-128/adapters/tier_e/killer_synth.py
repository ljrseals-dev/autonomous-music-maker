"""adapters/tier_e/killer_synth.py — the reference adapter (Tier E).

Wraps the Killer Synth (Ionic Performer / Synthi-style) and converts between its
native Preset dataclass and the UnifiedPreset contract.

Round-trip guarantee:
    UnifiedPreset → native Preset → render → WAV → native Preset → UnifiedPreset
is stable. The `panel` block is preserved; the `normalized` block is derived
and therefore idempotent when the same full_panel defaults are applied.
"""
from __future__ import annotations
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

# Engine lives at killer-128 root (copied from studio / attachments).
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from killer_synth import (  # type: ignore
    Preset,
    KillerSynth,
    DEFAULT_PANEL,
    SR,
)

from adapters.base import SynthAdapter, ParamSpec, Note


# --- native panel schema ----------------------------------------------------
KILLER_PARAMS: list[ParamSpec] = [
    ParamSpec("Osc1 Wave", "enum", None, enum_values=["sine", "tri", "saw", "square"], default="saw"),
    ParamSpec("Osc1 Level", "float", "0_1", min=0.0, max=1.0, default=1.0, normalized_key="osc_levels[0]"),
    ParamSpec("Osc2 Wave", "enum", None, enum_values=["sine", "tri", "saw", "square"], default="saw"),
    ParamSpec("Osc2 Level", "float", "0_1", min=0.0, max=1.0, default=0.0, normalized_key="osc_levels[1]"),
    ParamSpec("Osc3 Wave", "enum", None, enum_values=["sine", "tri", "saw", "square"], default="sine"),
    ParamSpec("Osc3 Level", "float", "0_1", min=0.0, max=1.0, default=0.0, normalized_key="osc_levels[2]"),
    ParamSpec("Osc2 Detune", "float", "semitones", min=-24.0, max=24.0, default=0.0),
    ParamSpec("Filter Mode", "enum", None, enum_values=["lp", "bp", "hp", "notch"], default="lp"),
    ParamSpec("Filter Cutoff", "float", "hz", min=20.0, max=20000.0, default=2000.0, normalized_key="cutoff_hz"),
    ParamSpec("Filter Resonance", "float", "0_1", min=0.0, max=0.98, default=0.2, normalized_key="resonance_0_1"),
    ParamSpec("Env Amount", "float", "0_1", min=0.0, max=8.0, default=0.0, normalized_key="env_amount_0_1"),
    ParamSpec("Env Attack", "float", "sec", min=0.001, max=10.0, default=0.01, normalized_key="attack_sec"),
    ParamSpec("Env Decay", "float", "sec", min=0.001, max=10.0, default=0.2, normalized_key="decay_sec"),
    ParamSpec("Env Sustain", "float", "0_1", min=0.0, max=1.0, default=0.7, normalized_key="sustain_0_1"),
    ParamSpec("Env Release", "float", "sec", min=0.001, max=10.0, default=0.3, normalized_key="release_sec"),
    ParamSpec("Noise Level", "float", "0_1", min=0.0, max=1.0, default=0.0, normalized_key="noise_level_0_1"),
    ParamSpec("LFO Rate", "float", "hz", min=0.01, max=30.0, default=5.0, normalized_key="lfo_rate_hz"),
    ParamSpec(
        "LFO Wave",
        "enum",
        None,
        enum_values=["sine", "tri", "saw", "square", "S&H"],
        default="sine",
        normalized_key="lfo_wave",
    ),
    ParamSpec("Mod Wheel", "float", "0_1", min=0.0, max=1.0, default=0.0, normalized_key="mod_wheel_0_1"),
    ParamSpec("Reverb Amount", "float", "0_1", min=0.0, max=1.0, default=0.0, normalized_key="reverb_0_1"),
    ParamSpec("Osc Drift", "float", "0_1", min=0.0, max=0.1, default=0.0, normalized_key="drift_0_1"),
    ParamSpec("Killer Mode", "float", "0_1", min=0.0, max=1.0, default=0.0, normalized_key="killer_mode_0_1"),
    ParamSpec("Balance", "float", "0_1", min=0.0, max=1.0, default=0.5),
    ParamSpec("Master Volume", "float", "0_1", min=0.0, max=1.0, default=0.7),
]

WAVE_FROM_NATIVE = {
    "sine": "sine",
    "tri": "tri",
    "saw": "saw",
    "square": "square",
}


class KillerAdapter(SynthAdapter):
    engine = "killer_synth"
    tier = "E"
    engine_version = "0.3.0-polyblep"

    def __init__(self, sr: int = SR, seed: int = 0):
        self.sr = sr
        self.synth = KillerSynth(sr=sr, seed=seed)
        self._param_index = {p.name: p for p in KILLER_PARAMS}

    def enumerate_parameters(self) -> list[ParamSpec]:
        return list(KILLER_PARAMS)

    def load_preset(self, path: str | Path) -> dict:
        """Read a native Killer preset JSON or an already-unified file."""
        import json

        path = Path(path)
        raw = json.loads(path.read_text())
        if "source" in raw and "normalized" in raw:
            return raw
        native = Preset.from_dict(raw)
        return self._native_to_unified(native, original_path=str(path))

    def save_preset(self, preset: dict, path: str | Path) -> None:
        import json

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(preset, indent=2, ensure_ascii=False) + "\n")

    def render(self, preset: dict, notes: list[Note]) -> np.ndarray:
        native = self._unified_to_native(preset)
        seq = [(n.midi, n.start, n.dur) for n in notes]
        return self.synth.render_sequence(native, seq)

    # --- conversion helpers -------------------------------------------------

    def _native_to_unified(
        self,
        preset: Preset,
        original_path: str | None = None,
        patch_id: str | None = None,
    ) -> dict:
        panel = preset.full_panel()
        normalized = self._normalize(panel, preset.matrix)
        semantic = self._classify(normalized, panel)
        return {
            "id": patch_id or str(uuid.uuid4()),
            "name": preset.name,
            "source": {
                "engine": self.engine,
                "engine_version": self.engine_version,
                "tier": self.tier,
                "original_format": "native",
                "original_path": original_path,
            },
            "panel": dict(preset.panel),
            "matrix": [list(m) for m in preset.matrix],
            "normalized": normalized,
            "semantic": semantic,
            "embedding": None,
            "audio": None,
            "prompts": None,
            "provenance": {
                "created_by": "human",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "derived_from": None,
                "license": "CC0",
                "notes": "Tier E archetype",
            },
        }

    def _unified_to_native(self, unified: dict) -> Preset:
        panel = dict(unified.get("panel", {}))
        matrix = [list(m) for m in unified.get("matrix", [])]
        return Preset(unified["name"], panel, matrix)

    def _normalize(self, panel: dict, matrix: list) -> dict:
        def wave(level: float, w: str) -> str | None:
            return WAVE_FROM_NATIVE.get(w) if level > 0.0 else None

        osc_waves = [
            wave(panel["Osc1 Level"], panel["Osc1 Wave"]),
            wave(panel["Osc2 Level"], panel["Osc2 Wave"]),
            wave(panel["Osc3 Level"], panel["Osc3 Wave"]),
        ]
        osc_waves = [w for w in osc_waves if w is not None]
        if panel.get("Noise Level", 0) > 0.4 and not osc_waves:
            osc_waves = ["noise"]

        mod_sources: list[str] = []
        mod_targets: list[str] = []
        for src, dst, depth in matrix:
            if src not in mod_sources:
                mod_sources.append(src)
            if dst not in mod_targets:
                mod_targets.append(dst)

        return {
            "cutoff_hz": float(panel["Filter Cutoff"]),
            "resonance_0_1": float(panel["Filter Resonance"]),
            "attack_sec": float(panel["Env Attack"]),
            "decay_sec": float(panel["Env Decay"]),
            "sustain_0_1": float(panel["Env Sustain"]),
            "release_sec": float(panel["Env Release"]),
            "env_amount_0_1": float(panel["Env Amount"]),
            "osc_waves": osc_waves,
            "osc_levels": [
                float(panel["Osc1 Level"]),
                float(panel["Osc2 Level"]),
                float(panel["Osc3 Level"]),
            ],
            "osc_detune_semitones": [float(panel["Osc2 Detune"])],
            "noise_level_0_1": float(panel["Noise Level"]),
            "lfo_rate_hz": float(panel["LFO Rate"]),
            "lfo_wave": panel["LFO Wave"],
            "mod_wheel_0_1": float(panel["Mod Wheel"]),
            "reverb_0_1": float(panel["Reverb Amount"]),
            "drift_0_1": float(panel["Osc Drift"]),
            "killer_mode_0_1": float(panel["Killer Mode"]),
            "filter_mode": panel["Filter Mode"],
            "modulation_sources": mod_sources,
            "modulation_targets": mod_targets,
        }

    def _classify(self, n: dict, panel: dict) -> dict:
        """Rule-based classifier reading normalized. Drone before ambient/pad."""
        cut = n["cutoff_hz"]
        res = n["resonance_0_1"]
        a = n["attack_sec"]
        d = n["decay_sec"]
        s = n["sustain_0_1"]
        r = n["release_sec"]
        noise = n["noise_level_0_1"]
        lfo = n["lfo_rate_hz"]
        lw = n["lfo_wave"]
        mw = n["mod_wheel_0_1"]
        waves = n["osc_waves"]
        o1 = waves[0] if len(waves) > 0 else None
        o2 = waves[1] if len(waves) > 1 else None
        levels = n["osc_levels"]

        # character priority chain
        if cut < 500 and levels[1] > 0.2 and levels[0] > 0.8:
            ch = "bass"
        elif cut < 800 and res > 0.85:
            ch = "acid"
        elif noise > 0.5 and a < 0.01 and r < 0.2:
            ch = "perc"
        elif lfo > 15 and lw in ("S&H", "sh"):
            ch = "glitch"
        elif a > 1.0 and s > 0.9:
            ch = "drone"
        elif a > 0.5 and r > 1.0:
            ch = "ambient" if cut < 1200 else "pad"
        elif o1 == o2 == "sine" and r > 0.8:
            ch = "bell"
        elif o1 == "sine" and lfo > 4 and mw > 0.2:
            ch = "theremin"
        elif o1 == "saw" and o2 == "square" and res > 0.8:
            ch = "formant"
        elif o1 == o2 == "saw" and a > 0.3:
            ch = "strings"
        elif o1 == o2 == "saw" and 0.05 < a <= 0.3:
            ch = "brass"
        elif a < 0.01 and s < 0.1:
            ch = "pluck"
        elif cut < 300 and o1 == "sine":
            ch = "sub"
        elif o1 == "square" and a < 0.01 and s == 0:
            ch = "arp"
        else:
            ch = "lead"

        if a > 0.8:
            env = "padded"
        elif a < 0.01 and d < 0.15 and s < 0.1:
            env = "percussive"
        elif a < 0.02 and s < 0.3:
            env = "plucky"
        elif s > 0.9 and r > 1.0:
            env = "droning"
        elif a < 0.05 and s > 0.6:
            env = "stabbing"
        else:
            env = "sustained"

        wave = "noise" if noise > 0.4 else (o1 or "saw")
        km = n["killer_mode_0_1"] > 0.5
        drift = n["drift_0_1"]
        if km or drift > 0.01:
            era = "lo-fi analog"
        elif res > 0.85:
            era = "acid analog"
        else:
            era = "analog"

        return {
            "character": ch,
            "envelope": env,
            "wave": wave,
            "era": era,
            "tags": [],
            "rule_trace": (
                f"cutoff={cut} res={res} attack={a} drone_before_ambient=1 "
                f"-> {ch}/{env}/{wave}/{era}"
            ),
        }
