"""Các công cụ của agent. Mỗi công cụ chỉ ủy quyền cho pipeline có sẵn; không chứa logic dinh dưỡng."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.text import fmt_num
from app.db.repos import PlanRepository, ProfileRepository
from app.models.enums import MEAL_LABELS_VI, MealType
from app.pipeline.meal_plan import MealPlanPipeline, PlanningError
from app.pipeline.profile import ProfilePipeline, ProfileUpdateChanges
from app.pipeline.services import Services
from app.pipeline.swap import SwapError, SwapService
from app.pipeline.workout import ExerciseSubstituter, WorkoutPipeline

DAY_NAMES = {1: "Thứ Hai", 2: "Thứ Ba", 3: "Thứ Tư", 4: "Thứ Năm", 5: "Thứ Sáu", 6: "Thứ Bảy", 7: "Chủ nhật"}
FIELD_VI = {
    "goal": "mục tiêu", "weight_kg": "cân nặng", "sessions_per_week": "số buổi tập/tuần", "equipment": "dụng cụ",
    "level": "trình độ", "meals_per_day": "số bữa/ngày", "allergens": "dị ứng", "excluded_tags": "món không ăn",
    "budget_vnd_per_day": "ngân sách/ngày", "target_weight_kg": "cân nặng mục tiêu",
}
GOAL_VI = {"lose_fat": "giảm mỡ", "maintain": "giữ cân", "gain_muscle": "tăng cơ"}


def inline_refs(schema: dict) -> dict:
    """Thay $ref bằng định nghĩa thật (một số API không hỗ trợ $defs trong tham số công cụ)."""
    defs = schema.pop("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                name = node["$ref"].split("/")[-1]
                merged = {**walk(dict(defs[name])), **{k: v for k, v in node.items() if k != "$ref"}}
                merged.pop("title", None)
                return merged
            return {k: walk(v) for k, v in node.items() if k != "title"}
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node

    return walk(schema)


DAY_DESC = ("Ngày trong tuần, số 1–7: 1 = Thứ Hai, 2 = Thứ Ba, 3 = Thứ Tư, 4 = Thứ Năm, 5 = Thứ Sáu, "
            "6 = Thứ Bảy, 7 = Chủ nhật. Người Việt nói 'thứ N' thì day = N − 1 ('thứ 3' → 2); 'chủ nhật' → 7.")


class ToolResult(BaseModel):
    status: Literal["ok", "refused", "error"]
    data: dict[str, Any] = {}
    message: str = ""


@dataclass
class ToolContext:
    session: Session
    svc: Services
    profile_id: int
    meal_plan_id: str | None = None
    workout_plan_id: str | None = None
    changed: dict[str, Any] = field(default_factory=dict)
    target_before: Any = None

    @property
    def profiles(self) -> ProfileRepository:
        return ProfileRepository(self.session)

    @property
    def plans(self) -> PlanRepository:
        return PlanRepository(self.session, self.svc.catalog)


class Tool(ABC):
    name: str
    description: str
    args_model: type[BaseModel]

    def schema(self) -> dict:
        params = inline_refs(self.args_model.model_json_schema())
        params.pop("title", None)
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                 "parameters": params}}

    @abstractmethod
    def run(self, ctx: ToolContext, args: BaseModel) -> ToolResult: ...


# ------------------------------------------------------------------ helpers


def target_dict(t) -> dict:
    return {"kcal": round(t.kcal), "protein_g": round(t.protein_g), "carb_g": round(t.carb_g),
            "fat_g": round(t.fat_g), "tdee": round(t.tdee)}


def day_brief(d) -> str:
    return (f"{DAY_NAMES[d.day]} (ngày {d.day}): {fmt_num(d.totals.kcal)} kcal, đạm {fmt_num(d.totals.protein_g)} g, "
            f"tinh bột {fmt_num(d.totals.carb_g)} g, béo {fmt_num(d.totals.fat_g)} g")


def meal_brief(m) -> str:
    items = ", ".join(f"{i.name} ×{i.servings:g} ({fmt_num(i.kcal)} kcal)" for i in m.items)
    return f"{MEAL_LABELS_VI[m.meal]}: {items} → {fmt_num(m.totals.kcal)} kcal"


# ------------------------------------------------------------------ 1. xem tổng quan


class OverviewArgs(BaseModel):
    day: int | None = Field(default=None, ge=1, le=7, description=DAY_DESC + " Bỏ trống để xem cả tuần.")


class GetPlanOverviewTool(Tool):
    name = "get_plan_overview"
    description = ("Xem số liệu thực đơn và lịch tập hiện tại (lấy từ cơ sở dữ liệu). Dùng khi cần giải thích "
                   "hoặc trả lời câu hỏi có con số. Có thể chỉ định một ngày.")
    args_model = OverviewArgs

    def run(self, ctx: ToolContext, args: OverviewArgs) -> ToolResult:
        t = ctx.profiles.get_target(ctx.profile_id)
        data: dict[str, Any] = {"target": target_dict(t) if t else None}
        lines = []
        if t:
            lines.append(f"Mục tiêu: {fmt_num(t.kcal)} kcal/ngày (đạm {fmt_num(t.protein_g)} g, tinh bột "
                         f"{fmt_num(t.carb_g)} g, béo {fmt_num(t.fat_g)} g).")
        plan = ctx.plans.load_meal_plan(ctx.meal_plan_id, t) if ctx.meal_plan_id else None
        if plan:
            days = [d for d in plan.days if args.day is None or d.day == args.day]
            data["meal_plan"] = {
                "id": plan.id,
                "days": [{"day": d.day, "kcal": round(d.totals.kcal), "protein_g": round(d.totals.protein_g),
                          "carb_g": round(d.totals.carb_g), "fat_g": round(d.totals.fat_g),
                          "meals": [{"meal": m.meal.value, "kcal": round(m.totals.kcal),
                                     "items": [{"name": i.name, "servings": i.servings, "kcal": round(i.kcal),
                                                "carb_g": round(i.carb_g), "protein_g": round(i.protein_g)}
                                               for i in m.items]} for m in d.meals]}
                         for d in days],
            }
            for d in days:
                lines.append(day_brief(d) + ".")
                if args.day is not None:
                    lines += [" - " + meal_brief(m) for m in d.meals]
        else:
            lines.append("Chưa có thực đơn.")
        wp = ctx.plans.load_workout_plan(ctx.workout_plan_id) if ctx.workout_plan_id else None
        if wp:
            sess = [x for x in wp.sessions if args.day is None or x.session_day == args.day]
            data["workout_plan"] = {"id": wp.id, "split": wp.split_type, "sessions": [
                {"day": x.session_day, "focus": x.focus,
                 "exercises": [{"id": i.exercise_id, "name": i.name_vi, "sets": i.sets, "reps": i.reps}
                               for i in x.items]} for x in sess]}
            if sess:
                for x in sess:
                    lines.append(f"Buổi tập {DAY_NAMES[x.session_day]}: {x.focus} – "
                                 + ", ".join(i.name_vi for i in x.items) + ".")
            elif args.day is not None:
                lines.append(f"{DAY_NAMES[args.day]} là ngày nghỉ tập.")
        return ToolResult(status="ok", data=data, message="\n".join(lines))


# ------------------------------------------------------------------ 2. cập nhật hồ sơ


class UpdateProfileArgs(BaseModel):
    changes: ProfileUpdateChanges = Field(description=(
        "Các trường cần đổi. goal ∈ {lose_fat, maintain, gain_muscle}; equipment ⊂ {bodyweight, dumbbell, barbell, "
        "machine, cable, band, kettlebell}; level ∈ {beginner, intermediate, advanced}; allergens ⊂ {seafood, "
        "shellfish, fish, peanut, tree_nut, egg, milk, soy, gluten} (danh sách ĐẦY ĐỦ sau khi đổi); excluded_tags ⊂ "
        "{pork, beef, chicken, duck, organ, fried, spicy, noodle, rice, soup}; target_kcal chỉ dùng khi người dùng "
        "đòi một mức kcal cụ thể."))


class UpdateProfileTool(Tool):
    name = "update_profile"
    description = ("Cập nhật hồ sơ (số buổi tập, cân nặng, mục tiêu, dị ứng, món không ăn, dụng cụ, số bữa...). "
                   "Hệ thống chạy lại sàng lọc an toàn và tính lại mục tiêu dinh dưỡng; có thể trả status refused.")
    args_model = UpdateProfileArgs

    def __init__(self, pipeline: ProfilePipeline):
        self.pipeline = pipeline

    def run(self, ctx: ToolContext, args: UpdateProfileArgs) -> ToolResult:
        ctx.target_before = ctx.profiles.get_target(ctx.profile_id)
        status, res, changed = self.pipeline.update(ctx.session, ctx.profile_id, args.changes)
        if status != "ok":
            return ToolResult(status=status, data={"code": res.code}, message=res.reason)
        t = res.target
        p = res.profile
        if not changed:
            return ToolResult(status="ok", data={"target": target_dict(t) if t else None},
                              message=" ".join(res.notes) or "Không có thay đổi.")
        parts = []
        for k in changed:
            v = getattr(p, k, None) if k != "target_weight_kg" else p.risk_flags.target_weight_kg
            if k == "goal":
                v = GOAL_VI.get(getattr(v, "value", v), v)
            elif isinstance(v, list):
                v = ", ".join(getattr(x, "value", x) for x in v) or "không"
            parts.append(f"{FIELD_VI.get(k, k)} = {v}")
        ctx.changed.update({k: True for k in changed})
        old = ctx.target_before
        kcal_changed = old is None or abs(old.kcal - t.kcal) >= 1
        hint = ""
        if kcal_changed and ctx.meal_plan_id:
            hint = " Mục tiêu kcal đã thay đổi nên cần lập lại thực đơn (regenerate_meal_plan)."
        return ToolResult(status="ok", data={"changed": changed, "target": target_dict(t),
                                             "previous_target_kcal": round(old.kcal) if old else None,
                                             "meal_plan_outdated": bool(hint)}, message=(
            f"Đã cập nhật hồ sơ: {'; '.join(parts)}. Mục tiêu mới: {fmt_num(t.kcal)} kcal/ngày "
            f"(đạm {fmt_num(t.protein_g)} g, tinh bột {fmt_num(t.carb_g)} g, béo {fmt_num(t.fat_g)} g).{hint}"))


# ------------------------------------------------------------------ 3. lập lại thực đơn


class NoteArgs(BaseModel):
    note: str | None = Field(default=None, max_length=300, description="Ghi chú mong muốn của người dùng (tùy chọn).")


class RegenerateMealPlanTool(Tool):
    name = "regenerate_meal_plan"
    description = "Lập lại thực đơn 7 ngày theo hồ sơ hiện tại (qua pipeline có kiểm tra). Tạo phiên bản mới."
    args_model = NoteArgs

    def __init__(self, pipeline: MealPlanPipeline):
        self.pipeline = pipeline

    def run(self, ctx: ToolContext, args: NoteArgs) -> ToolResult:
        p = ctx.profiles.get(ctx.profile_id)
        t = ctx.profiles.get_target(ctx.profile_id)
        if p is None or t is None:
            return ToolResult(status="error", message="Hồ sơ chưa có mục tiêu dinh dưỡng.")
        try:
            plan = self.pipeline.generate(ctx.session, p, t, note=args.note)
        except PlanningError as e:
            return ToolResult(status="refused", message=str(e))
        ctx.meal_plan_id = plan.id
        kcals = [round(d.totals.kcal) for d in plan.days]
        msg = (f"Đã lập thực đơn mới: 7 ngày, {plan.distinct_dishes} món khác nhau, mỗi ngày "
               f"{fmt_num(min(kcals))}–{fmt_num(max(kcals))} kcal (mục tiêu {fmt_num(t.kcal)} kcal).")
        if plan.report and not plan.report.valid:
            msg += " Lưu ý: còn ngày chưa đạt yêu cầu, xem cảnh báo trong thực đơn."
        return ToolResult(status="ok", data=MealPlanPipeline.summary(plan) | {"target_kcal": round(t.kcal)},
                          message=msg)


# ------------------------------------------------------------------ 4. đổi món


class SwapArgs(BaseModel):
    day: int = Field(ge=1, le=7, description=DAY_DESC)
    meal: MealType
    request: str = Field(min_length=1, max_length=300, description="Yêu cầu đổi món, nguyên văn của người dùng.")


class SwapMealTool(Tool):
    name = "swap_meal"
    description = "Đổi một bữa của một ngày theo yêu cầu tự do; hệ thống giữ tổng kcal và đạm của ngày trong biên mục tiêu."
    args_model = SwapArgs

    def __init__(self, service: SwapService):
        self.service = service

    def run(self, ctx: ToolContext, args: SwapArgs) -> ToolResult:
        if not ctx.meal_plan_id:
            return ToolResult(status="error", message="Chưa có thực đơn để đổi món.")
        p = ctx.profiles.get(ctx.profile_id)
        t = ctx.profiles.get_target(ctx.profile_id)
        try:
            new, reason = self.service.swap(ctx.session, ctx.meal_plan_id, args.day, args.meal, args.request, p, t)
        except SwapError as e:
            return ToolResult(status="error", message=str(e))
        ctx.meal_plan_id = new.id
        d = next(x for x in new.days if x.day == args.day)
        m = next(x for x in d.meals if x.meal == args.meal)
        return ToolResult(status="ok", data={
            "meal_plan_id": new.id, "day": args.day, "meal": args.meal.value,
            "items": [{"name": i.name, "servings": i.servings, "kcal": round(i.kcal)} for i in m.items],
            "meal_kcal": round(m.totals.kcal), "day_kcal": round(d.totals.kcal), "target_kcal": round(t.kcal),
            "note": reason,
        }, message=(f"Đã đổi {MEAL_LABELS_VI[args.meal].lower()} {DAY_NAMES[args.day]} (CHỈ các món sau, không có món nào khác): "
                    + ", ".join(f"{i.name} ×{i.servings:g} ({fmt_num(i.kcal)} kcal)" for i in m.items)
                    + f". Tổng ngày: {fmt_num(d.totals.kcal)} kcal (mục tiêu {fmt_num(t.kcal)} kcal). {reason}"))


# ------------------------------------------------------------------ 5. lập lại lịch tập


class RegenerateWorkoutPlanTool(Tool):
    name = "regenerate_workout_plan"
    description = "Lập lại lịch tập tuần theo hồ sơ hiện tại (số buổi, dụng cụ, trình độ)."
    args_model = NoteArgs

    def __init__(self, pipeline: WorkoutPipeline):
        self.pipeline = pipeline

    def run(self, ctx: ToolContext, args: NoteArgs) -> ToolResult:
        p = ctx.profiles.get(ctx.profile_id)
        plan = self.pipeline.generate(ctx.session, p, note=args.note)
        ctx.workout_plan_id = plan.id
        if not plan.sessions:
            return ToolResult(status="ok", data={"workout_plan_id": plan.id, "sessions": 0},
                              message=plan.issues[0] if plan.issues else "Không có buổi tập.")
        split_vi = {"full_body": "toàn thân", "upper_lower": "thân trên/thân dưới", "ppl": "đẩy/kéo/chân"}
        sess = "; ".join(f"{DAY_NAMES[x.session_day]}: {x.focus} ({len(x.items)} bài)" for x in plan.sessions)
        return ToolResult(status="ok", data={
            "workout_plan_id": plan.id, "split": plan.split_type, "sessions": len(plan.sessions),
            "days": [x.session_day for x in plan.sessions]},
            message=f"Đã lập lịch tập mới {len(plan.sessions)} buổi/tuần, kiểu {split_vi[plan.split_type]}: {sess}.")


# ------------------------------------------------------------------ 6. thay bài


class ReplaceExerciseArgs(BaseModel):
    session_day: int = Field(ge=1, le=7, description=DAY_DESC)
    exercise_id: str = Field(description="Mã bài cần thay (xem bằng get_plan_overview).")
    request: str = Field(min_length=1, max_length=300)


class ReplaceExerciseTool(Tool):
    name = "replace_exercise"
    description = "Thay một bài trong lịch tập bằng bài cùng nhóm cơ, cùng dụng cụ (hoặc giảm số lần) theo yêu cầu."
    args_model = ReplaceExerciseArgs

    def __init__(self, substituter: ExerciseSubstituter):
        self.substituter = substituter

    def run(self, ctx: ToolContext, args: ReplaceExerciseArgs) -> ToolResult:
        if not ctx.workout_plan_id:
            return ToolResult(status="error", message="Chưa có lịch tập.")
        p = ctx.profiles.get(ctx.profile_id)
        new, msg = self.substituter.replace_in_plan(ctx.session, p, ctx.workout_plan_id, args.session_day,
                                                    args.exercise_id, args.request)
        if new is None:
            return ToolResult(status="error", message=msg)
        ctx.workout_plan_id = new.id
        return ToolResult(status="ok", data={"workout_plan_id": new.id}, message=msg)
