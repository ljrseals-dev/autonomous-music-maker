"""cli/embed_all.py"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from semantic.embedder import Embedder, CLAPBackend, RAVEBackend, NullBackend

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["clap", "rave", "null"], default=None)
    ap.add_argument("--model", type=Path, default=None)
    ap.add_argument("--patches-dir", type=Path, default=ROOT / "library/patches")
    ap.add_argument("--only-missing", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args(argv)
    backend = None
    if args.backend == "clap": backend = CLAPBackend()
    elif args.backend == "rave": backend = RAVEBackend(args.model)
    elif args.backend == "null": backend = NullBackend()
    embedder = Embedder(backend=backend)
    print(f"backend: {embedder.name} dim={embedder.dim}")
    ok = skip = fail = 0
    for path in sorted(args.patches_dir.rglob("*.json")):
        preset = json.loads(path.read_text())
        if args.only_missing and preset.get("embedding"):
            skip += 1; continue
        audio = preset.get("audio")
        if not audio or not audio.get("reference_wav"):
            skip += 1; continue
        wav = Path(audio["reference_wav"])
        if not wav.is_absolute(): wav = ROOT / wav
        if not wav.exists():
            fail += 1; continue
        try:
            vec = embedder.embed_wav(wav)
        except Exception as e:
            print(f"  fail {path.name}: {e}"); fail += 1; continue
        preset["embedding"] = {"model": embedder.name, "vector": [float(x) for x in vec.tolist()], "dim": int(len(vec))}
        path.write_text(json.dumps(preset, indent=2) + "\n")
        ok += 1
        if args.limit and ok >= args.limit: break
    print(f"embedded: {ok} skipped: {skip} failed: {fail}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
