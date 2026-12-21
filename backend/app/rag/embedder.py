"""Mô hình nhúng (embedding).

- E5Embedder: intfloat/multilingual-e5-small (sentence-transformers, chạy cục bộ, hỗ trợ tiếng Việt).
- HashEmbedder: vector băm n-gram ký tự, không cần mô hình; dùng cho kiểm thử và khi không nạp được E5.
"""
from __future__ import annotations

import logging
import os
from typing import Protocol

import numpy as np

from app.core.text import norm

log = logging.getLogger(__name__)


class Embedder(Protocol):
    name: str
    #: ngưỡng cosine để coi một kết quả là liên quan khi không khớp từ khóa nào
    dense_only_min: float

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


class HashEmbedder:
    name = "hash-ngram-1024"
    dense_only_min = 0.60

    def __init__(self, dim: int = 1024):
        from sklearn.feature_extraction.text import HashingVectorizer

        self.vec = HashingVectorizer(analyzer="char_wb", ngram_range=(2, 4), n_features=dim, alternate_sign=False,
                                     norm="l2")

    def _emb(self, texts: list[str]) -> np.ndarray:
        return self.vec.transform([norm(t) for t in texts]).toarray().astype(np.float32)

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return self._emb(texts)

    def embed_query(self, text: str) -> np.ndarray:
        return self._emb([text])[0]


class E5Embedder:
    dense_only_min = 0.86  # điểm cosine của E5 dồn trong khoảng 0,8–0,9 nên ngưỡng phải cao

    def __init__(self, model: str = "intfloat/multilingual-e5-small"):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")  # chỉ dùng mô hình đã có trên máy, không tải qua mạng
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model, device="cpu")
        self.name = model.split("/")[-1]

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return self.model.encode([f"passage: {t}" for t in texts], normalize_embeddings=True, batch_size=32)

    def embed_query(self, text: str) -> np.ndarray:
        return self.model.encode([f"query: {text}"], normalize_embeddings=True)[0]


def build_embedder(kind: str, model: str) -> Embedder:
    if kind == "hash":
        return HashEmbedder()
    try:
        return E5Embedder(model)
    except Exception as e:  # thiếu thư viện hoặc chưa có mô hình trên máy
        log.warning("Không nạp được mô hình nhúng %s (%s); dùng HashEmbedder.", model, e)
        return HashEmbedder()
