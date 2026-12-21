"""cli/train_mapping.py"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from semantic.mapping import SemanticMapping

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--patches-dir", type=Path, default=ROOT / "library/patches")
    ap.add_argument("--model-dir", type=Path, default=ROOT / "semantic/model")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--min-patches", type=int, default=1)
    args = ap.parse_args(argv)
    embeddings, labels = [], {"character": [], "envelope": [], "wave": [], "era": []}
    for path in sorted(args.patches_dir.rglob("*.json")):
        p = json.loads(path.read_text())
        emb, sem = p.get("embedding"), p.get("semantic")
        if not emb or not emb.get("vector") or not sem: continue
        embeddings.append(emb["vector"])
        for k in labels: labels[k].append(sem.get(k, "lead"))
    if len(embeddings) < args.min_patches:
        print(f"only {len(embeddings)} patches; need {args.min_patches}", file=sys.stderr)
        return 1
    X = np.asarray(embeddings, dtype=np.float32)
    mapping = SemanticMapping(model_dir=args.model_dir)
    stats = mapping.train(X, labels, epochs=args.epochs)
    print(f"training stats: {stats}")
    agree = {k: 0 for k in labels}
    for i, vec in enumerate(X):
        pred = mapping.predict(vec)
        for k in labels:
            if pred[k] == labels[k][i]: agree[k] += 1
    for k in labels:
        print(f"  {k:12} {agree[k]}/{len(X)} ({agree[k]/len(X):.1%})")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
