"""cli/build_index.py - validate the library and build the query index.

    python -m cli.build_index              # build or rebuild
    python -m cli.build_index --check      # validate only, no writes
    python -m cli.build_index --stats      # print distribution tables

The index is a SQLite database with one row per UnifiedPreset. It is a *derived*
artifact: the JSON files under library/patches/ are the source of truth, and this
script can always rebuild the index from scratch.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

LIBRARY = ROOT / "library" / "patches"
INDEX_DB = ROOT / "library" / "index.sqlite"
INDEX_JSONL = ROOT / "library" / "index.jsonl"
SCHEMA_PATH = ROOT / "schema" / "unified_preset.schema.json"


def load_schema():
    try:
        import jsonschema
    except ImportError:
        print("jsonschema not installed; skipping validation", file=sys.stderr)
        return None
    return jsonschema.Draft202012Validator(json.loads(SCHEMA_PATH.read_text()))


def iter_patches() -> list[Path]:
    return sorted(p for p in LIBRARY.rglob("*.json") if p.is_file())


def validate_all(validator) -> tuple[list[dict], list[tuple[Path, str]]]:
    """Return (valid_presets, [(path, error), ...])."""
    valid: list[dict] = []
    errors: list[tuple[Path, str]] = []
    for path in iter_patches():
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError as e:
            errors.append((path, f"json: {e}"))
            continue
        if validator is not None:
            try:
                validator.validate(data)
            except Exception as e:
                errors.append((path, f"schema: {e.message if hasattr(e, 'message') else e}"))
                continue
        data["__path"] = str(path.relative_to(ROOT))
        valid.append(data)
    return valid, errors


def build_db(presets: list[dict]) -> None:
    if INDEX_DB.exists():
        INDEX_DB.unlink()
    con = sqlite3.connect(INDEX_DB)
    con.executescript("""
        CREATE TABLE patches (
            id            TEXT PRIMARY KEY,
            name          TEXT NOT NULL,
            engine        TEXT NOT NULL,
            tier          TEXT NOT NULL,
            character     TEXT,
            envelope      TEXT,
            wave          TEXT,
            era           TEXT,
            cutoff_hz     REAL,
            resonance     REAL,
            attack_sec    REAL,
            release_sec   REAL,
            reverb        REAL,
            noise_level   REAL,
            lfo_rate_hz   REAL,
            has_embedding INTEGER NOT NULL DEFAULT 0,
            has_audio     INTEGER NOT NULL DEFAULT 0,
            has_prompt    INTEGER NOT NULL DEFAULT 0,
            patch_path    TEXT NOT NULL,
            wav_path      TEXT,
            created_at    TEXT
        );
        CREATE INDEX idx_character ON patches(character);
        CREATE INDEX idx_engine    ON patches(engine);
        CREATE INDEX idx_cutoff    ON patches(cutoff_hz);
        CREATE INDEX idx_era       ON patches(era);
        CREATE INDEX idx_envelope  ON patches(envelope);
    """)
    rows = []
    for p in presets:
        n = p.get("normalized") or {}
        s = p.get("semantic") or {}
        a = p.get("audio") or {}
        rows.append((
            p["id"], p["name"],
            p["source"]["engine"], p["source"]["tier"],
            s.get("character"), s.get("envelope"), s.get("wave"), s.get("era"),
            n.get("cutoff_hz"), n.get("resonance_0_1"),
            n.get("attack_sec"), n.get("release_sec"),
            n.get("reverb_0_1"), n.get("noise_level_0_1"),
            n.get("lfo_rate_hz"),
            int(p.get("embedding") is not None),
            int(p.get("audio") is not None),
            int(p.get("prompts") is not None),
            p["__path"],
            a.get("reference_wav"),
            p["provenance"]["created_at"],
        ))
    con.executemany("""
        INSERT INTO patches VALUES (
            ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
        )
    """, rows)
    con.commit()
    con.close()


def write_jsonl(presets: list[dict]) -> None:
    with INDEX_JSONL.open("w") as f:
        for p in presets:
            row = {
                "id": p["id"],
                "name": p["name"],
                "engine": p["source"]["engine"],
                "tier": p["source"]["tier"],
                "character": (p.get("semantic") or {}).get("character"),
                "envelope": (p.get("semantic") or {}).get("envelope"),
                "wave": (p.get("semantic") or {}).get("wave"),
                "era": (p.get("semantic") or {}).get("era"),
                "cutoff_hz": (p.get("normalized") or {}).get("cutoff_hz"),
                "patch_path": p["__path"],
                "wav_path": (p.get("audio") or {}).get("reference_wav"),
            }
            f.write(json.dumps(row) + "\n")


def print_stats(presets: list[dict]) -> None:
    def dist(key_fn) -> Counter:
        return Counter(key_fn(p) for p in presets)

    print(f"total patches: {len(presets)}")
    print("\nby tier:")
    for k, v in dist(lambda p: p["source"]["tier"]).most_common():
        print(f"  {k}: {v}")
    print("\nby engine (top 15):")
    for k, v in dist(lambda p: p["source"]["engine"]).most_common(15):
        print(f"  {k:24} {v}")
    print("\nby character:")
    for k, v in dist(lambda p: (p.get("semantic") or {}).get("character", "?")).most_common():
        print(f"  {k:12} {v}")
    print("\nby envelope:")
    for k, v in dist(lambda p: (p.get("semantic") or {}).get("envelope", "?")).most_common():
        print(f"  {k:12} {v}")
    print("\nby era:")
    for k, v in dist(lambda p: (p.get("semantic") or {}).get("era", "?")).most_common():
        print(f"  {k:12} {v}")
    print("\ncoverage:")
    print(f"  with embedding: {sum(1 for p in presets if p.get('embedding'))}")
    print(f"  with audio:     {sum(1 for p in presets if p.get('audio'))}")
    print(f"  with prompts:   {sum(1 for p in presets if p.get('prompts'))}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="validate only; do not write the index")
    ap.add_argument("--stats", action="store_true",
                    help="print distribution tables")
    args = ap.parse_args(argv)

    validator = load_schema()
    valid, errors = validate_all(validator)

    print(f"scanned:  {len(valid) + len(errors)} files")
    print(f"valid:    {len(valid)}")
    print(f"invalid:  {len(errors)}")
    for path, err in errors[:20]:
        print(f"  {path.relative_to(ROOT)}  ->  {err}")
    if len(errors) > 20:
        print(f"  ... {len(errors) - 20} more")

    if args.check:
        return 0 if not errors else 1

    build_db(valid)
    write_jsonl(valid)
    print(f"\nwrote {INDEX_DB.relative_to(ROOT)}")
    print(f"wrote {INDEX_JSONL.relative_to(ROOT)}")

    if args.stats:
        print()
        print_stats(valid)

    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
