"""AssistantService: điểm vào duy nhất của khung trợ lý (POST /api/ask).

Chỉ chạy khi người dùng gửi câu hỏi. Mỗi câu hỏi được phân loại (IntentRouter) rồi chuyển tới:
  profile / profile_answer → ProfilePipeline (UC01)
  plan_create              → MealPlanPipeline + WorkoutPipeline (UC02), chỉ khi người dùng yêu cầu
  plan_adjust              → PlanAgent gọi công cụ (UC03)
  knowledge                → RagQA: truy xuất + LLM trả lời có nguồn
  refuse_* / off_topic     → câu từ chối cố định, không gọi LLM
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agent.agent import PlanAgent
from app.core.text import fmt_num
from app.db.repos import ConversationRepository, PlanRepository, ProfileRepository
from app.llm.base import LLMError
from app.models.schemas import MealPlan, WorkoutPlan
from app.models.enums import MealType
from app.pipeline.meal_photo import MealPhotoPipeline, guess_meal
from app.pipeline.meal_plan import MealPlanPipeline, PlanningError
from app.pipeline.profile import ProfilePipeline, ProfileResult
from app.pipeline.router import REPLIES, Intent, classify, resolve_llm_intent
from app.pipeline.services import Services
from app.pipeline.workout import WorkoutPipeline
from app.rag.documents import MEAL_VI
from app.rag.qa import RagQA

GOAL_VI = {"lose_fat": "giảm mỡ", "maintain": "giữ cân", "gain_muscle": "tăng cơ"}
DAY_SHORT = ["", "T2", "T3", "T4", "T5", "T6", "T7", "CN"]


@dataclass
class AskResult:
    conversation_id: str
    intent: str
    reply: str
    actions: list[dict] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    grounded: bool | None = None
    profile_id: int | None = None
    profile_result: ProfileResult | None = None
    meal_plan_id: str | None = None
    workout_plan_id: str | None = None
    query: str = ""
    followups: list[str] = field(default_factory=list)
    meal: dict | None = None  # kết quả phân tích ảnh bữa ăn


class IntentOut(BaseModel):
    intent: str


def profile_reply(r: ProfileResult) -> str:
    p = r.profile
    if r.refusal:
        return f"{r.refusal.reason}\n\nBạn có thể mô tả lại nếu có thông tin khác."
    if r.question:
        return r.question
    t = r.target
    who = ", ".join(x for x in [f"{p.age} tuổi" if p.age else "", "nam" if p.sex and p.sex.value == "male" else "nữ",
                                f"{p.weight_kg:g} kg" if p.weight_kg else "",
                                f"{p.height_cm:g} cm" if p.height_cm else ""] if x)
    lines = [f"Mình đã lưu hồ sơ: {who}, mục tiêu {GOAL_VI.get(p.goal.value, '') if p.goal else ''}, "
             f"tập {p.sessions_per_week} buổi/tuần."]
    if t:
        lines.append(f"Mục tiêu mỗi ngày (tính bằng công thức): {fmt_num(t.kcal)} kcal, đạm {fmt_num(t.protein_g)} g, "
                     f"tinh bột {fmt_num(t.carb_g)} g, chất béo {fmt_num(t.fat_g)} g.")
        if t.clamped:
            lines.append("Mình đã nâng mức kcal lên ngưỡng an toàn tối thiểu.")
    lines.append("Khi cần, bạn cứ hỏi, ví dụ: “lập kế hoạch tuần cho mình”, “bữa sáng nào nhiều đạm?”.")
    return "\n".join(lines)


def plan_reply(meal: MealPlan | None, workout: WorkoutPlan | None, errors: list[str]) -> str:
    lines = []
    if meal:
        t = meal.target
        ok = sum(1 for d in meal.days if t and t.kcal * 0.9 <= d.totals.kcal <= t.kcal * 1.1)
        lines.append(f"• Thực đơn 7 ngày: {ok}/7 ngày trong khoảng ±10% kcal, {meal.distinct_dishes} món khác nhau.")
    if workout:
        days = ", ".join(DAY_SHORT[x.session_day] for x in workout.sessions)
        lines.append(f"• Lịch tập: {len(workout.sessions)} buổi/tuần" + (f" ({days})." if days else "."))
    lines += [f"• Chưa lập được {e}" for e in errors]
    head = "Kế hoạch tuần của bạn đã xong, xem chi tiết ở bảng bên phải:" if (meal or workout) \
        else "Mình chưa lập được kế hoạch:"
    tail = "\nMuốn đổi món, đổi bài tập hay số buổi tập, cứ nhắn mình." if (meal or workout) else ""
    return f"{head}\n" + "\n".join(lines) + tail


class AssistantService:
    def __init__(self, svc: Services):
        self.svc = svc

    def handle(self, s: Session, message: str, profile_id: int | None, conversation_id: str | None) -> AskResult:
        profiles = ProfileRepository(s)
        plans = PlanRepository(s, self.svc.catalog)
        p = profiles.get(profile_id) if profile_id else None
        if p is None:
            profile_id = None
        status = p.status.value if p else None
        has_plan = bool(p and (plans.latest_meal_plan_id(p.id) or plans.latest_workout_plan_id(p.id)))
        intent = classify(message, status, has_plan)
        if intent == Intent.knowledge:
            # Luật chỉ chắc chắn với các mẫu câu rõ ràng; câu còn lại để LLM phân loại (bắt các cách nói luật bỏ sót)
            intent = self._reclassify(message, status, has_plan)

        # UC03: agent tự quản lý lịch sử hội thoại của nó
        if intent == Intent.plan_adjust:
            r = PlanAgent(self.svc).handle(s, profile_id, conversation_id, message)
            return AskResult(conversation_id=r.conversation_id, intent=intent, reply=r.reply, actions=r.actions,
                             grounded=r.grounded, profile_id=profile_id, meal_plan_id=r.meal_plan_id,
                             workout_plan_id=r.workout_plan_id)

        convs = ConversationRepository(s)
        conv = convs.get_or_create(conversation_id, profile_id)
        convs.add(conv.id, "user", message)
        res = AskResult(conversation_id=conv.id, intent=intent, reply="", profile_id=profile_id, query=message)

        if intent in REPLIES:
            res.reply = REPLIES[intent]
        elif intent in (Intent.profile, Intent.profile_answer):
            pipe = ProfilePipeline(self.svc)
            r = pipe.answer(s, profile_id, message) if intent == Intent.profile_answer else pipe.create(s, message)
            res.profile_result, res.profile_id = r, r.profile.id
            conv.profile_id = r.profile.id
            res.reply = profile_reply(r)
        elif intent == Intent.plan_create:
            self._plan(s, p, res)
        else:
            self._knowledge(self._rag(s, message, p), p, res)

        for a in res.actions:
            convs.add(conv.id, "tool", None, tool_name=a["tool"], tool_args=a["args"],
                      tool_result={"status": a["status"], "message": a["message"], "sources": res.sources})
        convs.add(conv.id, "assistant", res.reply, grounded=res.grounded)
        if res.profile_id:
            res.meal_plan_id = res.meal_plan_id or plans.latest_meal_plan_id(res.profile_id)
            res.workout_plan_id = res.workout_plan_id or plans.latest_workout_plan_id(res.profile_id)
        return res

    # ---------------------------------------------------------------- ảnh bữa ăn
    def handle_photo(self, s: Session, image_url: str, note: str, meal_type: str | None, hour: int | None,
                     profile_id: int | None, conversation_id: str | None) -> AskResult:
        profiles = ProfileRepository(s)
        p = profiles.get(profile_id) if profile_id else None
        if p is not None and p.status.value != "ok":
            p = None
        t = profiles.get_target(p.id) if p else None
        meal = MealType(meal_type) if meal_type in MealType._value2member_map_ else guess_meal(hour if hour is not None else 12)

        convs = ConversationRepository(s)
        conv = convs.get_or_create(conversation_id, p.id if p else None)
        convs.add(conv.id, "user", f"[Ảnh {MEAL_VI[meal.value]}] {note}".strip())
        r = MealPhotoPipeline(self.svc).run(image_url, note, meal, p, t)
        a = r.analysis
        known = [x for x in a.items if x.dish_id]
        res = AskResult(conversation_id=conv.id, intent="meal_photo", reply=r.advice, profile_id=p.id if p else None,
                        grounded=r.grounded if known else None, followups=r.followups, meal=a.model_dump(mode="json"))
        res.actions.append({"tool": "analyze_meal_photo", "args": {"meal": meal.value, "note": note},
                            "status": "ok" if known else "refused",
                            "message": (f"Nhận {len(a.items)} món, khớp dữ liệu {len(known)} món: "
                                        + ", ".join(f"{x.detected} → {x.dish_id or 'chưa có'}" for x in a.items))
                            if a.items else "Không nhận ra món ăn."})
        by_id = {x.dish_id: x for x in known}
        res.sources = [{"id": i, "kind": "dish", "title": by_id[i].dish_name, "score": round(by_id[i].confidence, 2)}
                       for i in by_id]
        convs.add(conv.id, "tool", None, tool_name="analyze_meal_photo", tool_args=res.actions[0]["args"],
                  tool_result={"status": res.actions[0]["status"], "analysis": res.meal})
        convs.add(conv.id, "assistant", res.reply, grounded=res.grounded)
        if p:
            plans = PlanRepository(s, self.svc.catalog)
            res.meal_plan_id, res.workout_plan_id = plans.latest_meal_plan_id(p.id), plans.latest_workout_plan_id(p.id)
        return res

    # ---------------------------------------------------------------- UC02, chỉ khi được yêu cầu
    def _plan(self, s: Session, p, res: AskResult) -> None:
        if p is None or p.status.value != "ok":
            res.reply = ("Để lập kế hoạch tuần, mình cần hồ sơ của bạn trước. Hãy mô tả: tuổi, giới tính, cân nặng, "
                         "chiều cao, mục tiêu, món không ăn được, số buổi tập mỗi tuần và dụng cụ.")
            return
        t = ProfileRepository(s).get_target(p.id)
        meal = workout = None
        errors: list[str] = []
        try:
            meal = MealPlanPipeline(self.svc).generate(s, p, t)
            res.actions.append({"tool": "create_meal_plan", "args": {}, "status": "ok",
                                "message": f"Đã lập thực đơn 7 ngày ({meal.distinct_dishes} món)."})
        except (PlanningError, LLMError) as e:
            errors.append(f"thực đơn: {str(e)[:150]}")
            res.actions.append({"tool": "create_meal_plan", "args": {}, "status": "error", "message": str(e)[:200]})
        try:
            workout = WorkoutPipeline(self.svc).generate(s, p)
            res.actions.append({"tool": "create_workout_plan", "args": {}, "status": "ok",
                                "message": f"Đã lập lịch tập {len(workout.sessions)} buổi/tuần."})
        except LLMError as e:
            errors.append(f"lịch tập: {str(e)[:150]}")
            res.actions.append({"tool": "create_workout_plan", "args": {}, "status": "error", "message": str(e)[:200]})
        res.meal_plan_id = meal.id if meal else None
        res.workout_plan_id = workout.id if workout else None
        res.reply = plan_reply(meal, workout, errors)
        res.grounded = True  # mọi số trong câu trả lời do code tính

    # ---------------------------------------------------------------- RAG
    def _source(self, h) -> dict:
        """Nguồn trích dẫn; bài tập kèm ảnh / video để khung chat hiển thị minh họa."""
        src = {"id": h.id, "kind": h.kind, "title": h.title, "score": h.score}
        ex = self.svc.catalog.exercise(h.id) if h.kind == "exercise" else None
        if ex is not None:
            src.update(name_en=ex.name_en, image_urls=ex.image_urls or ([ex.image_url] if ex.image_url else []),
                       video_url=ex.video_url)
        return src

    def _rag(self, s: Session, message: str, p):
        t = ProfileRepository(s).get_target(p.id) if p else None
        try:
            return RagQA(self.svc, top_k=self.svc.rag_top_k).answer(message, p, t)
        except LLMError:
            return None

    def _reclassify(self, message: str, status: str | None, has_plan: bool) -> Intent:
        system, user = self.svc.prompts.render("classify_intent", message=message)
        try:
            out = self.svc.llm.structured("classify_intent", system, user, IntentOut, context={"message": message},
                                          temperature=0.0)
        except LLMError:
            return Intent.knowledge
        return resolve_llm_intent(out.intent, status, has_plan)

    def _knowledge(self, qa, p, res: AskResult) -> None:
        if qa is None:
            res.reply = "Dịch vụ LLM đang gặp lỗi, bạn thử lại sau nhé."
            return
        message = res.query
        by_id = {h.id: h for h in qa.hits}
        res.reply = qa.reply
        res.followups = qa.followups
        res.grounded = qa.grounded if qa.found else None
        res.sources = [self._source(by_id[i]) for i in qa.sources if i in by_id]
        found = ", ".join(h.title for h in qa.hits) or "không có tài liệu đủ liên quan"
        res.actions.append({"tool": "search_knowledge",
                            "args": {"query": message, **({"filters": qa.constraints} if qa.constraints else {}),
                                     "profile_filter": p is not None},
                            "status": "ok" if qa.hits else "refused",
                            "message": f"Truy xuất {len(qa.hits)} tài liệu: {found}."})
