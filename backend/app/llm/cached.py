"""CachedLLMClient: cache trên đĩa, thử lại khi sai schema, ghi nhật ký llm_calls."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.llm.base import ChatResponse, LLMClient, LLMError, RawResult, ToolCall, record_call

T = TypeVar("T", bound=BaseModel)

MAX_SCHEMA_RETRIES = 2


def _hash(*parts) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(json.dumps(p, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def _extract_json(text: str) -> str:
    """Bỏ rào ```json nếu model lỡ thêm vào."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
    start, end = t.find("{"), t.rfind("}")
    return t[start:end + 1] if start != -1 and end != -1 else t


class CachedLLMClient:
    def __init__(self, inner: LLMClient, cache_dir: Path | None = None, use_cache: bool = True):
        self.inner = inner
        self.provider = inner.provider
        self.model = inner.model
        self.cache_dir = cache_dir
        self.use_cache = use_cache and cache_dir is not None
        if self.use_cache:
            cache_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ cache
    def _cache_get(self, key: str) -> dict | None:
        if not self.use_cache:
            return None
        f = self.cache_dir / f"{key}.json"
        if f.exists():
            try:
                return json.loads(f.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return None
        return None

    def _cache_put(self, key: str, value: dict) -> None:
        if self.use_cache:
            (self.cache_dir / f"{key}.json").write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    # ------------------------------------------------------------ structured output
    def structured(self, task: str, system: str, user: str, schema: type[T], context: dict | None = None,
                   temperature: float = 0.3, use_cache: bool = True, image_url: str | None = None) -> T:
        """image_url (data URL) có thì gửi kèm ảnh cho model đọc; khóa cache gồm cả mã băm của ảnh."""
        schema_json = schema.model_json_schema()
        system_full = (
            f"{system}\n\nChỉ trả về MỘT đối tượng JSON hợp lệ theo JSON Schema sau, không kèm giải thích:\n"
            f"{json.dumps(schema_json, ensure_ascii=False)}"
        )
        img_hash = hashlib.sha256(image_url.encode()).hexdigest() if image_url else None
        key = _hash("structured", self.provider, self.model, task, system_full, user, temperature,
                    *([img_hash] if img_hash else []))  # câu hỏi chữ giữ nguyên khóa cache cũ
        cached = self._cache_get(key) if use_cache else None
        if cached is not None:
            try:
                obj = schema.model_validate(cached["value"])
                record_call(step=task, provider=self.provider, model=self.model, prompt_hash=key,
                            input_tokens=0, output_tokens=0, latency_ms=0, cache_hit=True, success=True)
                return obj
            except ValidationError:
                pass
        attempt_user = user
        last_err = ""
        for attempt in range(MAX_SCHEMA_RETRIES + 1):
            t0 = time.perf_counter()
            try:
                raw: RawResult = (
                    self.inner.complete_json_image(task, system_full, attempt_user, image_url, context, temperature)
                    if image_url else self.inner.complete_json(task, system_full, attempt_user, context, temperature))
            except LLMError as e:
                record_call(step=task, provider=self.provider, model=self.model, prompt_hash=key,
                            latency_ms=int((time.perf_counter() - t0) * 1000), success=False, error=str(e)[:500])
                raise
            ms = int((time.perf_counter() - t0) * 1000)
            try:
                data = json.loads(_extract_json(raw.text))
                obj = schema.model_validate(data)
            except (json.JSONDecodeError, ValidationError) as e:
                last_err = str(e)[:1500]
                record_call(step=task, provider=self.provider, model=self.model, prompt_hash=key,
                            input_tokens=raw.input_tokens, output_tokens=raw.output_tokens, latency_ms=ms,
                            success=False, error=f"schema: {last_err[:300]}")
                attempt_user = (
                    f"{user}\n\nLần trả lời trước không hợp lệ:\n{last_err}\n"
                    f"Hãy trả lại JSON đúng schema."
                )
                continue
            record_call(step=task, provider=self.provider, model=self.model, prompt_hash=key,
                        input_tokens=raw.input_tokens, output_tokens=raw.output_tokens, latency_ms=ms,
                        cache_hit=False, success=True)
            if use_cache:
                self._cache_put(key, {"value": obj.model_dump(mode="json")})
            return obj
        raise LLMError(f"LLM trả sai schema {schema.__name__} sau {MAX_SCHEMA_RETRIES + 1} lần: {last_err[:300]}")

    # ------------------------------------------------------------ function calling
    def chat(self, messages: list[dict], tools: list[dict], context: dict | None = None,
             step: str = "agent", temperature: float = 0.2) -> ChatResponse:
        key = _hash("chat", self.provider, self.model, messages, tools, temperature)
        cached = self._cache_get(key)
        if cached is not None:
            v = cached["value"]
            record_call(step=step, provider=self.provider, model=self.model, prompt_hash=key, cache_hit=True,
                        success=True)
            return ChatResponse(text=v["text"], tool_calls=[ToolCall(**tc) for tc in v["tool_calls"]])
        t0 = time.perf_counter()
        try:
            resp = self.inner.chat(messages, tools, context, temperature)
        except LLMError as e:
            record_call(step=step, provider=self.provider, model=self.model, prompt_hash=key,
                        latency_ms=int((time.perf_counter() - t0) * 1000), success=False, error=str(e)[:500])
            raise
        record_call(step=step, provider=self.provider, model=self.model, prompt_hash=key,
                    input_tokens=resp.input_tokens, output_tokens=resp.output_tokens,
                    latency_ms=int((time.perf_counter() - t0) * 1000), success=True)
        self._cache_put(key, {"value": {"text": resp.text, "tool_calls": [tc.__dict__ for tc in resp.tool_calls]}})
        return resp
