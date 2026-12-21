"""Provider dùng giao thức OpenAI Chat Completions.

Chạy được với OpenAI, Gemini (endpoint tương thích OpenAI) và Ollama.
"""
from __future__ import annotations

import json

from app.llm.base import ChatResponse, LLMClient, LLMError, RawResult, ToolCall


# Thực đơn 7 ngày ≈ 1.800 token đầu ra. Giới hạn để chặn trường hợp model sinh lặp vô hạn
# (đã gặp với gpt-4o-mini: 16.384 token rác, 181 giây cho một lần sửa).
MAX_JSON_TOKENS = 4096
MAX_CHAT_TOKENS = 1500


class OpenAICompatibleProvider(LLMClient):
    def __init__(self, provider: str, model: str, api_key: str, base_url: str | None, timeout_s: float = 60):
        try:
            from openai import OpenAI
        except ImportError as e:  # pragma: no cover
            raise LLMError("Chưa cài thư viện openai: pip install openai") from e
        self.provider = provider
        self.model = model
        self._client = OpenAI(api_key=api_key or "not-needed", base_url=base_url, timeout=timeout_s, max_retries=1)

    def complete_json(self, task, system, user, context=None, temperature=0.3) -> RawResult:
        return self._json([{"role": "system", "content": system}, {"role": "user", "content": user}], temperature)

    def complete_json_image(self, task, system, user, image_url, context=None, temperature=0.2) -> RawResult:
        # detail "low": ảnh được thu về 512 px, đủ để nhận món ăn và rẻ hơn nhiều so với "high"
        content = [{"type": "text", "text": user}, {"type": "image_url", "image_url": {"url": image_url, "detail": "low"}}]
        return self._json([{"role": "system", "content": system}, {"role": "user", "content": content}], temperature)

    def _json(self, messages: list[dict], temperature: float) -> RawResult:
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                response_format={"type": "json_object"},
                temperature=temperature,
                max_tokens=MAX_JSON_TOKENS,
            )
        except Exception as e:  # mạng, quota, timeout...
            raise LLMError(f"{type(e).__name__}: {e}") from e
        usage = getattr(resp, "usage", None)
        return RawResult(
            text=resp.choices[0].message.content or "",
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )

    def chat(self, messages, tools, context=None, temperature=0.2) -> ChatResponse:
        try:
            kw: dict = {"model": self.model, "messages": messages, "temperature": temperature,
                        "max_tokens": MAX_CHAT_TOKENS}
            if tools:  # không gửi tools/tool_choice = null: một số endpoint tương thích (Gemini, Ollama) từ chối
                kw["tools"] = tools
                kw["tool_choice"] = "auto"
            resp = self._client.chat.completions.create(**kw)
        except Exception as e:
            raise LLMError(f"{type(e).__name__}: {e}") from e
        msg = resp.choices[0].message
        calls = []
        for tc in msg.tool_calls or []:
            raw = tc.function.arguments or "{}"
            try:
                args = json.loads(raw)
                if not isinstance(args, dict):
                    args = {"_invalid": raw}
            except json.JSONDecodeError:
                args = {"_invalid": raw}
            calls.append(ToolCall(id=tc.id, name=tc.function.name, args=args, raw_args=raw))
        usage = getattr(resp, "usage", None)
        return ChatResponse(
            text=msg.content or "", tool_calls=calls,
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )
