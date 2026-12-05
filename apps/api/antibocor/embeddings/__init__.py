"""Local embedding providers. No model downloads or inference services are started implicitly."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import math
import os
from pathlib import Path
import threading
from typing import Protocol

from antibocor import settings
from antibocor.studio import StudioError

MODEL = "BAAI/bge-m3"
REVISION = "babcf60cae0a1f438d7ade582983d4ba462303c2"
FILES = {
    "model.onnx": (724923, "f84251230831afb359ab26d9fd37d5936d4d9bb5d1d5410e66442f630f24435b"),
    "model.onnx_data": (2266820608, "1eebfb28493f67bba03ce0ef64bfdc7fc5a3bd9d7493f818bb1d78cd798416b4"),
    "tokenizer.json": (17082821, "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790"),
}
MAX_TOKENS = 512
DIMENSION = 1024
# Exact model data, tokenizer, truncation, pooling and normalization are all
# part of the cache key, so equal-sized embeddings from other providers cannot mix.
ONNX_FINGERPRINT = f"onnx:{MODEL}@{REVISION}:graph-{FILES['model.onnx'][1]}:data-{FILES['model.onnx_data'][1]}:tokenizer-{FILES['tokenizer.json'][1]}:cls:512:l2:1024"


class EmbeddingProvider(Protocol):
    name: str
    dimension: int
    @property
    def fingerprint(self) -> str: ...
    def available(self) -> bool: ...
    def encode(self, texts: list[str]) -> list[list[float]]: ...


def model_dir() -> Path:
    return settings.artifact_dir() / "models" / "bge-m3-babcf60"


def validate_vectors(vectors: list, expected: int, dimension: int) -> list[list[float]]:
    if not isinstance(vectors, list) or len(vectors) != expected:
        raise ValueError("Unexpected embedding count")
    clean = []
    for vector in vectors:
        if not isinstance(vector, list) or len(vector) != dimension or any(not isinstance(x, (int, float)) or not math.isfinite(x) for x in vector):
            raise ValueError("Invalid embedding dimension or value")
        norm = math.hypot(*vector)
        if not math.isfinite(norm) or norm == 0:
            raise ValueError("Embedding has zero or invalid norm")
        clean.append([float(x) / norm for x in vector])
    return clean


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class OnnxBgeM3:
    name = f"{MODEL} (ONNX CPU)"
    dimension = DIMENSION
    fingerprint = ONNX_FINGERPRINT

    def __init__(self, directory: Path | None = None):
        self.directory = directory or model_dir()
        self._lock = threading.Lock()
        self._session = None
        self._tokenizer = None

    def available(self) -> bool:
        try:
            return all((self.directory / name).is_file() and (self.directory / name).stat().st_size == size for name, (size, _) in FILES.items())
        except OSError:
            return False

    def _load(self) -> None:
        if self._session is not None:
            return
        if not self.available():
            raise StudioError("embedding_unavailable", "The ONNX embedding assets are unavailable. Run ./manage.sh embeddings pull.")
        try:
            for name, (_, sha) in FILES.items():
                if _hash(self.directory / name) != sha:
                    raise ValueError(f"Invalid checksum for {name}")
            import onnxruntime as ort
            from tokenizers import Tokenizer
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(str(self.directory / "model.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
            tokenizer = Tokenizer.from_file(str(self.directory / "tokenizer.json"))
            tokenizer.enable_truncation(max_length=MAX_TOKENS)
            tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
            self._tokenizer, self._session = tokenizer, session
        except Exception as exc:
            # ONNX Runtime exposes its own exception hierarchy for invalid models.
            raise StudioError("embedding_unavailable", "The local ONNX embedding assets failed verification or initialization.") from exc

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("Embedding input must contain nonempty text")
        import numpy as np
        with self._lock:  # tokenizer padding and inference share one bounded CPU session
            self._load()
            out = []
            try:
                for start in range(0, len(texts), 8):
                    encoded = self._tokenizer.encode_batch(texts[start:start + 8])
                    feed = {"input_ids": np.asarray([x.ids for x in encoded], dtype=np.int64),
                            "attention_mask": np.asarray([x.attention_mask for x in encoded], dtype=np.int64)}
                    inputs = {item.name for item in self._session.get_inputs()}
                    if "token_type_ids" in inputs:
                        feed["token_type_ids"] = np.zeros_like(feed["input_ids"])
                    # The pinned official graph emits an L2-normalized CLS
                    # vector as `sentence_embedding`; avoid returning the
                    # much larger token-embedding tensor to Python.
                    dense = self._session.run(["sentence_embedding"], {key: value for key, value in feed.items() if key in inputs})[0]
                    if dense.ndim != 2 or dense.shape[1] != self.dimension:
                        raise ValueError("Unexpected ONNX embedding output")
                    out.extend(dense.astype(np.float64).tolist())
                return validate_vectors(out, len(texts), self.dimension)
            except Exception as exc:
                raise StudioError("embedding_unavailable", "Local ONNX embedding inference failed.") from exc


class OllamaBgeM3:
    """Explicit opt-in for the previously used local server."""
    dimension = DIMENSION

    @property
    def name(self) -> str:
        from antibocor.studio import ollama
        return ollama.embedding_model()

    @property
    def fingerprint(self) -> str:
        from antibocor.studio import ollama
        return f"ollama:{self.name}@{ollama.model_digest(self.name)}:l2:{self.dimension}"

    def available(self) -> bool:
        try:
            self.fingerprint
            return True
        except StudioError:
            return False

    def encode(self, texts: list[str]) -> list[list[float]]:
        from antibocor.studio import ollama
        return validate_vectors(ollama.embed(self.name, texts), len(texts), self.dimension)


@lru_cache(maxsize=4)
def _selected(kind: str, directory: str) -> EmbeddingProvider:
    if kind == "onnx":
        return OnnxBgeM3(Path(directory))
    if kind == "ollama":
        return OllamaBgeM3()
    raise ValueError("EMBEDDING_PROVIDER must be onnx or ollama")


def provider() -> EmbeddingProvider:
    return _selected(os.environ.get("EMBEDDING_PROVIDER", "ollama").strip().lower(), str(model_dir()))
