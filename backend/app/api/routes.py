"""Các API (Bảng 4.1)."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.agent import PlanAgent
from app.api.deps import get_services, get_session, not_found, track_llm
from app.db.repos import ConversationRepository, PlanRepository, ProfileRepository
from app.db.tables import ChatMessageRow, LLMCallRow
from app.llm.base import LLMError
from app.models.enums import PlanMode
from app.models.schemas import MealPlan, NutritionTarget, Refusal, UserProfile, WorkoutPlan
from app.pipeline.meal_plan import MealPlanPipeline, PlanningError
from app.core.roadmap import build_roadmap
from app.models.schemas import Roadmap
from app.pipeline.profile import ProfileForm, ProfilePipeline, ProfileResult
from app.pipeline.services import Services
from app.pipeline.workout import WorkoutPipeline
from app.pipeline.assistant import AssistantService
from app.rag.qa import RagQA
from app.rag.query import parse_query

router = APIRouter(prefix="/api")


def llm_fail(e: LLMError) -> HTTPException:
    return HTTPException(status_code=502, detail=f"Dịch vụ LLM lỗi: {str(e)[:200]}")


# ====================================================================== hồ sơ (UC01)


class ProfileIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=500)


class ProfileOut(BaseModel):
    profile_id: int
    status: str
    profile: UserProfile
    target: NutritionTarget | None = None
    refusal: Refusal | None = None
    missing_fields: list[str] = []
    question: str | None = None
    notes: list[str] = []
    meal_plan_id: str | None = None
    workout_plan_id: str | None = None
    roadmap: Roadmap | None = None


def _roadmap(p: UserProfile, t: NutritionTarget | None) -> Roadmap | None:
    if t is None or p.status.value != "ok":
        return None
    return build_roadmap(p, t)


def _profile_out(r: ProfileResult) -> ProfileOut:
    return ProfileOut(profile_id=r.profile.id, status=r.profile.status.value, profile=r.profile, target=r.target,
                      refusal=r.refusal, missing_fields=r.missing_fields, question=r.question, notes=r.notes,
                      roadmap=_roadmap(r.profile, r.target))


@router.post("/profiles", response_model=ProfileOut)
def create_profile(body: ProfileIn, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    if not body.text.strip():
        raise HTTPException(422, "Mô tả không được để trống.")
    with track_llm(s):
        try:
            return _profile_out(ProfilePipeline(svc).create(s, body.text.strip()))
        except LLMError as e:
            raise llm_fail(e)


@router.post("/profiles/form", response_model=ProfileOut)
def create_profile_form(body: ProfileForm, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    """Hồ sơ bắt buộc trước khi hỏi đáp: form có cấu trúc, không gọi LLM; trả kèm lộ trình do code tính."""
    return _profile_out(ProfilePipeline(svc).create_from_form(s, body))


@router.post("/profiles/{profile_id}/answer", response_model=ProfileOut)
def answer_profile(profile_id: int, body: AnswerIn, s: Session = Depends(get_session),
                   svc: Services = Depends(get_services)):
    with track_llm(s):
        try:
            return _profile_out(ProfilePipeline(svc).answer(s, profile_id, body.answer.strip()))
        except KeyError:
            raise not_found("hồ sơ")
        except LLMError as e:
            raise llm_fail(e)


@router.get("/profiles/{profile_id}", response_model=ProfileOut)
def get_profile(profile_id: int, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    repo = ProfileRepository(s)
    p = repo.get(profile_id)
    if p is None:
        raise not_found("hồ sơ")
    plans = PlanRepository(s, svc.catalog)
    target = repo.get_target(profile_id)
    return ProfileOut(
        profile_id=p.id, status=p.status.value, profile=p, target=target, roadmap=_roadmap(p, target),
        refusal=Refusal(code="refused", reason=p.refusal_reason) if p.refusal_reason else None,
        missing_fields=p.missing_fields(), meal_plan_id=plans.latest_meal_plan_id(profile_id),
        workout_plan_id=plans.latest_workout_plan_id(profile_id),
    )


def _ready_profile(s: Session, profile_id: int):
    repo = ProfileRepository(s)
    p = repo.get(profile_id)
    if p is None:
        raise not_found("hồ sơ")
    t = repo.get_target(profile_id)
    if p.status.value != "ok" or t is None:
        raise HTTPException(409, "Hồ sơ chưa hoàn tất hoặc đã bị từ chối nên chưa thể lập kế hoạch.")
    return p, t


# ====================================================================== thực đơn (UC02)


class MealPlanIn(BaseModel):
    profile_id: int
    note: str | None = Field(default=None, max_length=300)
    mode: PlanMode = PlanMode.full


@router.post("/meal-plans", response_model=MealPlan)
def create_meal_plan(body: MealPlanIn, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    p, t = _ready_profile(s, body.profile_id)
    with track_llm(s) as log:
        try:
            plan = MealPlanPipeline(svc).generate(s, p, t, note=body.note, mode=body.mode)
        except PlanningError as e:
            raise HTTPException(422, str(e))
        except LLMError as e:
            raise llm_fail(e)
        log.plan_id = plan.id
    return plan


@router.get("/meal-plans/{plan_id}", response_model=MealPlan)
def get_meal_plan(plan_id: str, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    plans = PlanRepository(s, svc.catalog)
    plan = plans.load_meal_plan(plan_id)
    if plan is None:
        raise not_found("thực đơn")
    plan.target = ProfileRepository(s).get_target(plan.profile_id)
    return plan


# ====================================================================== lịch tập (UC03)


class WorkoutIn(BaseModel):
    profile_id: int
    note: str | None = Field(default=None, max_length=300)


@router.post("/workout-plans", response_model=WorkoutPlan)
def create_workout_plan(body: WorkoutIn, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    p, _ = _ready_profile(s, body.profile_id)
    with track_llm(s):
        return WorkoutPipeline(svc).generate(s, p, note=body.note)


@router.get("/workout-plans/{plan_id}", response_model=WorkoutPlan)
def get_workout_plan(plan_id: str, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    plan = PlanRepository(s, svc.catalog).load_workout_plan(plan_id)
    if plan is None:
        raise not_found("lịch tập")
    return plan


# ====================================================================== trò chuyện (UC04)


class ChatIn(BaseModel):
    profile_id: int
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=500)


class ChatOut(BaseModel):
    conversation_id: str
    reply: str
    actions: list[dict] = []
    meal_plan_id: str | None = None
    workout_plan_id: str | None = None
    grounded: bool = True


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    _ready_profile(s, body.profile_id)
    with track_llm(s) as log:
        r = PlanAgent(svc).handle(s, body.profile_id, body.conversation_id, body.message.strip())
        log.conversation_id = r.conversation_id
    return ChatOut(conversation_id=r.conversation_id, reply=r.reply, actions=r.actions, meal_plan_id=r.meal_plan_id,
                   workout_plan_id=r.workout_plan_id, grounded=r.grounded)


class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str | None = None
    actions: list[dict] = []
    grounded: bool | None = None
    created_at: str


@router.get("/chat/{conversation_id}", response_model=list[ChatMessageOut])
def chat_history(conversation_id: str, s: Session = Depends(get_session)):
    conv = ConversationRepository(s).get(conversation_id)
    if conv is None:
        raise not_found("hội thoại")
    out: list[ChatMessageOut] = []
    pending: list[dict] = []
    for m in conv.messages:
        if m.role == "tool":
            res = m.tool_result or {}
            pending.append({"tool": m.tool_name, "args": m.tool_args, "status": res.get("status"),
                            "message": res.get("message")})
            continue
        out.append(ChatMessageOut(id=m.id, role=m.role, content=m.content,
                                  actions=pending if m.role == "assistant" else [], grounded=m.grounded,
                                  created_at=m.created_at.isoformat()))
        if m.role == "assistant":
            pending = []
    return out


# ====================================================================== trợ lý hỏi – đáp (RAG)


class AskIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    profile_id: int | None = None
    conversation_id: str | None = None


class SourceOut(BaseModel):
    id: str
    kind: str
    title: str
    score: float
    name_en: str | None = None
    image_urls: list[str] = []
    video_url: str | None = None


class AskOut(BaseModel):
    conversation_id: str
    intent: str
    reply: str
    actions: list[dict] = []
    sources: list[SourceOut] = []
    grounded: bool | None = None
    profile: ProfileOut | None = None
    meal_plan_id: str | None = None
    workout_plan_id: str | None = None
    followups: list[str] = []
    meal: dict | None = None


MAX_IMAGE_CHARS = 4_000_000  # data URL base64 ≈ 3 MB ảnh; giao diện đã thu ảnh về 1024 px trước khi gửi
IMAGE_URL = re.compile(r"^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$")


class PhotoIn(BaseModel):
    image: str = Field(min_length=100, max_length=MAX_IMAGE_CHARS)
    note: str = Field(default="", max_length=300)
    meal_type: str | None = None  # breakfast | lunch | dinner | snack; trống thì đoán theo giờ
    hour: int | None = Field(default=None, ge=0, le=23)  # giờ địa phương của người dùng
    profile_id: int | None = None
    conversation_id: str | None = None


@router.post("/ask", response_model=AskOut)
def ask(body: AskIn, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    """Điểm vào duy nhất của khung trợ lý: chỉ chạy khi người dùng hỏi."""
    msg = body.message.strip()
    if not msg:
        raise HTTPException(422, "Câu hỏi không được để trống.")
    with track_llm(s) as log:
        try:
            r = AssistantService(svc).handle(s, msg, body.profile_id, body.conversation_id)
        except LLMError as e:
            raise llm_fail(e)
        log.conversation_id = r.conversation_id
    return _ask_out(r, s, svc)


def _ask_out(r, s: Session, svc: Services) -> AskOut:
    profile = None
    if r.profile_result is not None:
        profile = _profile_out(r.profile_result)
    elif r.profile_id:
        profile = get_profile(r.profile_id, s, svc)
    if profile is not None:
        profile.meal_plan_id, profile.workout_plan_id = r.meal_plan_id, r.workout_plan_id
    return AskOut(conversation_id=r.conversation_id, intent=r.intent, reply=r.reply, actions=r.actions,
                  sources=[SourceOut(**x) for x in r.sources], grounded=r.grounded, profile=profile,
                  meal_plan_id=r.meal_plan_id, workout_plan_id=r.workout_plan_id, followups=r.followups,
                  meal=r.meal)


@router.post("/meal-photo", response_model=AskOut)
def meal_photo(body: PhotoIn, s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    """Ảnh bữa ăn → LLM thị giác nhận món → RAG ánh xạ mã món → code tính kcal → lời khuyên theo mục tiêu."""
    if not IMAGE_URL.match(body.image):
        raise HTTPException(422, "Ảnh phải là JPEG, PNG hoặc WebP dạng data URL base64.")
    with track_llm(s) as log:
        try:
            r = AssistantService(svc).handle_photo(s, body.image, body.note.strip(), body.meal_type, body.hour,
                                                   body.profile_id, body.conversation_id)
        except LLMError as e:
            raise llm_fail(e)
        log.conversation_id = r.conversation_id
    return _ask_out(r, s, svc)


@router.get("/rag/search")
def rag_search(q: str, k: int = 5, kind: str | None = None, svc: Services = Depends(get_services)):
    """Xem trực tiếp kết quả truy xuất (gỡ lỗi, đánh giá)."""
    c = parse_query(q)
    allowed = RagQA(svc).allowed_ids(c, None)
    hits = svc.retriever.search(q, k=min(k, 20), kind=kind or c.kind, allowed_ids=allowed)
    return {"query": q, "constraints": c.describe(), "embedder": svc.retriever.embedder.name,
            "hits": [h.__dict__ for h in hits]}


# ====================================================================== hệ thống


@router.get("/health")
def health(s: Session = Depends(get_session), svc: Services = Depends(get_services)):
    s.execute(select(1))
    return {"status": "ok", "llm": {"provider": svc.llm.provider, "model": svc.llm.model},
            "catalog": {"dishes": len(svc.catalog.dishes), "exercises": len(svc.catalog.exercises)},
            "rag": {"embedder": svc.retriever.embedder.name, "store": svc.retriever.store.name,
                    "documents": svc.retriever.store.count()}}


@router.get("/llm-calls")
def llm_calls(limit: int = 30, s: Session = Depends(get_session)):
    rows = s.scalars(select(LLMCallRow).order_by(LLMCallRow.id.desc()).limit(min(limit, 200))).all()
    agg = s.execute(select(func.count(), func.coalesce(func.sum(LLMCallRow.input_tokens), 0),
                           func.coalesce(func.sum(LLMCallRow.output_tokens), 0))).one()
    return {
        "total_calls": agg[0], "input_tokens": agg[1], "output_tokens": agg[2],
        "recent": [{"id": r.id, "step": r.step, "provider": r.provider, "model": r.model,
                    "input_tokens": r.input_tokens, "output_tokens": r.output_tokens, "latency_ms": r.latency_ms,
                    "cache_hit": r.cache_hit, "success": r.success, "error": r.error,
                    "created_at": r.created_at.isoformat()} for r in rows],
    }


@router.get("/catalog/dishes")
def list_dishes(svc: Services = Depends(get_services)):
    return [d.model_dump(mode="json") for d in svc.catalog.all_dishes()]


__all__ = ["router", "ChatMessageRow"]
