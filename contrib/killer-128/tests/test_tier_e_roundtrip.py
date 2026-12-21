"""tests/test_tier_e_roundtrip.py"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.tier_e.killer_synth import KillerAdapter
from adapters.base import Note


def test_roundtrip_preserves_panel_and_matrix():
    a = KillerAdapter()
    unified = a.load_preset(ROOT / "library/patches/killer/Killer_Bass.json")
    native = a._unified_to_native(unified)
    again = a._native_to_unified(native, original_path=unified["source"]["original_path"])
    assert again["panel"] == unified["panel"]
    assert again["matrix"] == unified["matrix"]
    # normalized is derived from full_panel; allow float equality
    for k in ("cutoff_hz", "attack_sec", "resonance_0_1"):
        assert abs(again["normalized"][k] - unified["normalized"][k]) < 1e-9
    assert again["semantic"]["character"] == unified["semantic"]["character"]


def test_all_six_classify_expected():
    a = KillerAdapter()
    expected = {
        "Killer_Bass": "bass",
        "Drift_Pad": "pad",
        "Novelty_Lead": "theremin",
        "Noise_Perc": "perc",
        "Resonant_Drone": "drone",
        "Glitch": "glitch",
    }
    for slug, ch in expected.items():
        u = a.load_preset(ROOT / "library/patches/killer" / f"{slug}.json")
        assert u["semantic"]["character"] == ch, (slug, u["semantic"]["character"])


def test_render_produces_audio():
    a = KillerAdapter()
    unified = a.load_preset(ROOT / "library/patches/killer/Killer_Bass.json")
    audio = a.render(unified, [Note(48, 0.0, 0.5), Note(55, 0.5, 0.5)])
    assert audio is not None
    assert hasattr(audio, "shape")
    assert audio.size > 0
