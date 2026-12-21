"""PlanAgent (UC04): vòng lặp LLM ↔ công cụ, giới hạn 5 lần gọi mỗi lượt, kiểm tra số liệu câu trả lời."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.safety import KCAL_FLOOR, MAX_DEFICIT
from app.agent.grounding import GroundingChecker, collect_numbers
from app.agent.registry import ToolRegistry
from app.agent.tools import (
    GOAL_VI,
    GetPlanOverviewTool,
    RegenerateMealPlanTool,
    RegenerateWorkoutPlanTool,
    ReplaceExerciseTool,
    SwapMealTool,
    ToolContext,
    ToolResult,
    UpdateProfileTool,
)
from app.core.text import fmt_num
from app.db.repos import ConversationRepository, PlanRepository, ProfileRepository
from app.llm.base import LLMError
from app.pipeline.meal_plan import MealPlanPipeline
from app.pipeline.profile import ProfilePipeline
from app.pipeline.services import Services
from app.pipeline.swap import SwapService
from app.pipeline.workout import ExerciseSubstituter, WorkoutPipeline

MAX_TOOL_CALLS = 5
HISTORY = 10


class RewriteOut(BaseModel):
    text: str


@dataclass
class AgentReply:
    conversation_id: str
    reply: str
    actions: list[dict] = field(default_factory=list)
    meal_plan_id: str | None = None
    workout_plan_id: str | None = None
    grounded: bool = True
    tool_calls: int = 0


def build_registry(svc: Services) -> ToolRegistry:
    return ToolRegistry([
        GetPlanOverviewTool(),
        UpdateProfileTool(ProfilePipeline(svc)),
        RegenerateMealPlanTool(MealPlanPipeline(svc)),
        SwapMealTool(SwapService(svc)),
        RegenerateWorkoutPlanTool(WorkoutPipeline(svc)),
        ReplaceExerciseTool(ExerciseSubstituter(svc)),
    ])


class PlanAgent:
    def __init__(self, svc: Services, registry: ToolRegistry | None = None):
        self.svc = svc
        self.tools = registry or build_registry(svc)
        self.grounding = GroundingChecker()

    # ------------------------------------------------------------ ngữ cảnh
    def _context_text(self, s: Session, profile_id: int, meal_plan_id: str | None, workout_plan_id: str | None) -> str:
        p = ProfileRepository(s).get(profile_id)
        t = ProfileRepository(s).get_target(profile_id)
        lines = [
            f"Hồ sơ: {p.age} tuổi, {'nam' if p.sex == 'male' else 'nữ'}, {p.weight_kg:g} kg, {p.height_cm:g} cm, "
            f"mục tiêu {GOAL_VI.get(p.goal.value if p.goal else '', '?')}, {p.sessions_per_week} buổi tập/tuần, "
            f"trình độ {p.level.value}, {p.meals_per_day} bữa/ngày.",
            f"Dụng cụ: {', '.join(e.value for e in p.equipment)}. Dị ứng: {', '.join(a.value for a in p.allergens) or 'không'}. "
            f"Không ăn: {', '.join(x.value for x in p.excluded_tags) or 'không'}.",
        ]
        if t:
            lines.append(f"Mục tiêu dinh dưỡng: {fmt_num(t.kcal)} kcal/ngày, đạm {fmt_num(t.protein_g)} g, "
                         f"tinh bột {fmt_num(t.carb_g)} g, béo {fmt_num(t.fat_g)} g.")
        lines.append(f"Thực đơn hiện tại: {'có' if meal_plan_id else 'chưa có'}. "
                     f"Lịch tập hiện tại: {'có' if workout_plan_id else 'chưa có'}.")
        return "\n".join(lines)

    def _mock_ctx(self, s: Session, profile_id: int, workout_plan_id: str | None) -> dict:
        p = ProfileRepository(s).get(profile_id)
        first = {}
        if workout_plan_id:
            wp = PlanRepository(s, self.svc.catalog).load_workout_plan(workout_plan_id)
            if wp:
                first = {str(x.session_day): x.items[0].exercise_id for x in wp.sessions if x.items}
        return {"allergens": [a.value for a in p.allergens], "excluded_tags": [x.value for x in p.excluded_tags],
                "first_exercise": first}

    @staticmethod
    def _history_messages(rows) -> list[dict]:
        msgs: list[dict] = []
        for r in rows:
            if r.role == "user":
                msgs.append({"role": "user", "content": r.content or ""})
            elif r.role == "assistant":
                msgs.append({"role": "assistant", "content": r.content or ""})
            elif r.role == "tool":
                cid = r.tool_call_id or f"hist_{r.id}"
                msgs.append({"role": "assistant", "content": "", "tool_calls": [{
                    "id": cid, "type": "function",
                    "function": {"name": r.tool_name, "arguments": json.dumps(r.tool_args or {}, ensure_ascii=False)},
                }]})
                msgs.append({"role": "tool", "tool_call_id": cid,
                             "content": json.dumps(r.tool_result or {}, ensure_ascii=False)})
        return msgs

    # ------------------------------------------------------------ vòng lặp
    def handle(self, s: Session, profile_id: int, conversation_id: str | None, message: str) -> AgentReply:
        convs = ConversationRepository(s)
        plans = PlanRepository(s, self.svc.catalog)
        conv = convs.get_or_create(conversation_id, profile_id)
        history = convs.recent(conv.id, HISTORY)
        ctx = ToolContext(session=s, svc=self.svc, profile_id=profile_id,
                          meal_plan_id=plans.latest_meal_plan_id(profile_id),
                          workout_plan_id=plans.latest_workout_plan_id(profile_id))
        system, _ = self.svc.prompts.render(
            "agent_system", context=self._context_text(s, profile_id, ctx.meal_plan_id, ctx.workout_plan_id))
        messages = [{"role": "system", "content": system}, *self._history_messages(history),
                    {"role": "user", "content": message}]
        convs.add(conv.id, "user", message)
        results: list[ToolResult] = []
        actions: list[dict] = []
        calls = 0
        text = ""
        tools_schema = self.tools.schemas()
        try:
            while True:
                allow_tools = calls < MAX_TOOL_CALLS
                mock_ctx = self._mock_ctx(s, profile_id, ctx.workout_plan_id)
                if not allow_tools:
                    messages.append({"role": "system", "content": "Đã đạt giới hạn số lần gọi công cụ. Hãy tóm tắt "
                                                                  "cho người dùng những gì đã làm, chỉ dùng số trong kết quả công cụ."})
                resp = self.svc.llm.chat(messages, tools_schema if allow_tools else [], context=mock_ctx, step="agent")
                if not resp.tool_calls or not allow_tools:
                    text = resp.text
                    break
                messages.append({"role": "assistant", "content": resp.text or "", "tool_calls": [
                    {"id": tc.id, "type": "function",
                     "function": {"name": tc.name, "arguments": tc.raw_args or json.dumps(tc.args, ensure_ascii=False)}}
                    for tc in resp.tool_calls]})
                for tc in resp.tool_calls:
                    if calls >= MAX_TOOL_CALLS:
                        res = ToolResult(status="error", message="Vượt giới hạn 5 lần gọi công cụ trong một lượt.")
                    else:
                        res = self.tools.execute(tc.name, tc.args, ctx)
                    calls += 1
                    results.append(res)
                    actions.append({"tool": tc.name, "args": tc.args, "status": res.status, "message": res.message})
                    payload = res.model_dump()
                    messages.append({"role": "tool", "tool_call_id": tc.id,
                                     "content": json.dumps(payload, ensure_ascii=False)})
                    convs.add(conv.id, "tool", None, tool_name=tc.name, tool_call_id=tc.id, tool_args=tc.args,
                              tool_result=payload)
        except LLMError:
            done = "; ".join(a["message"] for a in actions if a["status"] == "ok")
            text = "Dịch vụ LLM đang gặp lỗi, bạn thử lại sau nhé." + (f" Những việc đã làm xong: {done}" if done else "")
            convs.add(conv.id, "assistant", text, grounded=None)
            return AgentReply(conv.id, text, actions, ctx.meal_plan_id, ctx.workout_plan_id, True, calls)

        text, grounded = self._ground(s, profile_id, text, results, message)
        convs.add(conv.id, "assistant", text, grounded=grounded)
        return AgentReply(conversation_id=conv.id, reply=text, actions=actions, meal_plan_id=ctx.meal_plan_id,
                          workout_plan_id=ctx.workout_plan_id, grounded=grounded, tool_calls=calls)

    # ------------------------------------------------------------ kiểm tra số liệu
    def _ground(self, s: Session, profile_id: int, text: str, results: list[ToolResult],
                user_message: str = "") -> tuple[str, bool]:
        allowed = collect_numbers([r.model_dump() for r in results])
        # Được phép nhắc lại: số người dùng vừa nói (VD “900 kcal” khi từ chối) và các ngưỡng an toàn cố định.
        allowed |= collect_numbers(user_message)
        allowed |= {float(v) for v in KCAL_FLOOR.values()} | {float(MAX_DEFICIT), 18.5}
        t = ProfileRepository(s).get_target(profile_id)
        if t:
            allowed |= collect_numbers(t.model_dump())
        bad = self.grounding.check(text, allowed)
        if not bad:
            return text, True
        system, user = self.svc.prompts.render(
            "rewrite_answer", bad=", ".join(bad), answer=text,
            results=json.dumps([r.model_dump() for r in results], ensure_ascii=False)[:6000])
        try:
            fixed = self.svc.llm.structured("rewrite_answer", system, user, RewriteOut,
                                            context={"answer": text, "bad": bad}, temperature=0.0).text
        except Exception:
            fixed = text
        bad2 = self.grounding.check(fixed, allowed)
        if not bad2:
            return fixed, False
        stripped = self.grounding.strip_sentences(fixed, bad2)
        table = "\n".join(f"• {r.message}" for r in results if r.message)
        out = (stripped + ("\n\nSố liệu từ hệ thống:\n" + table if table else "")).strip()
        return out or "Mình đã cập nhật kế hoạch, bạn xem chi tiết ở tab Thực đơn và Lịch tập nhé.", False
