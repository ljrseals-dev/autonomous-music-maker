"""cli/import_abandonware.py"""
from __future__ import annotations
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from adapters.base import Note
from adapters.tier_c.hg_fortune import HGFortuneAdapter
from adapters.tier_d.kevin_brown import KevinBrownAdapter

REFERENCE_NOTES = [Note(48, 0.0, 1.0), Note(55, 1.0, 1.0), Note(60, 2.0, 1.5)]

def slugify(s):
    return "".join(c if c.isalnum() or c in "-_" else "_" if c in " ." else "" for c in s.strip())[:96] or "untitled"

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--tier", required=True, choices=["C", "D"])
    ap.add_argument("--cache-dir", required=True, type=Path)
    ap.add_argument("--patches-dir", type=Path, default=None)
    ap.add_argument("--manifest-dir", type=Path, default=ROOT / "library/manifests")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if args.tier == "C":
        adapter = HGFortuneAdapter(args.source, cache_dir=args.cache_dir)
        tier_slug = "hg_fortune"
    else:
        adapter = KevinBrownAdapter(args.source, cache_dir=args.cache_dir)
        tier_slug = "kevin_brown"
    if args.patches_dir is None:
        args.patches_dir = ROOT / "library/patches" / tier_slug
    found = adapter.discover()
    print(f"discovered {len(found)} pairs")
    if args.dry_run:
        for e in found[:20]:
            print(" ", e["instrument"], e["fxp"].name)
        return 0
    args.patches_dir.mkdir(parents=True, exist_ok=True)
    imported = 0
    records = []
    for entry in found:
        stub = adapter.load_preset(entry["fxp"])
        adapter.save_preset(stub, args.patches_dir / slugify(entry["instrument"]) / f"{slugify(entry['fxp'].stem)}.json")
        records.append({"instrument": entry["instrument"], "preset": entry["fxp"].stem, "status": "stubbed"})
        imported += 1
        if args.limit and imported >= args.limit: break
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    args.manifest_dir.mkdir(parents=True, exist_ok=True)
    (args.manifest_dir / f"{tier_slug}_import_{ts}.json").write_text(json.dumps({"imported": imported, "records": records}, indent=2))
    print(f"imported/stubbed: {imported}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
