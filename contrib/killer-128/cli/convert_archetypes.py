"""cli/convert_archetypes.py

Read the six native Killer presets, convert each to UnifiedPreset via the Tier E
adapter, and write them to library/patches/killer/.

    cd killer-128 && python -m cli.convert_archetypes
"""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.tier_e.killer_synth import KillerAdapter  # noqa: E402
from killer_presets import PRESETS  # noqa: E402

OUT = ROOT / "library" / "patches" / "killer"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    adapter = KillerAdapter()
    written = 0
    for name, native in PRESETS.items():
        unified = adapter._native_to_unified(
            native,
            original_path=f"killer_presets.py::{name}",
        )
        slug = name.replace(" ", "_")
        adapter.save_preset(unified, OUT / f"{slug}.json")
        written += 1
        print(
            f"{name:20}  ->  {unified['semantic']['character']:10}  "
            f"({unified['semantic']['envelope']}, {unified['semantic']['wave']}, "
            f"{unified['semantic']['era']})"
        )
    print(f"\n{written} archetypes written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
