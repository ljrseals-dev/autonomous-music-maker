"""cli/import_surge_bank.py - bulk import of Surge XT presets.

Usage:

    python -m cli.import_surge_bank \
        --source ~/surge_xt_factory \
        --plugin /usr/lib/vst3/Surge\ XT.vst3 \
        --limit 500
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.tier_a.surge_xt import SurgeXTAdapter  # noqa: E402
from adapters.base import Note  # noqa: E402

REFERENCE_NOTES = [Note(48, 0.0, 1.0), Note(55, 1.0, 1.0), Note(60, 2.0, 1.5)]


def slugify(s: str) -> str:
    out = []
    for c in s.strip():
        if c.isalnum() or c in "-_":
            out.append(c)
        elif c in " .":
            out.append("_")
    return ("".join(out).strip("_") or "untitled")[:96]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--plugin", type=Path, default=None)
    ap.add_argument("--patches-dir", type=Path, default=ROOT / "library/patches/surge_xt")
    ap.add_argument("--audio-dir", type=Path, default=ROOT / "library/audio/surge_xt")
    ap.add_argument("--manifest-dir", type=Path, default=ROOT / "library/manifests")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    if not args.source.is_dir():
        print(f"source not a directory: {args.source}", file=sys.stderr)
        return 2

    preset_files = sorted(p for p in args.source.rglob("*.fxp"))
    print(f"found {len(preset_files)} .fxp files under {args.source}")

    adapter = SurgeXTAdapter(plugin_path=args.plugin)
    print(f"plugin path: {adapter.plugin_path}  (exists={adapter.plugin_path.exists()})")

    args.patches_dir.mkdir(parents=True, exist_ok=True)
    args.audio_dir.mkdir(parents=True, exist_ok=True)

    records: list[dict] = []
    imported = 0

    for path in preset_files:
        bank = slugify(path.parent.name)
        slug = slugify(path.stem)
        patch_path = args.patches_dir / bank / f"{slug}.json"
        wav_path = args.audio_dir / bank / f"{slug}.wav"

        record = {
            "source": str(path),
            "patch_path": str(patch_path.relative_to(ROOT)),
            "wav_path": str(wav_path.relative_to(ROOT)),
            "status": "skipped",
        }

        if args.dry_run:
            record["status"] = "dry_run"
            records.append(record)
            continue

        try:
            stub = adapter.load_preset(path)
        except Exception as e:
            record["status"] = f"load_failed: {type(e).__name__}: {e}"
            records.append(record)
            continue

        # render (may fail if plugin is missing — record and continue)
        try:
            if adapter.plugin_path.exists():
                audio = adapter.render(stub, REFERENCE_NOTES)
                _save_wav(wav_path, audio, adapter.sr)
            else:
                record["status"] = "plugin_missing"
                adapter.save_preset(stub, patch_path)
                records.append(record)
                continue
        except Exception as e:
            record["status"] = f"render_failed: {type(e).__name__}: {e}"
            records.append(record)
            continue

        try:
            adapter.fill_from_audio(stub, wav_path)
        except Exception as e:
            record["status"] = f"analyze_failed: {type(e).__name__}: {e}"
            records.append(record)
            continue

        adapter.save_preset(stub, patch_path)
        record["status"] = "imported"
        record["character"] = stub["semantic"]["character"]
        record["envelope"] = stub["semantic"]["envelope"]
        records.append(record)

        imported += 1
        if args.limit and imported >= args.limit:
            print(f"\nlimit reached: {args.limit}")
            break

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    manifest = args.manifest_dir / f"surge_import_{ts}.json"
    args.manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({
        "timestamp": ts,
        "source": str(args.source),
        "total": len(records),
        "imported": imported,
        "records": records,
    }, indent=2))
    print(f"\nimported: {imported}")
    print(f"manifest: {manifest.relative_to(ROOT)}")
    return 0


def _save_wav(path: Path, audio, sr: int) -> None:
    import wave
    import numpy as np
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm.tobytes())


if __name__ == "__main__":
    raise SystemExit(main())
