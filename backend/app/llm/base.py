"""Giao diện chung cho mọi nhà cung cấp LLM."""
from __future__ import annotations

import contextvars
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class LLMError(Exception):
    """LLM lỗi mạng, quá thời gian hoặc trả sai schema sau khi đã thử lại."""


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]
    raw_args: str = ""


@dataclass
class ChatResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class RawResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLMClient(ABC):
    provider: str = "abstract"
    model: str = "abstract"

    @abstractmethod
    def complete_json(self, task: str, system: str, user: str, context: dict | None = None,
                      temperature: float = 0.3) -> RawResult:
        """Trả về chuỗi JSON (chưa kiểm tra schema)."""

    def complete_json_image(self, task: str, system: str, user: str, image_url: str, context: dict | None = None,
                            temperature: float = 0.2) -> RawResult:
        """Như complete_json nhưng kèm một ảnh (data URL). Provider không hỗ trợ ảnh thì báo lỗi."""
        raise LLMError(f"Provider {self.provider} không hỗ trợ đọc ảnh.")

    @abstractmethod
    def chat(self, messages: list[dict], tools: list[dict], context: dict | None = None,
             temperature: float = 0.2) -> ChatResponse:
        """Gọi LLM ở chế độ function calling. messages theo định dạng OpenAI."""


# Bản ghi các lần gọi LLM trong phạm vi một request; tầng API ghi xuống bảng llm_calls.
llm_call_log: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar("llm_call_log", default=None)


def record_call(**kw) -> None:
    log = llm_call_log.get()
    if log is not None:
        log.append(kw)
