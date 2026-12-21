"""adapters/tier_b/sq8l.py - the SQ8L adapter.

SQ8L is a 32-bit VST2 emulation of the Ensoniq SQ-80 / ESQ-1 by Siegfried Kullmann.
Three render modes: HEADLESS_HOST, IN_PROCESS, CACHED_SAMPLE (default).
"""
from __future__ import annotations

import base64
import json
import os
import struct
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from adapters.base import SynthAdapter, ParamSpec, Note  # type: ignore


class RenderMode(str, Enum):
    HEADLESS_HOST = "headless_host"
    IN_PROCESS = "in_process"
    CACHED_SAMPLE = "cached_sample"


SQ8L_PARAMS: list[ParamSpec] = [
    ParamSpec("OSC1_WAVE", "enum", None, enum_values=[
        "sine", "tri", "saw", "square", "pulse", "noise",
        "wave1", "wave2", "wave3", "wave4", "wave5", "wave6", "wave7", "wave8",
    ], default="saw", normalized_key="osc_waves[0]"),
    ParamSpec("OSC1_LEVEL", "float", "0_1", min=0.0, max=1.0, default=1.0, normalized_key="osc_levels[0]"),
    ParamSpec("OSC1_FINE", "float", "cents", min=-100.0, max=100.0, default=0.0, normalized_key="osc_detune_semitones[0]"),
    ParamSpec("OSC2_WAVE", "enum", None, enum_values=[
        "sine", "tri", "saw", "square", "pulse", "noise",
        "wave1", "wave2", "wave3", "wave4", "wave5", "wave6", "wave7", "wave8",
    ], default="saw", normalized_key="osc_waves[1]"),
    ParamSpec("OSC2_LEVEL", "float", "0_1", min=0.0, max=1.0, default=1.0, normalized_key="osc_levels[1]"),
    ParamSpec("OSC2_FINE", "float", "cents", min=-100.0, max=100.0, default=0.0, normalized_key="osc_detune_semitones[1]"),
    ParamSpec("OSC3_WAVE", "enum", None, enum_values=[
        "sine", "tri", "saw", "square", "pulse", "noise",
        "wave1", "wave2", "wave3", "wave4", "wave5", "wave6", "wave7", "wave8",
    ], default="saw", normalized_key="osc_waves[2]"),
    ParamSpec("OSC3_LEVEL", "float", "0_1", min=0.0, max=1.0, default=1.0, normalized_key="osc_levels[2]"),
    ParamSpec("FILTER_MODE", "enum", None, enum_values=["lp", "hp", "bp", "notch"], default="lp", normalized_key="filter_mode"),
    ParamSpec("FILTER_CUTOFF", "float", "hz", min=20.0, max=20000.0, default=2000.0, normalized_key="cutoff_hz"),
    ParamSpec("FILTER_RES", "float", "0_1", min=0.0, max=1.0, default=0.1, normalized_key="resonance_0_1"),
    ParamSpec("ENV1_ATTACK", "float", "sec", min=0.0, max=10.0, default=0.01, normalized_key="attack_sec"),
    ParamSpec("ENV1_DECAY", "float", "sec", min=0.0, max=10.0, default=0.3, normalized_key="decay_sec"),
    ParamSpec("ENV1_SUSTAIN", "float", "0_1", min=0.0, max=1.0, default=0.7, normalized_key="sustain_0_1"),
    ParamSpec("ENV1_RELEASE", "float", "sec", min=0.0, max=10.0, default=0.3, normalized_key="release_sec"),
    ParamSpec("LFO1_RATE", "float", "hz", min=0.01, max=30.0, default=5.0, normalized_key="lfo_rate_hz"),
    ParamSpec("LFO1_WAVE", "enum", None, enum_values=["sine", "tri", "saw", "square", "S&H"], default="sine", normalized_key="lfo_wave"),
    ParamSpec("MASTER_VOL", "float", "0_1", min=0.0, max=1.0, default=0.8),
]


def _read_fxp(path: Path) -> tuple[str, bytes]:
    data = path.read_bytes()
    if data[:4] != b"CcnK":
        raise ValueError(f"not a VST2 .fxp file: {path}")
    offset = 4 + 4 + 4 + 4 + 4 + 4 + 4
    name_raw = data[offset:offset + 28]
    name = name_raw.split(b"\x00", 1)[0].decode("ascii", errors="replace").strip()
    offset += 28
    fx_magic = struct.unpack("<I", data[8:12])[0]
    if fx_magic == 0x4B4E6343:
        chunk_size = struct.unpack("<I", data[offset:offset + 4])[0]
        offset += 4
        state = data[offset:offset + chunk_size]
    else:
        state = data[offset:]
    return name, state


def _read_syx_bank(path: Path) -> list[tuple[str, bytes]]:
    data = path.read_bytes()
    programs: list[tuple[str, bytes]] = []
    i = 0
    while i < len(data):
        if data[i] != 0xF0:
            i += 1
            continue
        j = data.find(b"\xF7", i)
        if j < 0:
            break
        msg = data[i:j + 1]
        if len(msg) > 4 and msg[1] == 0x0F and msg[2] in (0x03, 0x02):
            name = f"prog_{len(programs):03d}"
            programs.append((name, msg))
        i = j + 1
    return programs


def _read_wav_stereo(path: Path) -> np.ndarray:
    import wave
    with wave.open(str(path), "rb") as w:
        n = w.getnframes()
        raw = w.readframes(n)
        ch = w.getnchannels()
        sw = w.getsampwidth()
        if sw != 2:
            raise ValueError(f"only 16-bit PCM WAVs supported, got {sw * 8}-bit")
        arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if ch == 1:
            arr = np.stack([arr, arr], axis=1)
        else:
            arr = arr.reshape(-1, ch)[:, :2]
        return arr


def _write_fxp(path: Path, preset: dict) -> None:
    raw_b64 = preset.get("panel", {}).get("__raw_state_b64")
    state = base64.b64decode(raw_b64) if raw_b64 else b""
    name = preset.get("name", "Untitled").encode("ascii", errors="replace")[:28]
    name = name + b"\x00" * (28 - len(name))
    header = (
        b"CcnK"
        + struct.pack("<I", 0)
        + struct.pack("<I", 0x4B4E6343)
        + struct.pack("<I", 1)
        + struct.pack("<I", 0)
        + struct.pack("<I", 1)
        + struct.pack("<I", 0)
        + name
        + struct.pack("<I", len(state))
    )
    blob = header + state
    blob = blob[:4] + struct.pack("<I", len(blob)) + blob[8:]
    path.write_bytes(blob)


def _empty_features() -> dict:
    return {
        "cutoff_hz": 2000.0, "resonance_0_1": 0.2,
        "attack_sec": 0.01, "decay_sec": 0.2,
        "sustain_0_1": 0.7, "release_sec": 0.3,
        "osc_waves": ["saw"], "osc_levels": [1.0, 0.0, 0.0],
        "osc_detune_semitones": [0.0],
        "noise_level_0_1": 0.0, "lfo_rate_hz": 5.0, "lfo_wave": "sine",
        "filter_mode": "lp",
    }


def _analyze_audio(mono: np.ndarray, sr: int) -> dict:
    frame = max(int(sr * 0.01), 64)
    rms = np.sqrt(np.convolve(mono ** 2, np.ones(frame) / frame, mode="same"))
    if rms.max() < 1e-6:
        return _empty_features()
    rms = rms / rms.max()
    peak_idx = int(np.argmax(rms))
    a_idx = int(np.argmax(rms > 0.9 * rms.max()))
    attack_sec = a_idx / sr
    decay_candidates = np.where(rms[peak_idx:] < 0.6)[0]
    decay_sec = (decay_candidates[0] / sr) if len(decay_candidates) else 0.1
    if len(rms) > 3:
        sustain_region = rms[2 * len(rms) // 3: -len(rms) // 10 or None]
        sustain = float(sustain_region.mean()) if len(sustain_region) else 0.0
    else:
        sustain = 0.0
    tail = rms[-int(sr * 0.5):] if len(rms) > sr else rms[-len(rms) // 5:]
    release_sec = float(np.sum(tail > 0.05) / sr) if len(tail) else 0.1
    S = np.abs(np.fft.rfft(mono * np.hanning(len(mono))))
    freqs = np.fft.rfftfreq(len(mono), 1 / sr)
    centroid = float(np.sum(freqs * S) / max(S.sum(), 1e-9))
    cutoff_hz = float(np.clip(centroid * 2.0, 200.0, 16000.0))
    log_mean = np.exp(np.mean(np.log(S + 1e-9)))
    arith_mean = np.mean(S) + 1e-9
    flatness = float(log_mean / arith_mean)
    noise_level = float(np.clip(flatness * 4.0, 0.0, 1.0))
    peak_ratio = float(np.max(S) / max(arith_mean, 1e-9))
    resonance_0_1 = float(np.clip((peak_ratio - 3.0) / 20.0, 0.0, 0.98))
    zc = float(np.mean(np.abs(np.diff(np.sign(mono))) > 0))
    if zc < 0.02:
        w = "sine"
    elif zc < 0.05:
        w = "tri"
    elif zc < 0.15:
        w = "saw"
    else:
        w = "square"
    if noise_level > 0.4:
        w = "noise"
    rms_dc = rms - rms.mean()
    L = np.abs(np.fft.rfft(rms_dc))
    lf = np.fft.rfftfreq(len(rms_dc), 1 / sr)
    band = (lf > 0.1) & (lf < 20.0)
    if band.any():
        peak = int(np.argmax(L[band]))
        lfo_rate = float(lf[band][peak])
    else:
        lfo_rate = 5.0
    return {
        "cutoff_hz": cutoff_hz,
        "resonance_0_1": resonance_0_1,
        "attack_sec": max(attack_sec, 0.001),
        "decay_sec": max(decay_sec, 0.001),
        "sustain_0_1": sustain,
        "release_sec": max(release_sec, 0.001),
        "osc_waves": [w, w, w],
        "osc_levels": [1.0, 0.0, 0.0],
        "osc_detune_semitones": [0.0, 0.0, 0.0],
        "noise_level_0_1": noise_level,
        "lfo_rate_hz": lfo_rate,
        "lfo_wave": "sine",
        "filter_mode": "lp",
    }


class SQ8LAdapter(SynthAdapter):
    engine = "sq8l"
    tier = "B"
    engine_version = "0.91b"
    DEFAULT_PLUGIN_PATH = Path(os.environ.get("SQ8L_PATH", "/usr/lib/vst/sq8l.dll"))
    DEFAULT_HOST = os.environ.get("VST_HOST", "carla-single")
    SR = 44100

    def __init__(
        self,
        render_mode: RenderMode = RenderMode.CACHED_SAMPLE,
        plugin_path: Path | None = None,
        host_binary: str | None = None,
        cache_dir: Path | None = None,
        sr: int = SR,
    ):
        self.render_mode = RenderMode(render_mode)
        self.plugin_path = Path(plugin_path) if plugin_path else self.DEFAULT_PLUGIN_PATH
        self.host_binary = host_binary or self.DEFAULT_HOST
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.sr = sr
        self._param_index = {p.name: p for p in SQ8L_PARAMS}
        self._inproc_plugin = None

    def enumerate_parameters(self) -> list[ParamSpec]:
        return list(SQ8L_PARAMS)

    def load_preset(self, path: str | Path) -> dict:
        path = Path(path)
        if path.suffix.lower() == ".json":
            return json.loads(path.read_text())
        if path.suffix.lower() == ".fxp":
            name, state = _read_fxp(path)
            return self._from_fxp(name, state, source_path=str(path))
        if path.suffix.lower() == ".syx":
            programs = _read_syx_bank(path)
            if len(programs) == 1:
                name, state = programs[0]
                return self._from_syx(name, state, source_path=str(path))
            raise ValueError(
                f"{path} contains {len(programs)} programs; use load_syx_bank() instead"
            )
        raise ValueError(f"unsupported preset format: {path.suffix}")

    def load_syx_bank(self, path: str | Path) -> list[dict]:
        path = Path(path)
        programs = _read_syx_bank(path)
        return [
            self._from_syx(name, state, source_path=f"{path}::{name}")
            for name, state in programs
        ]

    def save_preset(self, preset: dict, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(preset, indent=2, ensure_ascii=False) + "\n")

    def render(self, preset: dict, notes: list[Note]) -> np.ndarray:
        if self.render_mode is RenderMode.CACHED_SAMPLE:
            return self._render_cached(preset)
        if self.render_mode is RenderMode.HEADLESS_HOST:
            return self._render_headless(preset, notes)
        if self.render_mode is RenderMode.IN_PROCESS:
            return self._render_inproc(preset, notes)
        raise ValueError(f"unknown render mode: {self.render_mode}")

    def _render_cached(self, preset: dict) -> np.ndarray:
        audio = preset.get("audio")
        if not audio or not audio.get("reference_wav"):
            raise RuntimeError(
                f"CACHED_SAMPLE mode requires audio.reference_wav for preset {preset.get('id')}"
            )
        wav_path = Path(audio["reference_wav"])
        if not wav_path.is_absolute():
            wav_path = (self.cache_dir or Path.cwd()) / wav_path
        if not wav_path.exists():
            raise FileNotFoundError(f"cached WAV missing: {wav_path}")
        return _read_wav_stereo(wav_path)

    def _render_headless(self, preset: dict, notes: list[Note]) -> np.ndarray:
        if not self.plugin_path.exists():
            raise FileNotFoundError(f"SQ8L plugin not found: {self.plugin_path}")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            preset_path = tmp / "preset.fxp"
            _write_fxp(preset_path, preset)
            notes_path = tmp / "notes.json"
            notes_path.write_text(json.dumps([
                {"midi": n.midi, "start": n.start, "dur": n.dur, "vel": n.velocity}
                for n in notes
            ]))
            out_path = tmp / "out.wav"
            cmd = [
                self.host_binary,
                "--plugin", str(self.plugin_path),
                "--preset", str(preset_path),
                "--notes", str(notes_path),
                "--out", str(out_path),
                "--sr", str(self.sr),
            ]
            subprocess.run(cmd, check=True, capture_output=True)
            return _read_wav_stereo(out_path)

    def _render_inproc(self, preset: dict, notes: list[Note]) -> np.ndarray:
        try:
            import dawdreamer as daw  # type: ignore
        except ImportError as e:
            raise RuntimeError(
                "IN_PROCESS mode requires dawdreamer built for a 32-bit Python."
            ) from e
        if self._inproc_plugin is None:
            engine = daw.RenderEngine(self.sr, 512)
            plugin = engine.make_plugin_processor("sq8l", str(self.plugin_path))
            self._inproc_plugin = (engine, plugin)
        engine, plugin = self._inproc_plugin
        for i, spec in enumerate(SQ8L_PARAMS):
            if spec.name in preset.get("panel", {}):
                plugin.set_parameter(i, float(preset["panel"][spec.name]))
        total_dur = max((n.start + n.dur) for n in notes) + 2.0
        total_samples = int(total_dur * self.sr)
        engine.set_data(np.zeros((2, total_samples), dtype=np.float32))
        plugin.clear_midi()
        for n in notes:
            plugin.add_midi_note(n.midi, int(n.velocity * 127), n.start, n.start + n.dur)
        engine.render(total_dur)
        audio = engine.get_audio()
        return audio.T.astype(np.float32)

    def _from_fxp(self, name: str, state: bytes, source_path: str) -> dict:
        return self._stub_unified(
            name=name, source_path=source_path, original_format="fxp",
            raw_state_b64=base64.b64encode(state).decode("ascii"),
        )

    def _from_syx(self, name: str, state: bytes, source_path: str) -> dict:
        return self._stub_unified(
            name=name, source_path=source_path, original_format="syx",
            raw_state_b64=base64.b64encode(state).decode("ascii"),
        )

    def _stub_unified(self, name: str, source_path: str, original_format: str, raw_state_b64: str) -> dict:
        return {
            "id": str(uuid.uuid4()),
            "name": name or "Untitled SQ8L Program",
            "source": {
                "engine": self.engine,
                "engine_version": self.engine_version,
                "tier": self.tier,
                "original_format": original_format,
                "original_path": source_path,
            },
            "panel": {"__raw_state_b64": raw_state_b64},
            "matrix": [],
            "normalized": {},
            "semantic": {
                "character": "unknown",
                "envelope": "unknown",
                "wave": "unknown",
                "era": "analog",
                "tags": [],
                "rule_trace": "pending render-and-analyze pass",
            },
            "embedding": None,
            "audio": None,
            "prompts": None,
            "provenance": {
                "created_by": "imported",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "derived_from": None,
                "license": "unknown",
                "notes": "imported from SQ8L source; normalized/semantic filled after render",
            },
        }

    def fill_from_audio(self, preset: dict, wav_path: Path) -> dict:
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
        preset["semantic"] = self._classify_from_normalized(preset["normalized"])
        preset["audio"] = {
            "reference_wav": str(wav_path),
            "reference_notes": [[48, 0.0, 1.0], [55, 1.0, 1.0], [60, 2.0, 1.5]],
            "duration_sec": len(mono) / self.sr,
            "sample_rate": self.sr,
            "peak_db": 20 * np.log10(max(np.abs(audio).max(), 1e-9)),
        }
        preset["provenance"]["created_by"] = "imported"
        preset["provenance"]["notes"] = "normalized/semantic recovered by audio analysis"
        return preset

    def _classify_from_normalized(self, n: dict) -> dict:
        cut = n.get("cutoff_hz", 2000)
        res = n.get("resonance_0_1", 0.2)
        a = n.get("attack_sec", 0.01)
        d = n.get("decay_sec", 0.2)
        s = n.get("sustain_0_1", 0.7)
        r = n.get("release_sec", 0.3)
        noise = n.get("noise_level_0_1", 0.0)
        lfo = n.get("lfo_rate_hz", 5.0)
        lw = n.get("lfo_wave", "sine")
        mw = n.get("mod_wheel_0_1", 0.0)
        waves = n.get("osc_waves", [])
        levels = n.get("osc_levels", [0.0, 0.0, 0.0])
        o1 = waves[0] if len(waves) > 0 else None
        o2 = waves[1] if len(waves) > 1 else None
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
        if res > 0.85:
            era = "acid analog"
        elif a > 0.5 or r > 1.0:
            era = "analog"
        else:
            era = "80s digital"
        return {
            "character": ch, "envelope": env, "wave": wave, "era": era,
            "tags": [],
            "rule_trace": f"from-audio: cutoff={cut:.0f} res={res:.2f} attack={a:.3f}",
        }
