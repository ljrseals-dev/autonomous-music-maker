# killer-128

Unified environment for 128 synthesizer engines → 4000+ presets through one JSON schema,
one render pipeline, one embedding space, and one prompt generator.

## Phases 1–7 complete

| Phase | Deliverable | State |
|-------|-------------|-------|
| 1 | Schemas, base, Tier E, six archetypes | done |
| 2 | SQ8L (3 render modes), importer, index | done |
| 3 | VST3 host, Surge XT, bank importer | done |
| 4 | CLAP/RAVE/Null embedder, embed_all | done |
| 5 | Semantic mapping, prompt generator, coherence | done |
| 6 | Feedback loop, file-queue submitter | done |
| 7 | HG Fortune, Kevin Brown, run_pipeline | done |

## Setup

```bash
pip install numpy scipy
# optional: dawdreamer, laion-clap, torch, jsonschema
```

## Use

```bash
python -m cli.convert_archetypes
python -m cli.build_index --stats
python -m cli.embed_all --backend null
python -m cli.train_mapping --min-patches 1
python -m cli.generate_prompts
python -m cli.score_prompts --limit 20
python -m cli.run_pipeline --stage all --tier E --backend null
```

## Honest limits

- Tier A/B/C/D live render needs host/plugin; cache-first is the portable path
- NullBackend embeddings are deterministic placeholders (no timbre)
- Full corpus (~2000–4000) requires pointing importers at real banks

## One sentence

Six-layer, engine-agnostic environment: 128 systems, 4000+ patches, one schema,
one render pipeline, one embedding space, one prompt generator — for humans and AI agents.
