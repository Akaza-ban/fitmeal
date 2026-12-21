from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.db.base import init_db, make_engine  # noqa: E402
from app.db.catalog import CatalogStore  # noqa: E402
from app.llm.base import ChatResponse, LLMClient, RawResult  # noqa: E402
from app.llm.cached import CachedLLMClient  # noqa: E402
from app.llm.mock import MockLLM  # noqa: E402
from app.models.schemas import UserProfile  # noqa: E402
from app.pipeline.services import Services  # noqa: E402


@pytest.fixture(scope="session")
def catalog() -> CatalogStore:
    return CatalogStore.from_json(settings.data_dir)


@pytest.fixture()
def session(tmp_path, catalog):
    engine = make_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    init_db(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        CatalogStore.load(s, settings.data_dir)
        s.commit()
        yield s
    engine.dispose()


class ScriptedLLM(LLMClient):
    """LLM giả: trả lần lượt các phản hồi dựng sẵn theo task; hết kịch bản thì dùng MockLLM."""

    provider = "fake"
    model = "scripted"

    def __init__(self, scripts: dict[str, list] | None = None, chats: list[ChatResponse] | None = None):
        self.scripts = {k: list(v) for k, v in (scripts or {}).items()}
        self.chats = list(chats or [])
        self.calls: list[tuple[str, str]] = []
        self.chat_calls: list[list[dict]] = []
        self._mock = MockLLM()

    def complete_json(self, task, system, user, context=None, temperature=0.3) -> RawResult:
        self.calls.append((task, user))
        q = self.scripts.get(task)
        if q:
            item = q.pop(0)
            text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
            return RawResult(text=text, input_tokens=10, output_tokens=10)
        return self._mock.complete_json(task, system, user, context, temperature)

    def chat(self, messages, tools, context=None, temperature=0.2) -> ChatResponse:
        self.chat_calls.append(messages)
        if self.chats:
            return self.chats.pop(0)
        return self._mock.chat(messages, tools, context, temperature)


def make_services(catalog, llm: LLMClient | None = None) -> Services:
    return Services.build(catalog, CachedLLMClient(llm or MockLLM(), None, use_cache=False))


@pytest.fixture()
def svc(catalog) -> Services:
    return make_services(catalog)


def profile(**kw) -> UserProfile:
    base = dict(age=22, sex="male", weight_kg=70, height_cm=172, goal="lose_fat", sessions_per_week=4,
                equipment=["bodyweight", "dumbbell"], allergens=["seafood", "shellfish", "fish"], status="ok")
    base.update(kw)
    return UserProfile.model_validate(base)
