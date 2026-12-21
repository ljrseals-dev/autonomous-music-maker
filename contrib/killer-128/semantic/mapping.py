"""semantic/mapping.py - the learned embedding -> semantic mapping."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import numpy as np

CHARACTER_CLASSES = [
    "bass", "lead", "pad", "pluck", "keys", "arp", "drone", "ambient",
    "brass", "strings", "organ", "bell", "perc", "fx", "noise",
    "acid", "glitch", "theremin", "formant", "sub",
    "hoover", "vocal", "stab", "riser", "impact",
]
ENVELOPE_CLASSES = [
    "padded", "percussive", "plucky", "droning", "stabbing",
    "sustained", "evolving", "gated", "swelling",
]
WAVE_CLASSES = [
    "sine", "tri", "saw", "square", "pulse", "noise",
    "wavetable", "fm", "pm", "additive", "sample", "other",
]
ERA_CLASSES = [
    "analog", "lo-fi analog", "acid analog", "digital",
    "FM digital", "wavetable", "modern", "vintage",
    "80s digital", "70s modular", "cinematic",
]


class SemanticMapping:
    def __init__(self, model_dir: Path | None = None):
        self.model_dir = Path(model_dir) if model_dir else Path("semantic/model")
        self._torch_model = None
        self._nn_index: np.ndarray | None = None
        self._nn_labels: dict[str, list[str]] = {}

    def train(self, embeddings: np.ndarray, labels: dict[str, list[str]],
              epochs: int = 50, lr: float = 1e-3) -> dict:
        try:
            import torch
            import torch.nn as nn
        except ImportError:
            return self._train_nn_fallback(embeddings, labels)

        torch.manual_seed(0)
        N, D = embeddings.shape
        X = torch.from_numpy(embeddings).float()

        class MLP(nn.Module):
            def __init__(self, d_in, heads):
                super().__init__()
                self.trunk = nn.Sequential(
                    nn.Linear(d_in, 256), nn.ReLU(),
                    nn.Linear(256, 128), nn.ReLU(),
                )
                self.heads = nn.ModuleDict({
                    name: nn.Linear(128, len(classes))
                    for name, classes in heads.items()
                })

            def forward(self, x):
                h = self.trunk(x)
                return {k: v(h) for k, v in self.heads.items()}

        heads = {
            "character": CHARACTER_CLASSES,
            "envelope": ENVELOPE_CLASSES,
            "wave": WAVE_CLASSES,
            "era": ERA_CLASSES,
        }
        model = MLP(D, heads)
        targets = {}
        for name, classes in heads.items():
            idx_map = {c: i for i, c in enumerate(classes)}
            targets[name] = torch.tensor(
                [idx_map.get(l, -1) for l in labels[name]], dtype=torch.long
            )
        opt = torch.optim.Adam(model.parameters(), lr=lr)
        loss_fn = nn.CrossEntropyLoss(ignore_index=-1)
        history = []
        for epoch in range(epochs):
            opt.zero_grad()
            out = model(X)
            loss = sum(loss_fn(out[name], targets[name]) for name in heads)
            loss.backward()
            opt.step()
            history.append(float(loss))
        self.model_dir.mkdir(parents=True, exist_ok=True)
        torch.save({"state_dict": model.state_dict(), "dim": D},
                   self.model_dir / "mapping.pt")
        self._torch_model = model
        return {
            "epochs": epochs,
            "final_loss": history[-1],
            "initial_loss": history[0],
            "n_train": int(N),
        }

    def _train_nn_fallback(self, embeddings: np.ndarray,
                           labels: dict[str, list[str]]) -> dict:
        self._nn_index = embeddings.astype(np.float32)
        self._nn_labels = labels
        self.model_dir.mkdir(parents=True, exist_ok=True)
        np.save(self.model_dir / "nn_index.npy", self._nn_index)
        (self.model_dir / "nn_labels.json").write_text(json.dumps(labels))
        return {"backend": "nn", "n_train": int(len(embeddings))}

    def predict(self, embedding: np.ndarray) -> dict[str, str]:
        if self._torch_model is not None:
            return self._predict_torch(embedding)
        if self._nn_index is not None:
            return self._predict_nn(embedding)
        if (self.model_dir / "mapping.pt").exists():
            return self._load_and_predict_torch(embedding)
        if (self.model_dir / "nn_index.npy").exists():
            self._nn_index = np.load(self.model_dir / "nn_index.npy")
            self._nn_labels = json.loads((self.model_dir / "nn_labels.json").read_text())
            return self._predict_nn(embedding)
        raise RuntimeError("SemanticMapping has no trained model and no NN index")

    def _predict_torch(self, embedding: np.ndarray) -> dict[str, str]:
        import torch
        with torch.no_grad():
            x = torch.from_numpy(embedding).float().reshape(1, -1)
            out = self._torch_model(x)
        heads = {
            "character": CHARACTER_CLASSES,
            "envelope": ENVELOPE_CLASSES,
            "wave": WAVE_CLASSES,
            "era": ERA_CLASSES,
        }
        return {
            name: heads[name][int(out[name].argmax(dim=1).item())]
            for name in heads
        }

    def _load_and_predict_torch(self, embedding: np.ndarray) -> dict[str, str]:
        try:
            import torch
            import torch.nn as nn
        except ImportError:
            raise RuntimeError("model.pt exists but torch is not installed")
        payload = torch.load(self.model_dir / "mapping.pt")
        D = payload["dim"]

        class MLP(nn.Module):
            def __init__(self, d_in, heads):
                super().__init__()
                self.trunk = nn.Sequential(
                    nn.Linear(d_in, 256), nn.ReLU(),
                    nn.Linear(256, 128), nn.ReLU(),
                )
                self.heads = nn.ModuleDict({
                    name: nn.Linear(128, len(classes))
                    for name, classes in heads.items()
                })

            def forward(self, x):
                h = self.trunk(x)
                return {k: v(h) for k, v in self.heads.items()}

        heads = {
            "character": CHARACTER_CLASSES,
            "envelope": ENVELOPE_CLASSES,
            "wave": WAVE_CLASSES,
            "era": ERA_CLASSES,
        }
        model = MLP(D, heads)
        model.load_state_dict(payload["state_dict"])
        model.eval()
        self._torch_model = model
        return self._predict_torch(embedding)

    def _predict_nn(self, embedding: np.ndarray) -> dict[str, str]:
        d = np.linalg.norm(self._nn_index - embedding[None, :], axis=1)
        i = int(np.argmin(d))
        return {k: self._nn_labels[k][i] for k in self._nn_labels}


def measure_agreement(rule_labels: Iterable[str],
                      model_labels: Iterable[str]) -> dict:
    rule = list(rule_labels)
    model = list(model_labels)
    assert len(rule) == len(model)
    if not rule:
        return {"n": 0, "agreement": 0.0}
    agree = sum(1 for a, b in zip(rule, model) if a == b)
    return {"n": len(rule), "agreement": agree / len(rule), "agree": agree}
