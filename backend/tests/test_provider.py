"""Kiểm thử OpenAICompatibleProvider bằng client giả (không gọi mạng)."""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import pytest

from app.llm.base import LLMError
from app.llm.cached import CachedLLMClient
from app.llm.openai_provider import OpenAICompatibleProvider
from app.models.schemas import FollowUpQuestion


class FakeCompletions:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests: list[dict] = []

    def create(self, **kw):
        self.requests.append(kw)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def completion(content=None, tool_calls=None, pt=12, ct=5):
    msg = NS(content=content, tool_calls=tool_calls)
    return NS(choices=[NS(message=msg)], usage=NS(prompt_tokens=pt, completion_tokens=ct))


def tool_call(id_, name, args: str):
    return NS(id=id_, function=NS(name=name, arguments=args))


def provider(replies) -> tuple[OpenAICompatibleProvider, FakeCompletions]:
    p = OpenAICompatibleProvider("openai", "gpt-test", "sk-test", None)
    fake = FakeCompletions(replies)
    p._client = NS(chat=NS(completions=fake))
    return p, fake


def test_complete_json_uses_json_mode_and_counts_tokens():
    p, fake = provider([completion('{"question": "Bạn cao bao nhiêu?"}')])
    r = p.complete_json("followup_question", "sys", "user")
    assert fake.requests[0]["response_format"] == {"type": "json_object"}
    assert fake.requests[0]["max_tokens"] == 4096
    assert fake.requests[0]["messages"][0] == {"role": "system", "content": "sys"}
    assert r.input_tokens == 12 and r.output_tokens == 5


def test_structured_retries_on_schema_error_via_cached_client():
    p, fake = provider([completion("Đây là câu hỏi: ..."), completion('{"question": "Bạn bao nhiêu tuổi?"}')])
    client = CachedLLMClient(p, None, use_cache=False)
    q = client.structured("followup_question", "sys", "user", FollowUpQuestion)
    assert q.question == "Bạn bao nhiêu tuổi?"
    assert len(fake.requests) == 2
    assert "không hợp lệ" in fake.requests[1]["messages"][-1]["content"]


def test_chat_parses_tool_calls_and_bad_json_args():
    p, fake = provider([completion(None, [tool_call("c1", "swap_meal", '{"day": 2, "meal": "lunch", "request": "x"}'),
                                          tool_call("c2", "update_profile", "{not json")])])
    r = p.chat([{"role": "user", "content": "hi"}], [{"type": "function", "function": {"name": "swap_meal"}}])
    assert fake.requests[0]["tool_choice"] == "auto"
    assert r.tool_calls[0].args == {"day": 2, "meal": "lunch", "request": "x"}
    assert r.tool_calls[1].args == {"_invalid": "{not json"}
    assert r.text == ""


def test_chat_without_tools_omits_tool_fields():
    p, fake = provider([completion("Xong.")])
    r = p.chat([{"role": "user", "content": "hi"}], [])
    assert "tools" not in fake.requests[0] and "tool_choice" not in fake.requests[0]
    assert r.text == "Xong." and r.tool_calls == []


def test_network_error_becomes_llm_error():
    p, _ = provider([TimeoutError("timeout")])
    with pytest.raises(LLMError, match="TimeoutError"):
        p.complete_json("x", "s", "u")


def test_cache_hit_skips_second_call(tmp_path):
    p, fake = provider([completion('{"question": "A?"}')])
    client = CachedLLMClient(p, tmp_path, use_cache=True)
    a = client.structured("followup_question", "s", "u", FollowUpQuestion)
    b = client.structured("followup_question", "s", "u", FollowUpQuestion)
    assert a == b and len(fake.requests) == 1
    assert json.loads(next(tmp_path.rglob("*.json")).read_text(encoding="utf-8"))
