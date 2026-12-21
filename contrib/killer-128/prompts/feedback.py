"""prompts/feedback.py - the closed loop."""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Protocol

import numpy as np

from semantic.embedder import Embedder


class Submitter(Protocol):
    name: str

    def submit(self, prompt: dict, reference_wav: Path | None) -> Path | None: ...


class FileQueueSubmitter:
    name = "file_queue"

    def __init__(self, queue_dir: Path):
        self.queue_dir = Path(queue_dir)
        (self.queue_dir / "prompts").mkdir(parents=True, exist_ok=True)
        (self.queue_dir / "audio").mkdir(parents=True, exist_ok=True)

    def submit(self, prompt: dict, reference_wav: Path | None) -> Path | None:
        slug = prompt["title"].replace(" ", "_").replace("#", "")
        (self.queue_dir / "prompts" / f"{slug}.json").write_text(
            json.dumps(prompt, indent=2)
        )
        audio_path = self.queue_dir / "audio" / f"{slug}.wav"
        return audio_path if audio_path.exists() else None


@dataclass
class Trial:
    patch_id: str
    patch_name: str
    service: str
    prompt_title: str
    prompt_style: str
    source_wav: str
    generated_wav: str | None
    score: float | None
    error: str | None = None


class FeedbackLoop:
    def __init__(self, embedder: Embedder, submitter: Submitter, log_path: Path):
        self.embedder = embedder
        self.submitter = submitter
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.trials: list[Trial] = []

    def run_one(self, preset: dict, prompt: dict) -> Trial:
        source_wav = preset.get("audio", {}).get("reference_wav")
        source_path = Path(source_wav) if source_wav else None
        trial = Trial(
            patch_id=preset["id"],
            patch_name=preset["name"],
            service=self.submitter.name,
            prompt_title=prompt.get("title", ""),
            prompt_style=prompt.get("style", ""),
            source_wav=str(source_path) if source_path else "",
            generated_wav=None,
            score=None,
        )
        try:
            result = self.submitter.submit(prompt, source_path)
        except Exception as e:
            trial.error = f"submit: {type(e).__name__}: {e}"
            self._log(trial)
            return trial
        if result is None:
            trial.error = "no audio returned"
            self._log(trial)
            return trial
        trial.generated_wav = str(result)
        try:
            if source_path and source_path.exists():
                a = self.embedder.embed_wav(source_path)
                b = self.embedder.embed_wav(result)
                trial.score = _cosine(a, b)
            else:
                trial.error = "no source wav"
        except Exception as e:
            trial.error = f"embed: {type(e).__name__}: {e}"
        self._log(trial)
        return trial

    def run_batch(self, patches: list[dict], prompt_map: dict[str, dict],
                  limit: int | None = None) -> list[Trial]:
        results: list[Trial] = []
        for preset in patches:
            prompt = prompt_map.get(preset["id"])
            if prompt is None:
                continue
            results.append(self.run_one(preset, prompt))
            if limit and len(results) >= limit:
                break
        return results

    def _log(self, trial: Trial) -> None:
        self.trials.append(trial)
        with self.log_path.open("a") as f:
            f.write(json.dumps(asdict(trial)) + "\n")

    def best_prompt(self, patch_id: str) -> dict | None:
        scored = [t for t in self.trials if t.patch_id == patch_id and t.score is not None]
        if not scored:
            return None
        best = max(scored, key=lambda t: t.score)  # type: ignore
        return {"title": best.prompt_title, "style": best.prompt_style, "score": best.score}


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na = np.linalg.norm(a)
    nb = np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))
