"""Cấu hình đọc từ biến môi trường (tệp backend/.env)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    # mock | openai | gemini | ollama
    llm_provider: str = os.getenv("LLM_PROVIDER", "mock")
    llm_model: str = os.getenv("LLM_MODEL", "")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "")
    llm_timeout_s: float = float(os.getenv("LLM_TIMEOUT_S", "60"))
    llm_cache: bool = os.getenv("LLM_CACHE", "1") == "1"
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{(BACKEND_DIR / 'app.db').as_posix()}")
    cache_dir: Path = Path(os.getenv("CACHE_DIR", str(BACKEND_DIR / ".llm_cache")))
    data_dir: Path = BACKEND_DIR / "data"
    # RAG: e5 (intfloat/multilingual-e5-small, chạy cục bộ) | hash (không cần mô hình)
    rag_embedder: str = os.getenv("RAG_EMBEDDER", "e5")
    rag_embed_model: str = os.getenv("RAG_EMBED_MODEL", "intfloat/multilingual-e5-small")
    rag_store: str = os.getenv("RAG_STORE", "chroma")  # chroma | memory
    rag_index_dir: Path = Path(os.getenv("RAG_INDEX_DIR", str(BACKEND_DIR / ".rag_index")))
    rag_top_k: int = int(os.getenv("RAG_TOP_K", "5"))
    cors_origins: tuple[str, ...] = tuple(
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()
    )

    def resolved_model(self) -> str:
        if self.llm_model:
            return self.llm_model
        return {
            "openai": "gpt-4o-mini",
            "gemini": "gemini-2.0-flash",
            "ollama": "qwen2.5:7b",
        }.get(self.llm_provider, "mock")

    def resolved_base_url(self) -> str | None:
        if self.llm_base_url:
            return self.llm_base_url
        return {
            "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "ollama": "http://localhost:11434/v1",
        }.get(self.llm_provider)


settings = Settings()
