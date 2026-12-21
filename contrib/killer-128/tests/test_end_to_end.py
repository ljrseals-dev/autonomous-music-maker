"""tests/test_end_to_end.py - pipeline on six archetypes without external deps."""
from pathlib import Path
import json
import sys
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from semantic.embedder import Embedder, NullBackend
from semantic.mapping import SemanticMapping
from prompts.generator import generate_for_preset
from prompts.coherence import check_style, is_coherent
from prompts.feedback import FeedbackLoop, FileQueueSubmitter

ARCHETYPES = ["Killer_Bass", "Drift_Pad", "Novelty_Lead", "Noise_Perc", "Resonant_Drone", "Glitch"]


def _load_patch(name: str) -> dict:
    p = ROOT / "library/patches/killer" / f"{name}.json"
    if not p.exists():
        pytest.skip(f"{p} not present")
    return json.loads(p.read_text())


def test_null_embedder_is_deterministic(tmp_path):
    import wave
    wav = tmp_path / "a.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
        w.writeframes(b"\x00\x00" * 44100)
    e = Embedder(backend=NullBackend())
    a = e.embed_wav(wav)
    b = e.embed_wav(wav)
    assert np.allclose(a, b)
    assert a.dtype == np.float32


def test_prompt_generator_produces_both_services():
    for name in ARCHETYPES:
        p = _load_patch(name)
        prompts = generate_for_preset(p, seed=0)
        assert "suno" in prompts and "udio" in prompts
        assert prompts["suno"]["title"]
        assert prompts["suno"]["style"]
        assert prompts["udio"]["style"]


def test_coherence_flags_contradictions():
    assert is_coherent("synthwave, punchy, 120 BPM")
    bad = "ambient, aggressive, no drums, driving"
    assert not is_coherent(bad)
    assert check_style(bad)


def test_semantic_mapping_nn_fallback(tmp_path):
    X = np.random.default_rng(0).standard_normal((10, 8)).astype(np.float32)
    labels = {
        "character": ["bass", "pad", "lead", "pluck", "drone",
                      "glitch", "theremin", "perc", "ambient", "brass"],
        "envelope": ["plucky"] * 10,
        "wave": ["saw"] * 10,
        "era": ["analog"] * 10,
    }
    m = SemanticMapping(model_dir=tmp_path)
    stats = m.train(X, labels, epochs=5)
    assert "n_train" in stats or stats.get("backend") == "nn"
    pred = m.predict(X[0])
    assert pred["character"] in labels["character"]


def test_feedback_loop_logs_trials(tmp_path):
    import wave
    wav = tmp_path / "a.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
        t = np.linspace(0, 1, 44100, endpoint=False)
        pcm = (np.sin(2 * np.pi * 220 * t) * 0.5 * 32767).astype("<i2")
        w.writeframes(np.stack([pcm, pcm], axis=1).tobytes())
    embedder = Embedder(backend=NullBackend())
    submitter = FileQueueSubmitter(tmp_path / "queue")
    log = tmp_path / "feedback.jsonl"
    loop = FeedbackLoop(embedder, submitter, log)
    preset = {
        "id": "x", "name": "test",
        "audio": {"reference_wav": str(wav)},
        "semantic": {"character": "lead", "envelope": "sustained",
                     "wave": "saw", "era": "analog"},
    }
    prompt = {"title": "T", "style": "synthwave, warm, 120 BPM"}
    trial = loop.run_one(preset, prompt)
    assert trial.error in (None, "no audio returned")
    assert log.exists()
