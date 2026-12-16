"""Lớp Encoder: bản thật (sentence-transformers trên CPU) và bản giả cho test."""

import hashlib
import math
import threading
from typing import Protocol

EMBED_DIM = 1024


def format_query(text: str, instruction: str) -> str:
    """Định dạng câu truy vấn theo model card của Qwen3-Embedding.

    Model card: f"Instruct: {task}\\nQuery:{query}", không có khoảng trắng sau "Query:".
    Câu tài liệu thì để nguyên.
    """
    return f"Instruct: {instruction}\nQuery:{text}"


class Encoder(Protocol):
    model_name: str
    dim: int

    def encode(self, texts: list[str]) -> list[list[float]]:
        """Trả vector đã chuẩn hóa L2, mỗi vector `dim` số. `texts` đã được định dạng sẵn."""
        ...


class SentenceTransformerEncoder:
    def __init__(self, model_name: str, revision: str, threads: int, max_seq_length: int) -> None:
        import torch
        from sentence_transformers import SentenceTransformer

        torch.set_num_threads(threads)
        self.model_name = model_name
        self._model = SentenceTransformer(
            model_name,
            revision=revision,
            device="cpu",
            # float32: nhiều CPU không có lệnh bfloat16 nhanh, bf16 trên CPU thường chậm hơn.
            model_kwargs={"dtype": torch.float32},
            processor_kwargs={"padding_side": "left"},
        )
        self._model.max_seq_length = max_seq_length
        dim = self._model.get_embedding_dimension()
        if dim is None:
            raise RuntimeError(f"Không đọc được số chiều của {model_name}")
        self.dim = dim
        # Một lô mỗi lúc: các luồng torch đã dùng hết số nhân được cấp.
        self._lock = threading.Lock()

    def encode(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            vectors = self._model.encode(
                texts, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False
            )
        return vectors.tolist()


class FakeEncoder:
    """Encoder giả cho test: vector cố định sinh từ hash, đã chuẩn hóa L2, ghi lại input."""

    def __init__(self, dim: int = EMBED_DIM, model_name: str = "fake-encoder") -> None:
        self.dim = dim
        self.model_name = model_name
        self.calls: list[list[str]] = []

    def encode(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [self._vector(t) for t in texts]

    def _vector(self, text: str) -> list[float]:
        raw: list[float] = []
        counter = 0
        while len(raw) < self.dim:
            digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
            raw.extend((b - 127.5) for b in digest)
            counter += 1
        raw = raw[: self.dim]
        norm = math.sqrt(sum(x * x for x in raw))
        return [x / norm for x in raw]
