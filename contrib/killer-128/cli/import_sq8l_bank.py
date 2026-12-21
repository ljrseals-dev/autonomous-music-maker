"""cli/import_sq8l_bank.py - bulk import of the Don Solaris SQ-80 cartridges.

    python -m cli.import_sq8l_bank --source ~/sq8l_banks/don_solaris --mode cached_sample
    python -m cli.import_sq8l_bank --source ~/banks --mode headless_host --plugin /path/to/sq8l.dll --host carla-single
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.tier_b.sq8l import SQ8LAdapter, RenderMode, _read_syx_bank  # noqa: E402
from adapters.base import Note  # noqa: E402

REFERENCE_NOTES = [Note(48, 0.0, 1.0), Note(55, 1.0, 1.0), Note(60, 2.0, 1.5)]


def find_cartridges(source: Path) -> list[Path]:
    return sorted(p for p in source.rglob("*.syx") if p.is_file())


def slugify(s: str) -> str:
    out = []
    for c in s.strip():
        if c.isalnum() or c in "-_":
            out.append(c)
        elif c in " .":
            out.append("_")
    return ("".join(out).strip("_") or "untitled")[:96]


def _save_wav(path: Path, audio, sr: int) -> None:
    import wave
    import numpy as np
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def import_one(adapter, syx_path, bank_name, out_patches, out_audio, dry_run):
    programs = _read_syx_bank(syx_path)
    results = []
    for idx, (prog_name, prog_bytes) in enumerate(programs):
        slug = f"{idx:03d}_{slugify(prog_name)}"
        patch_path = out_patches / bank_name / f"{slug}.json"
        wav_path = out_audio / bank_name / f"{slug}.wav"
        record = {
            "bank": bank_name,
            "cartridge": str(syx_path),
            "program_index": idx,
            "program_name": prog_name,
            "patch_path": str(patch_path.relative_to(ROOT)),
            "wav_path": str(wav_path.relative_to(ROOT)),
            "status": "skipped",
        }
        if dry_run:
            record["status"] = "dry_run"
            results.append(record)
            continue
        stub = adapter._from_syx(prog_name, prog_bytes, source_path=str(syx_path))
        try:
            if adapter.render_mode is RenderMode.CACHED_SAMPLE:
                if not wav_path.exists():
                    record["status"] = "cached_wav_missing"
                    results.append(record)
                    continue
            else:
                audio = adapter.render(stub, REFERENCE_NOTES)
                _save_wav(wav_path, audio, adapter.sr)
        except Exception as e:
            record["status"] = f"render_failed: {type(e).__name__}: {e}"
            results.append(record)
            continue
        try:
            adapter.fill_from_audio(stub, wav_path)
            record["status"] = "imported"
            record["character"] = stub["semantic"]["character"]
            record["envelope"] = stub["semantic"]["envelope"]
            record["wave"] = stub["semantic"]["wave"]
            record["era"] = stub["semantic"]["era"]
        except Exception as e:
            record["status"] = f"analyze_failed: {type(e).__name__}: {e}"
            results.append(record)
            continue
        adapter.save_preset(stub, patch_path)
        results.append(record)
    return results


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--mode", default="cached_sample", choices=[m.value for m in RenderMode])
    ap.add_argument("--plugin", type=Path, default=None)
    ap.add_argument("--host", type=str, default=None)
    ap.add_argument("--cache-dir", type=Path, default=ROOT / "library/audio/sq8l")
    ap.add_argument("--patches-dir", type=Path, default=ROOT / "library/patches/sq8l")
    ap.add_argument("--manifest-dir", type=Path, default=ROOT / "library/manifests")
    ap.add_argument("--index", type=Path, default=ROOT / "library/index.jsonl")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    if not args.source.is_dir():
        print(f"source not a directory: {args.source}", file=sys.stderr)
        return 2
    cartridges = find_cartridges(args.source)
    if not cartridges:
        print(f"no .syx cartridges found under {args.source}", file=sys.stderr)
        return 2
    print(f"found {len(cartridges)} cartridges under {args.source}")

    adapter = SQ8LAdapter(
        render_mode=RenderMode(args.mode),
        plugin_path=args.plugin,
        host_binary=args.host,
        cache_dir=args.cache_dir,
    )
    args.patches_dir.mkdir(parents=True, exist_ok=True)
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    args.manifest_dir.mkdir(parents=True, exist_ok=True)

    all_records = []
    total = 0
    for syx in cartridges:
        bank_name = slugify(syx.stem)
        print(f"\n--- {bank_name} ---")
        records = import_one(
            adapter, syx, bank_name, args.patches_dir, args.cache_dir, dry_run=args.dry_run
        )
        for r in records:
            print(f"  [{r['status']:20}] {r['program_name']:24}")
            total += 1
            if args.limit and total >= args.limit:
                break
        all_records.extend(records)
        if args.limit and total >= args.limit:
            break

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    manifest_path = args.manifest_dir / f"sq8l_import_{ts}.json"
    manifest = {
        "timestamp": ts,
        "source": str(args.source),
        "mode": args.mode,
        "total_programs": total,
        "imported": sum(1 for r in all_records if r["status"] == "imported"),
        "records": all_records,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"\nmanifest: {manifest_path.relative_to(ROOT)}")
    if not args.dry_run:
        with args.index.open("a") as f:
            for r in all_records:
                if r["status"] == "imported":
                    f.write(json.dumps({
                        "bank": r["bank"],
                        "program_name": r["program_name"],
                        "patch_path": r["patch_path"],
                        "character": r.get("character"),
                    }) + "\n")
    print(f"summary: {manifest['imported']} imported")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
