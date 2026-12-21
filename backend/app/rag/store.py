"""Kho vector: ChromaDB (lưu trên đĩa) hoặc bộ nhớ (kiểm thử). Chỉ lưu vector + mã tài liệu;
số liệu món / bài tập vẫn đọc từ SQLite theo mã."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np

from app.rag.documents import RagDoc


class VectorStore(Protocol):
    name: str

    def fingerprint(self) -> str | None: ...

    def rebuild(self, docs: list[RagDoc], vectors: np.ndarray, fingerprint: str) -> None: ...

    def count(self) -> int: ...

    def query(self, vector: np.ndarray, k: int, ids: list[str] | None = None) -> list[tuple[str, float]]:
        """Trả về (mã tài liệu, độ tương đồng cosine), giảm dần; `ids` giới hạn tập tìm kiếm."""


class MemoryStore:
    name = "memory"

    def __init__(self) -> None:
        self.ids: list[str] = []
        self.mat = np.zeros((0, 1), dtype=np.float32)
        self._fp: str | None = None

    def fingerprint(self) -> str | None:
        return self._fp

    def rebuild(self, docs, vectors, fingerprint):
        self.ids = [d.id for d in docs]
        self.mat = np.asarray(vectors, dtype=np.float32)
        self._fp = fingerprint

    def count(self) -> int:
        return len(self.ids)

    def query(self, vector, k, ids=None):
        if not self.ids:
            return []
        sims = self.mat @ np.asarray(vector, dtype=np.float32)
        allowed = set(ids) if ids is not None else None
        order = np.argsort(-sims)
        out = []
        for i in order:
            if allowed is None or self.ids[i] in allowed:
                out.append((self.ids[i], float(sims[i])))
                if len(out) >= k:
                    break
        return out


class ChromaStore:
    name = "chroma"

    def __init__(self, path: Path, collection: str):
        import chromadb

        path.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(path), settings=chromadb.Settings(anonymized_telemetry=False))
        self.collection_name = collection
        self.col = self.client.get_or_create_collection(collection, metadata={"hnsw:space": "cosine"})

    def fingerprint(self) -> str | None:
        return (self.col.metadata or {}).get("fingerprint")

    def rebuild(self, docs, vectors, fingerprint):
        try:
            self.client.delete_collection(self.collection_name)
        except Exception:
            pass
        self.col = self.client.create_collection(self.collection_name,
                                                 metadata={"hnsw:space": "cosine", "fingerprint": fingerprint})
        self.col.add(ids=[d.id for d in docs], embeddings=np.asarray(vectors).tolist(),
                     documents=[d.text for d in docs], metadatas=[{**d.meta, "doc_id": d.id} for d in docs])

    def count(self) -> int:
        return self.col.count()

    def query(self, vector, k, ids=None):
        if ids is not None and not ids:
            return []
        n = min(k, len(ids)) if ids is not None else k
        where = {"doc_id": {"$in": list(ids)}} if ids is not None else None
        r = self.col.query(query_embeddings=[np.asarray(vector).tolist()], n_results=max(1, n), where=where)
        return [(i, 1.0 - float(dist)) for i, dist in zip(r["ids"][0], r["distances"][0])]
