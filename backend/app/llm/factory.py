"""Tạo LLM client theo cấu hình, và PromptRepository."""
from __future__ import annotations

from pathlib import Path
from string import Template

from app.config import Settings
from app.llm.cached import CachedLLMClient
from app.llm.mock import MockLLM

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"


def build_llm(s: Settings) -> CachedLLMClient:
    if s.llm_provider == "mock":
        inner = MockLLM()
        return CachedLLMClient(inner, None, use_cache=False)
    from app.llm.openai_provider import OpenAICompatibleProvider

    inner = OpenAICompatibleProvider(
        provider=s.llm_provider, model=s.resolved_model(), api_key=s.llm_api_key,
        base_url=s.resolved_base_url(), timeout_s=s.llm_timeout_s,
    )
    return CachedLLMClient(inner, s.cache_dir, use_cache=s.llm_cache)


class PromptRepository:
    def __init__(self, directory: Path = PROMPT_DIR):
        self.dir = directory
        self._cache: dict[str, str] = {}

    def raw(self, name: str) -> str:
        if name not in self._cache:
            self._cache[name] = (self.dir / f"{name}.md").read_text(encoding="utf-8")
        return self._cache[name]

    def render(self, name: str, **kw) -> tuple[str, str]:
        """Tệp prompt gồm phần SYSTEM và USER, ngăn cách bởi dòng '---USER---'."""
        text = Template(self.raw(name)).safe_substitute(**{k: str(v) for k, v in kw.items()})
        system, _, user = text.partition("---USER---")
        return system.strip(), user.strip()
