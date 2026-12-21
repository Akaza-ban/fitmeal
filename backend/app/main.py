"""Điểm vào FastAPI.  Chạy:  uvicorn app.main:app --reload  (trong thư mục backend)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config import Settings, settings
from app.db.base import make_engine, init_db
from app.db.catalog import CatalogStore
from app.llm.factory import build_llm
from app.pipeline.services import Services
from app.rag.factory import build_retriever
from sqlalchemy.orm import sessionmaker

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(cfg: Settings = settings, llm=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(cfg.database_url)
        init_db(engine)
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        with factory() as s:
            catalog = CatalogStore.load(s, cfg.data_dir)
            s.commit()
        app.state.session_factory = factory
        retriever = build_retriever(catalog, cfg)  # nạp kho vector nếu dữ liệu / mô hình nhúng đã đổi
        app.state.services = Services.build(catalog, llm or build_llm(cfg), retriever=retriever,
                                            rag_top_k=cfg.rag_top_k)
        yield
        engine.dispose()

    app = FastAPI(title="FitMeal VN – LLM Fitness & Meal Plan", version="1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=list(cfg.cors_origins), allow_methods=["*"],
                       allow_headers=["*"])
    app.include_router(router)

    if FRONTEND_DIST.exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = FRONTEND_DIST / path
            if path and f.is_file():
                return FileResponse(f)
            return FileResponse(FRONTEND_DIST / "index.html")

    return app


app = create_app()
