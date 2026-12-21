"""adapters/tier_d/kevin_brown.py"""
from __future__ import annotations
import base64, json, os, sys, uuid
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from adapters.base import SynthAdapter, ParamSpec, Note
from adapters.tier_b.sq8l import _read_wav_stereo, _analyze_audio, SQ8LAdapter

class KevinBrownAdapter(SynthAdapter):
    engine = "kevin_brown"
    tier = "D"
    engine_version = "archive"
    SR = 44100

    def __init__(self, archive_root: Path | None = None, cache_dir: Path | None = None, use_wine: bool = True, sr: int = SR):
        self.archive_root = Path(archive_root) if archive_root else Path(".")
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.use_wine = use_wine
        self.sr = sr

    def enumerate_parameters(self):
        return [ParamSpec("Filter_Cutoff", "float", "hz", 20.0, 20000.0, 2000.0, normalized_key="cutoff_hz")]

    def discover(self):
        found = []
        for dll in sorted(self.archive_root.rglob("*.dll")):
            for fxp_dir in [dll.parent, dll.parent / "presets"]:
                if not fxp_dir.is_dir():
                    continue
                for fxp in sorted(fxp_dir.glob("*.fxp")):
                    found.append({"instrument": dll.stem, "dll": dll, "fxp": fxp})
        return found

    def load_preset(self, path):
        path = Path(path)
        if path.suffix.lower() == ".json":
            return json.loads(path.read_text())
        raw = path.read_bytes()
        return {
            "id": str(uuid.uuid4()),
            "name": path.stem,
            "source": {"engine": self.engine, "engine_version": self.engine_version,
                       "tier": self.tier, "original_format": "fxp", "original_path": str(path)},
            "panel": {"__fxp_b64": base64.b64encode(raw).decode("ascii")},
            "matrix": [],
            "normalized": {},
            "semantic": {"character": "unknown", "envelope": "unknown", "wave": "unknown",
                         "era": "analog", "tags": [], "rule_trace": "pending render"},
            "embedding": None, "audio": None, "prompts": None,
            "provenance": {"created_by": "imported",
                           "created_at": datetime.now(timezone.utc).isoformat(),
                           "derived_from": None, "license": "freeware", "notes": self.engine},
        }

    def save_preset(self, preset, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(preset, indent=2, ensure_ascii=False) + "\n")

    def render(self, preset, notes):
        audio = preset.get("audio")
        if audio and audio.get("reference_wav"):
            wav = Path(audio["reference_wav"])
            if not wav.is_absolute() and self.cache_dir:
                wav = self.cache_dir / wav
            if wav.exists():
                return _read_wav_stereo(wav)
        raise RuntimeError("cached WAV required for kevin_brown render without savihost")

    def fill_from_audio(self, preset, wav_path):
        audio = _read_wav_stereo(wav_path)
        mono = audio.mean(axis=1)
        feats = _analyze_audio(mono, self.sr)
        preset["normalized"] = {
            "cutoff_hz": feats["cutoff_hz"], "resonance_0_1": feats["resonance_0_1"],
            "attack_sec": feats["attack_sec"], "decay_sec": feats["decay_sec"],
            "sustain_0_1": feats["sustain_0_1"], "release_sec": feats["release_sec"],
            "osc_waves": feats["osc_waves"], "osc_levels": feats["osc_levels"],
            "osc_detune_semitones": feats.get("osc_detune_semitones", [0.0]),
            "noise_level_0_1": feats["noise_level_0_1"],
            "lfo_rate_hz": feats["lfo_rate_hz"], "lfo_wave": feats["lfo_wave"],
            "reverb_0_1": 0.0, "drift_0_1": 0.0, "killer_mode_0_1": 0.0,
            "filter_mode": feats["filter_mode"],
            "modulation_sources": [], "modulation_targets": [],
        }
        preset["semantic"] = SQ8LAdapter()._classify_from_normalized(preset["normalized"])
        preset["audio"] = {
            "reference_wav": str(wav_path),
            "reference_notes": [[48, 0.0, 1.0], [55, 1.0, 1.0], [60, 2.0, 1.5]],
            "duration_sec": len(mono) / self.sr,
            "sample_rate": self.sr,
            "peak_db": 20 * np.log10(max(np.abs(audio).max(), 1e-9)),
        }
        return preset
