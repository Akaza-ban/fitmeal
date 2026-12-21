"""Phụ thuộc dùng chung cho các route."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.db.repos import LogRepository
from app.llm.base import llm_call_log
from app.pipeline.services import Services


def get_services(request: Request) -> Services:
    return request.app.state.services


def get_session(request: Request) -> Iterator[Session]:
    s: Session = request.app.state.session_factory()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


@dataclass
class CallLog:
    records: list[dict]
    plan_id: str | None = None
    conversation_id: str | None = None


@contextmanager
def track_llm(s: Session) -> Iterator[CallLog]:
    """Thu các lần gọi LLM trong khối lệnh và ghi xuống bảng llm_calls khi kết thúc."""
    log = CallLog(records=[])
    token = llm_call_log.set(log.records)
    try:
        yield log
    finally:
        llm_call_log.reset(token)
        repo = LogRepository(s)
        for r in log.records:
            repo.llm_call(plan_id=log.plan_id, conversation_id=log.conversation_id, **r)


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"Không tìm thấy {what}.")
