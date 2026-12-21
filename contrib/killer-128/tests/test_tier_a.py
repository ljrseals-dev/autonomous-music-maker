"""tests/test_tier_a.py - adapter contracts for Tier A engines."""
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.tier_a.surge_xt import SurgeXTAdapter, SURGE_MAP, SURGE_OSC_TO_WAVE  # noqa: E402


def test_surge_adapter_has_static_specs_when_plugin_absent(tmp_path):
    """enumerate_parameters() must not raise if the plugin is missing."""
    a = SurgeXTAdapter(plugin_path=tmp_path / "nonexistent.vst3")
    specs = a.enumerate_parameters()
    # falls back to the static map
    assert len(specs) > 0
    assert all(s.name in SURGE_MAP for s in specs)
    assert all(s.normalized_key in SURGE_MAP.values() for s in specs)


def test_surge_osc_type_map_covers_16_slots():
    assert set(SURGE_OSC_TO_WAVE.keys()) == set(range(16))


def test_surge_load_preset_returns_unified_shape(tmp_path):
    fake = tmp_path / "Fake.fxp"
    fake.write_bytes(b"")  # presence is enough for the stub path
    a = SurgeXTAdapter(plugin_path=tmp_path / "nonexistent.vst3")
    unified = a.load_preset(fake)
    assert unified["source"]["engine"] == "surge_xt"
    assert unified["source"]["tier"] == "A"
    assert unified["source"]["original_format"] == "fxp"
    assert "semantic" in unified and "character" in unified["semantic"]


def test_surge_render_requires_source_path(tmp_path):
    a = SurgeXTAdapter(plugin_path=tmp_path / "nonexistent.vst3")
    preset = {"id": "x", "panel": {}}
    with pytest.raises(RuntimeError, match="__source_path"):
        a.render(preset, [])


def test_surge_classify_matches_tier_b_chain():
    """The two adapters must classify identical normalized blocks identically."""
    from adapters.tier_b.sq8l import SQ8LAdapter
    n = {
        "cutoff_hz": 400.0, "resonance_0_1": 0.9,
        "attack_sec": 0.01, "decay_sec": 0.2,
        "sustain_0_1": 0.2, "release_sec": 0.3,
        "osc_waves": ["saw", "saw"], "osc_levels": [1.0, 0.5, 0.0],
        "osc_detune_semitones": [0.0],
        "noise_level_0_1": 0.0, "lfo_rate_hz": 5.0, "lfo_wave": "sine",
        "mod_wheel_0_1": 0.0, "filter_mode": "lp",
    }
    a = SurgeXTAdapter(plugin_path=Path("/nonexistent"))
    b = SQ8LAdapter()
    assert a._classify_from_normalized(n) == b._classify_from_normalized(n)
