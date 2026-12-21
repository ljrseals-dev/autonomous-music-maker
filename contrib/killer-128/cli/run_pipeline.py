"""cli/run_pipeline.py - end-to-end orchestrator."""
from __future__ import annotations
import argparse, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def run(cmd):
    print(f"\n$ {' '.join(cmd)}")
    return subprocess.call(cmd, cwd=str(ROOT))

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True,
                    choices=["import", "index", "embed", "train", "prompt", "score", "all"])
    ap.add_argument("--tier", choices=["A", "B", "C", "D", "E"], default="E")
    ap.add_argument("--source", type=Path, default=None)
    ap.add_argument("--backend", choices=["clap", "rave", "null"], default="null")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args(argv)
    py = sys.executable
    if args.stage in ("all", "index"):
        if run([py, "-m", "cli.build_index", "--stats"]) != 0 and args.stage != "all":
            return 1
    if args.stage in ("all", "embed"):
        if run([py, "-m", "cli.embed_all", "--backend", args.backend, "--only-missing"]) != 0 and args.stage != "all":
            return 1
    if args.stage in ("all", "train"):
        if run([py, "-m", "cli.train_mapping", "--min-patches", "1"]) != 0 and args.stage != "all":
            return 1
    if args.stage in ("all", "prompt"):
        if run([py, "-m", "cli.generate_prompts"]) != 0 and args.stage != "all":
            return 1
    if args.stage == "score":
        return run([py, "-m", "cli.score_prompts"] + (["--limit", str(args.limit)] if args.limit else []))
    if args.stage == "import":
        if args.tier == "E":
            return run([py, "-m", "cli.convert_archetypes"])
        print("import for tier", args.tier, "requires --source")
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
