"""Dựng bộ truy xuất theo cấu hình."""
from __future__ import annotations

import logging

from app.db.catalog import CatalogStore
from app.rag.documents import build_documents
from app.rag.embedder import HashEmbedder, build_embedder
from app.rag.retriever import HybridRetriever
from app.rag.store import ChromaStore, MemoryStore

log = logging.getLogger(__name__)


def build_retriever(catalog: CatalogStore, cfg=None) -> HybridRetriever:
    """cfg=None: bản nhẹ cho kiểm thử (vector băm + bộ nhớ). Có cfg: theo RAG_EMBEDDER / RAG_STORE."""
    docs = build_documents(catalog)
    if cfg is None:
        r = HybridRetriever(docs, HashEmbedder(), MemoryStore())
    else:
        emb = build_embedder(cfg.rag_embedder, cfg.rag_embed_model)
        store = ChromaStore(cfg.rag_index_dir, f"fitmeal_{emb.name}".replace("/", "_")) if cfg.rag_store == "chroma" \
            else MemoryStore()
        r = HybridRetriever(docs, emb, store)
    if r.ensure_index():
        log.info("Đã nạp %d tài liệu vào kho vector (%s, %s).", len(docs), r.embedder.name, r.store.name)
    return r
