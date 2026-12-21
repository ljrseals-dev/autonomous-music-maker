"""cli/score_prompts.py"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from semantic.embedder import Embedder
from prompts.feedback import FeedbackLoop, FileQueueSubmitter

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--patches-dir", type=Path, default=ROOT / "library/patches")
    ap.add_argument("--queue-dir", type=Path, default=ROOT / "out/queue")
    ap.add_argument("--log", type=Path, default=ROOT / "out/feedback.jsonl")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--service", choices=["suno", "udio"], default="suno")
    args = ap.parse_args(argv)
    loop = FeedbackLoop(Embedder(), FileQueueSubmitter(args.queue_dir), args.log)
    submitted = scored = 0
    for path in sorted(args.patches_dir.rglob("*.json")):
        preset = json.loads(path.read_text())
        prompts = preset.get("prompts")
        if not prompts or args.service not in prompts: continue
        trial = loop.run_one(preset, prompts[args.service])
        submitted += 1
        if trial.score is not None: scored += 1
        print(f"  {preset['name'][:32]:32} score={trial.score if trial.score is not None else 'pending'}")
        if args.limit and submitted >= args.limit: break
    print(f"submitted: {submitted} scored: {scored}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
