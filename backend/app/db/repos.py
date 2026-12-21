"""Các repository: chuyển đổi giữa bảng SQLAlchemy và Pydantic model."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.catalog import CatalogStore
from app.db.tables import (
    ChatMessageRow,
    ConversationRow,
    EvalRunRow,
    LLMCallRow,
    MealPlanItemRow,
    MealPlanRow,
    NutritionTargetRow,
    PlanViolationRow,
    ProfileRow,
    WorkoutItemRow,
    WorkoutPlanRow,
)
from app.models.enums import MealType
from app.models.schemas import (
    MealPlan,
    NutritionTarget,
    PlanDay,
    PlanItem,
    PlanMeal,
    RiskFlags,
    Totals,
    UserProfile,
    ValidationReport,
    Violation,
    WorkoutItem,
    WorkoutPlan,
    WorkoutSession,
)

MEAL_ORDER = {MealType.breakfast: 0, MealType.lunch: 1, MealType.snack: 2, MealType.dinner: 3}


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def sum_totals(items: list[PlanItem] | list[PlanMeal] | list) -> Totals:
    t = Totals()
    for it in items:
        src = it.totals if hasattr(it, "totals") else it
        t.kcal += src.kcal
        t.protein_g += src.protein_g
        t.carb_g += src.carb_g
        t.fat_g += src.fat_g
        t.price_vnd += src.price_vnd
    t.kcal = round(t.kcal, 1)
    t.protein_g = round(t.protein_g, 1)
    t.carb_g = round(t.carb_g, 1)
    t.fat_g = round(t.fat_g, 1)
    return t


# ================================================================ hồ sơ


class ProfileRepository:
    def __init__(self, session: Session):
        self.s = session

    @staticmethod
    def to_model(row: ProfileRow) -> UserProfile:
        return UserProfile(
            id=row.id,
            raw_text=row.raw_text or "",
            age=row.age,
            sex=row.sex,
            weight_kg=row.weight_kg,
            height_cm=row.height_cm,
            goal=row.goal,
            sessions_per_week=row.sessions_per_week,
            level=row.level,
            meals_per_day=row.meals_per_day,
            equipment=row.equipment or ["bodyweight"],
            allergens=row.allergens or [],
            excluded_tags=row.excluded_tags or [],
            budget_vnd_per_day=row.budget_vnd_per_day,
            risk_flags=RiskFlags(**(row.risk_flags or {})),
            status=row.status,
            refusal_reason=row.refusal_reason,
            followup_rounds=row.followup_rounds or 0,
        )

    def save(self, p: UserProfile, target: NutritionTarget | None = None) -> UserProfile:
        row = self.s.get(ProfileRow, p.id) if p.id else None
        if row is None:
            row = ProfileRow()
            self.s.add(row)
        data = p.model_dump(mode="json", exclude={"id"})
        for k, v in data.items():
            setattr(row, k, v)
        if target is not None:
            trow = row.target or NutritionTargetRow()
            for k, v in target.model_dump(mode="json").items():
                setattr(trow, k, v)
            row.target = trow
        elif p.status != "ok" and row.target is not None:
            row.target = None
        self.s.flush()
        p.id = row.id
        return p

    def get(self, profile_id: int) -> UserProfile | None:
        row = self.s.get(ProfileRow, profile_id)
        return self.to_model(row) if row else None

    def get_target(self, profile_id: int) -> NutritionTarget | None:
        row = self.s.scalar(select(NutritionTargetRow).where(NutritionTargetRow.profile_id == profile_id))
        if row is None:
            return None
        return NutritionTarget(
            bmr=row.bmr, tdee=row.tdee, activity_factor=row.activity_factor, kcal=row.kcal,
            protein_g=row.protein_g, carb_g=row.carb_g, fat_g=row.fat_g, clamped=row.clamped,
            notes=row.notes or [],
        )


# ================================================================ kế hoạch


class PlanRepository:
    def __init__(self, session: Session, catalog: CatalogStore):
        self.s = session
        self.catalog = catalog

    # ---------- thực đơn
    def save_meal_plan(self, plan: MealPlan, round_violations: list[tuple[int, Violation]] | None = None) -> MealPlan:
        row = MealPlanRow(
            profile_id=plan.profile_id,
            parent_plan_id=plan.parent_plan_id,
            mode=plan.mode,
            status=plan.status.value if hasattr(plan.status, "value") else plan.status,
            version=plan.version,
            repair_rounds=plan.report.repair_rounds if plan.report else 0,
            fallback_scaled=plan.report.fallback_scaled if plan.report else False,
        )
        for d in plan.days:
            for m in d.meals:
                for pos, it in enumerate(m.items):
                    row.items.append(MealPlanItemRow(
                        dish_id=it.dish_id, day=d.day, meal_type=m.meal.value, position=pos,
                        servings=it.servings, kcal=it.kcal, protein_g=it.protein_g, carb_g=it.carb_g,
                        fat_g=it.fat_g, price_vnd=it.price_vnd,
                    ))
        final_round = (plan.report.repair_rounds + (1 if plan.report.fallback_scaled else 0)) if plan.report else 0
        logged: list[tuple[int, Violation]] = list(round_violations or [])
        if plan.report:
            logged += [(final_round, v) for v in plan.report.violations]
        seen = set()
        for rnd, v in logged:
            key = (rnd, v.code, v.day, v.meal, v.message)
            if key in seen:
                continue
            seen.add(key)
            row.violations.append(PlanViolationRow(
                round=rnd, code=v.code, severity=v.severity, day=v.day,
                meal_type=v.meal.value if v.meal else None, message=v.message,
                actual=v.actual, expected=v.expected,
            ))
        self.s.add(row)
        self.s.flush()
        plan.id = row.id
        plan.created_at = _iso(row.created_at)
        return plan

    def load_meal_plan(self, plan_id: str, target: NutritionTarget | None = None) -> MealPlan | None:
        row = self.s.get(MealPlanRow, plan_id)
        if row is None:
            return None
        by_day: dict[int, dict[str, list[PlanItem]]] = defaultdict(lambda: defaultdict(list))
        for it in sorted(row.items, key=lambda r: (r.day, MEAL_ORDER[MealType(r.meal_type)], r.position)):
            dish = self.catalog.dish(it.dish_id)
            by_day[it.day][it.meal_type].append(PlanItem(
                dish_id=it.dish_id, name=dish.name if dish else it.dish_id, servings=it.servings,
                kcal=it.kcal, protein_g=it.protein_g, carb_g=it.carb_g, fat_g=it.fat_g,
                price_vnd=it.price_vnd,
            ))
        days = []
        for day in sorted(by_day):
            meals = []
            for mt in sorted(by_day[day], key=lambda m: MEAL_ORDER[MealType(m)]):
                items = by_day[day][mt]
                meals.append(PlanMeal(meal=MealType(mt), items=items, totals=sum_totals(items)))
            days.append(PlanDay(day=day, meals=meals, totals=sum_totals(meals)))
        final_round = max((v.round for v in row.violations), default=0)
        final = [v for v in row.violations if v.round == final_round]
        report = ValidationReport(
            valid=not any(v.severity == "error" for v in final),
            violations=[Violation(
                code=v.code, severity=v.severity, day=v.day,
                meal=MealType(v.meal_type) if v.meal_type else None, message=v.message,
                actual=v.actual, expected=v.expected,
            ) for v in final],
            repair_rounds=row.repair_rounds,
            fallback_scaled=row.fallback_scaled,
        )
        return MealPlan(
            id=row.id, profile_id=row.profile_id, parent_plan_id=row.parent_plan_id, version=row.version,
            mode=row.mode, status=row.status, days=days, report=report, target=target,
            distinct_dishes=len({it.dish_id for it in row.items}), created_at=_iso(row.created_at),
        )

    def latest_meal_plan_id(self, profile_id: int) -> str | None:
        return self.s.scalar(
            select(MealPlanRow.id).where(MealPlanRow.profile_id == profile_id, MealPlanRow.mode == "full")
            .order_by(MealPlanRow.created_at.desc(), MealPlanRow.version.desc()).limit(1)
        )

    # ---------- lịch tập
    def save_workout_plan(self, plan: WorkoutPlan) -> WorkoutPlan:
        row = WorkoutPlanRow(profile_id=plan.profile_id, split_type=plan.split_type, status=plan.status)
        for sess in plan.sessions:
            for pos, it in enumerate(sess.items):
                row.items.append(WorkoutItemRow(
                    exercise_id=it.exercise_id, session_day=sess.session_day, focus=sess.focus, position=pos,
                    sets=it.sets, reps=it.reps, duration_s=it.duration_s, rest_s=it.rest_s,
                ))
        self.s.add(row)
        self.s.flush()
        plan.id = row.id
        plan.created_at = _iso(row.created_at)
        return plan

    def load_workout_plan(self, plan_id: str) -> WorkoutPlan | None:
        row = self.s.get(WorkoutPlanRow, plan_id)
        if row is None:
            return None
        sessions: dict[int, WorkoutSession] = {}
        for it in sorted(row.items, key=lambda r: (r.session_day, r.position)):
            ex = self.catalog.exercise(it.exercise_id)
            sess = sessions.setdefault(it.session_day, WorkoutSession(session_day=it.session_day, focus=it.focus or "", items=[]))
            sess.items.append(WorkoutItem(
                exercise_id=it.exercise_id, name_vi=ex.name_vi if ex else it.exercise_id,
                name_en=ex.name_en if ex else it.exercise_id, primary_muscles=ex.primary_muscles if ex else [],
                equipment=ex.equipment if ex else "bodyweight", instructions_vi=ex.instructions_vi if ex else [],
                image_url=ex.image_url if ex else None, image_urls=ex.image_urls if ex else [],
                video_url=ex.video_url if ex else None, sets=it.sets, reps=it.reps, duration_s=it.duration_s,
                rest_s=it.rest_s,
            ))
        return WorkoutPlan(
            id=row.id, profile_id=row.profile_id, split_type=row.split_type, status=row.status,
            sessions=[sessions[k] for k in sorted(sessions)], created_at=_iso(row.created_at),
        )

    def latest_workout_plan_id(self, profile_id: int) -> str | None:
        return self.s.scalar(
            select(WorkoutPlanRow.id).where(WorkoutPlanRow.profile_id == profile_id)
            .order_by(WorkoutPlanRow.created_at.desc()).limit(1)
        )


# ================================================================ hội thoại


class ConversationRepository:
    def __init__(self, session: Session):
        self.s = session

    def get_or_create(self, conversation_id: str | None, profile_id: int | None) -> ConversationRow:
        if conversation_id:
            row = self.s.get(ConversationRow, conversation_id)
            if row is not None and row.profile_id is None and profile_id is not None:
                row.profile_id = profile_id  # hội thoại bắt đầu trước khi có hồ sơ
                return row
            if row is not None and row.profile_id == profile_id:
                return row
        row = ConversationRow(profile_id=profile_id)
        self.s.add(row)
        self.s.flush()
        return row

    def get(self, conversation_id: str) -> ConversationRow | None:
        return self.s.get(ConversationRow, conversation_id)

    def recent(self, conversation_id: str, limit: int = 10) -> list[ChatMessageRow]:
        rows = self.s.scalars(
            select(ChatMessageRow).where(ChatMessageRow.conversation_id == conversation_id)
            .order_by(ChatMessageRow.id.desc()).limit(limit)
        ).all()
        rows = list(reversed(rows))
        # Không bắt đầu lịch sử bằng tin nhắn tool mồ côi
        while rows and rows[0].role == "tool":
            rows.pop(0)
        return rows

    def add(self, conversation_id: str, role: str, content: str | None = None, **kw) -> ChatMessageRow:
        row = ChatMessageRow(conversation_id=conversation_id, role=role, content=content, **kw)
        self.s.add(row)
        self.s.flush()
        return row


# ================================================================ nhật ký


class LogRepository:
    def __init__(self, session: Session):
        self.s = session

    def llm_call(self, **kw) -> None:
        self.s.add(LLMCallRow(**kw))
        self.s.flush()

    def eval_run(self, **kw) -> None:
        self.s.add(EvalRunRow(**kw))
        self.s.flush()
