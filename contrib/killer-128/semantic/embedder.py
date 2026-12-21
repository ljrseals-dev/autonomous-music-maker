"""semantic/embedder.py - the audio renormalization step."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np


class EmbedderBackend:
    name: str = "abstract"
    dim: int = 0

    def encode_wav(self, wav_path: Path) -> np.ndarray:
        raise NotImplementedError

    def encode_text(self, text: str) -> np.ndarray:
        raise NotImplementedError("this backend does not support text encoding")


class CLAPBackend(EmbedderBackend):
    name = "clap-2023"
    dim = 512
    _model = None

    def _load(self) -> None:
        if CLAPBackend._model is not None:
            return
        try:
            import laion_clap  # type: ignore
        except ImportError as e:
            raise RuntimeError(
                "CLAPBackend requires laion-clap. Install with: pip install laion-clap"
            ) from e
        model = laion_clap.CLAP_Module(enable_fusion=True)
        model.load_ckpt()
        CLAPBackend._model = model

    def encode_wav(self, wav_path: Path) -> np.ndarray:
        self._load()
        audio = _read_wav_mono(wav_path, target_sr=48000)
        vec = self._model.get_audio_embedding_from_data(x=audio[None, :], use_tensor=False)
        return _to_512(vec[0])

    def encode_text(self, text: str) -> np.ndarray:
        self._load()
        vec = self._model.get_text_embedding([text], use_tensor=False)
        return _to_512(vec[0])


class RAVEBackend(EmbedderBackend):
    name = "rave-v2"
    dim = 128

    def __init__(self, model_path: Path | None = None):
        self.model_path = model_path

    def _load(self):
        if not self.model_path or not Path(self.model_path).exists():
            raise RuntimeError("RAVEBackend requires a pretrained .ts model.")
        import torch  # type: ignore
        self._torch = torch
        self._model = torch.jit.load(str(self.model_path))
        self._model.eval()

    def encode_wav(self, wav_path: Path) -> np.ndarray:
        if not hasattr(self, "_model"):
            self._load()
        audio = _read_wav_mono(wav_path, target_sr=44100)
        x = self._torch.from_numpy(audio.astype(np.float32)).reshape(1, 1, -1)
        with self._torch.no_grad():
            z = self._model.encode(x)
        return z.mean(dim=-1).squeeze().numpy().astype(np.float32)


class NullBackend(EmbedderBackend):
    name = "null"
    dim = 64

    def encode_wav(self, wav_path: Path) -> np.ndarray:
        h = hashlib.sha256(Path(wav_path).read_bytes()).digest()
        rng = np.random.default_rng(int.from_bytes(h[:8], "little"))
        return rng.standard_normal(self.dim).astype(np.float32)

    def encode_text(self, text: str) -> np.ndarray:
        h = hashlib.sha256(text.encode("utf-8")).digest()
        rng = np.random.default_rng(int.from_bytes(h[:8], "little"))
        return rng.standard_normal(self.dim).astype(np.float32)


class Embedder:
    def __init__(self, backend: EmbedderBackend | None = None):
        self.backend = backend or _auto_backend()

    @property
    def dim(self) -> int:
        return self.backend.dim

    @property
    def name(self) -> str:
        return self.backend.name

    def embed_wav(self, wav_path: Path) -> np.ndarray:
        return self.backend.encode_wav(Path(wav_path))

    def embed_text(self, text: str) -> np.ndarray:
        return self.backend.encode_text(text)


def _auto_backend() -> EmbedderBackend:
    if os.environ.get("KILLER_EMBEDDER") == "null":
        return NullBackend()
    try:
        import laion_clap  # noqa: F401
        return CLAPBackend()
    except ImportError:
        pass
    rave_path = os.environ.get("RAVE_MODEL_PATH")
    if rave_path:
        return RAVEBackend(Path(rave_path))
    return NullBackend()


def _read_wav_mono(path: Path, target_sr: int) -> np.ndarray:
    import wave
    with wave.open(str(path), "rb") as w:
        n = w.getnframes()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        sr = w.getframerate()
        raw = w.readframes(n)
    if sw != 2:
        raise ValueError(f"only 16-bit PCM WAVs supported, got {sw*8}-bit")
    arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        arr = arr.reshape(-1, ch).mean(axis=1)
    if sr != target_sr:
        n_out = int(len(arr) * target_sr / sr)
        t_in = np.linspace(0, 1, len(arr), endpoint=False)
        t_out = np.linspace(0, 1, n_out, endpoint=False)
        arr = np.interp(t_out, t_in, arr).astype(np.float32)
    return arr


def _to_512(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32).ravel()
    if len(v) >= 512:
        return v[:512]
    return np.pad(v, (0, 512 - len(v)))
