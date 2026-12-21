"""cli/generate_prompts.py"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prompts.generator import generate_for_preset
from prompts.coherence import check_style

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--patches-dir", type=Path, default=ROOT / "library/patches")
    ap.add_argument("--variants", type=int, default=1)
    ap.add_argument("--lyrics", action="store_true")
    ap.add_argument("--only-missing", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args(argv)
    written = skipped = 0
    for path in sorted(args.patches_dir.rglob("*.json")):
        preset = json.loads(path.read_text())
        if args.only_missing and preset.get("prompts"):
            skipped += 1; continue
        if not preset.get("semantic") or preset["semantic"].get("character") == "unknown":
            skipped += 1; continue
        prompts = generate_for_preset(preset, seed=0, lyrics=args.lyrics)
        for svc, p in prompts.items():
            if check_style(p.get("style", "")):
                pass  # flagged but still write
        preset["prompts"] = prompts
        path.write_text(json.dumps(preset, indent=2, ensure_ascii=False) + "\n")
        written += 1
        if args.limit and written >= args.limit: break
    print(f"written: {written} skipped: {skipped}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
