"""tests/test_sq8l_adapter.py"""
from pathlib import Path
import struct
import sys
import tempfile

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.tier_b.sq8l import (  # noqa: E402
    SQ8LAdapter, RenderMode, _read_fxp, _write_fxp, _read_syx_bank,
)
from adapters.base import Note  # noqa: E402


def _make_minimal_fxp(path: Path, name: str = "Test") -> None:
    name_b = name.encode("ascii")[:28].ljust(28, b"\x00")
    header = (
        b"CcnK"
        + struct.pack("<I", 0)
        + struct.pack("<I", 0x4B4E6343)
        + struct.pack("<I", 1)
        + struct.pack("<I", 0)
        + struct.pack("<I", 1)
        + struct.pack("<I", 0)
        + name_b
        + struct.pack("<I", 0)
    )
    blob = header[:4] + struct.pack("<I", len(header)) + header[8:]
    path.write_bytes(blob)


def _make_minimal_syx(path: Path, n_programs: int = 3) -> None:
    out = b""
    for i in range(n_programs):
        payload = bytes([0xF0, 0x0F, 0x03, i]) + b"\x00" * 20 + bytes([0xF7])
        out += payload
    path.write_bytes(out)


def test_fxp_roundtrip_preserves_name():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "test.fxp"
        _make_minimal_fxp(p, "MyPatch")
        name, state = _read_fxp(p)
        assert name == "MyPatch"
        assert state == b""


def test_syx_extracts_all_programs():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "test.syx"
        _make_minimal_syx(p, 5)
        programs = _read_syx_bank(p)
        assert len(programs) == 5


def test_load_fxp_produces_stub():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "test.fxp"
        _make_minimal_fxp(p, "Stubbed")
        a = SQ8LAdapter()
        unified = a.load_preset(p)
        assert unified["source"]["engine"] == "sq8l"
        assert unified["source"]["tier"] == "B"
        assert unified["source"]["original_format"] == "fxp"
        assert unified["normalized"] == {}
        assert unified["semantic"]["character"] == "unknown"
        assert "__raw_state_b64" in unified["panel"]


def test_load_syx_bank():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "cart.syx"
        _make_minimal_syx(p, 4)
        a = SQ8LAdapter()
        stubs = a.load_syx_bank(p)
        assert len(stubs) == 4
        assert all(s["source"]["original_format"] == "syx" for s in stubs)


def test_cached_sample_mode_requires_wav():
    a = SQ8LAdapter(render_mode=RenderMode.CACHED_SAMPLE)
    preset = {"id": "x", "audio": None}
    with pytest.raises(RuntimeError, match="requires audio.reference_wav"):
        a.render(preset, [Note(60, 0.0, 1.0)])


def test_fill_from_audio_produces_normalized_and_semantic():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        wav = tmp / "test.wav"
        import wave
        sr = 44100
        t = np.linspace(0, 1.0, sr, endpoint=False)
        env = np.exp(-3 * t)
        mono = (0.5 * (2 * (t * 220 % 1.0) - 1) * env).astype(np.float32)
        pcm = (np.clip(mono, -1, 1) * 32767).astype("<i2")
        stereo = np.stack([pcm, pcm], axis=1).tobytes()
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(stereo)
        a = SQ8LAdapter()
        stub = a._stub_unified("test", "test.syx", "syx", "")
        a.fill_from_audio(stub, wav)
        assert stub["normalized"]["cutoff_hz"] > 0
        assert stub["normalized"]["attack_sec"] > 0
        assert stub["semantic"]["character"] != "unknown"
        assert stub["audio"] is not None
        assert stub["audio"]["sample_rate"] == sr


def test_write_fxp_roundtrips_raw_state():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "out.fxp"
        import base64
        raw = b"\xde\xad\xbe\xef" * 8
        preset = {
            "name": "RoundTrip",
            "panel": {"__raw_state_b64": base64.b64encode(raw).decode("ascii")},
        }
        _write_fxp(p, preset)
        name, state = _read_fxp(p)
        assert name == "RoundTrip"
        assert state == raw
