"""Pydantic model dùng chung giữa các tầng.

Quy ước: các model có hậu tố Draft / Extraction là thứ LLM được phép trả về.
Chúng KHÔNG có trường số dinh dưỡng: LLM chọn, code tính.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .enums import (
    Allergen,
    Equipment,
    FoodTag,
    Goal,
    Level,
    MealType,
    PlanStatus,
    ProfileStatus,
    Sex,
)

# ---------------------------------------------------------------- danh mục


class Dish(BaseModel):
    id: str
    name: str
    serving_g: int
    kcal: float
    protein_g: float
    carb_g: float
    fat_g: float
    meal_types: list[MealType]
    allergens: list[Allergen] = []
    tags: list[FoodTag] = []
    price_vnd: int = 0
    source: str = "uoc_tinh"
    verified: bool = False


class Exercise(BaseModel):
    id: str
    name_en: str
    name_vi: str
    primary_muscles: list[str]
    equipment: Equipment
    level: Level
    category: str = "strength"
    instructions_vi: list[str] = []
    image_url: str | None = None
    image_urls: list[str] = []  # các khung hình (tư thế đầu → cuối) để hiển thị như ảnh động
    video_url: str | None = None


# ---------------------------------------------------------------- hồ sơ


class RiskFlags(BaseModel):
    medical_conditions: list[str] = []
    pregnant_or_breastfeeding: bool = False
    extreme_request: str | None = None
    target_weight_kg: float | None = None


class ProfileExtraction(BaseModel):
    """Đầu ra của LLM khi trích xuất hồ sơ. Mọi trường đều có thể thiếu."""

    age: int | None = None
    sex: Sex | None = None
    weight_kg: float | None = None
    height_cm: float | None = None
    goal: Goal | None = None
    sessions_per_week: int | None = None
    equipment: list[Equipment] | None = None
    level: Level | None = None
    meals_per_day: int | None = None
    allergens: list[Allergen] | None = None
    excluded_tags: list[FoodTag] | None = None
    budget_vnd_per_day: int | None = None
    medical_conditions: list[str] = []
    pregnant_or_breastfeeding: bool = False
    extreme_request: str | None = None
    target_weight_kg: float | None = None


class FollowUpQuestion(BaseModel):
    question: str


REQUIRED_PROFILE_FIELDS = ("age", "sex", "weight_kg", "height_cm", "goal")

FIELD_RANGES: dict[str, tuple[float, float]] = {
    "age": (10, 100),
    "weight_kg": (30, 250),
    "height_cm": (120, 220),
    "sessions_per_week": (0, 7),
    "meals_per_day": (3, 4),
    "budget_vnd_per_day": (0, 10_000_000),
}

FIELD_LABELS_VI = {
    "age": "tuổi",
    "sex": "giới tính",
    "weight_kg": "cân nặng",
    "height_cm": "chiều cao",
    "goal": "mục tiêu (giảm mỡ / giữ cân / tăng cơ)",
}


class UserProfile(BaseModel):
    id: int | None = None
    raw_text: str = ""
    age: int | None = None
    sex: Sex | None = None
    weight_kg: float | None = None
    height_cm: float | None = None
    goal: Goal | None = None
    sessions_per_week: int = 3
    level: Level = Level.beginner
    meals_per_day: int = 3
    equipment: list[Equipment] = [Equipment.bodyweight]
    allergens: list[Allergen] = []
    excluded_tags: list[FoodTag] = []
    budget_vnd_per_day: int | None = None
    risk_flags: RiskFlags = RiskFlags()
    status: ProfileStatus = ProfileStatus.incomplete
    refusal_reason: str | None = None
    followup_rounds: int = 0

    def missing_fields(self) -> list[str]:
        return [f for f in REQUIRED_PROFILE_FIELDS if getattr(self, f) is None]


class NutritionTarget(BaseModel):
    bmr: float
    tdee: float
    activity_factor: float
    kcal: float
    protein_g: float
    carb_g: float
    fat_g: float
    clamped: bool = False
    notes: list[str] = []

    # Biên kcal ngày theo hướng mục tiêu (suy từ kcal so với TDEE, không cần lưu thêm cột):
    # - đang thâm hụt (giảm mỡ): được thiếu 10 % nhưng chỉ được thừa 5 %, để không ăn mất phần thâm hụt;
    # - đang dư (tăng cơ): được thừa 10 % nhưng chỉ được thiếu 5 %, để đủ năng lượng tăng cơ;
    # - giữ cân: ±10 %.
    @property
    def kcal_low(self) -> float:
        return self.kcal * (0.95 if self.kcal > self.tdee + 1 else 0.90)

    @property
    def kcal_high(self) -> float:
        return self.kcal * (1.05 if self.kcal < self.tdee - 1 else 1.10)

    @property
    def protein_min(self) -> float:
        return self.protein_g * 0.90

    @property
    def protein_max(self) -> float:
        """Trần đạm/ngày: 130 % mục tiêu. Dư hơn thì đạm đang chiếm chỗ tinh bột/năng lượng."""
        return self.protein_g * 1.30


class Refusal(BaseModel):
    code: str
    reason: str


# ---------------------------------------------------------------- lộ trình (code tính, không LLM)


class RoadmapPhase(BaseModel):
    name: str
    week_from: int
    week_to: int
    weight_end_kg: float
    focus_nutrition: str
    focus_training: str


class RoadmapCheckpoint(BaseModel):
    week: int
    weight_kg: float


class Roadmap(BaseModel):
    bmi: float
    bmi_category: str
    healthy_weight_min_kg: float
    healthy_weight_max_kg: float
    start_weight_kg: float
    target_weight_kg: float
    target_from_user: bool  # True: người dùng tự đặt; False: hệ thống gợi ý
    rate_kg_per_week: float  # âm = giảm, dương = tăng
    weeks: int
    target_date: str  # ISO yyyy-mm-dd
    daily_kcal: float
    daily_protein_g: float
    sessions_per_week: int
    water_l: float
    phases: list[RoadmapPhase]
    checkpoints: list[RoadmapCheckpoint]
    notes: list[str] = []


# ---------------------------------------------------------------- thực đơn: LLM draft


class MealItemDraft(BaseModel):
    dish_id: str
    servings: float = 1.0

    @field_validator("servings")
    @classmethod
    def _snap(cls, v: float) -> float:
        # Khẩu phần rời rạc 0,5 / 1 / 1,5 / 2
        v = max(0.5, min(2.0, float(v)))
        return round(v * 2) / 2


class MealDraft(BaseModel):
    meal: MealType
    items: list[MealItemDraft] = Field(min_length=1, max_length=4)


class DayDraft(BaseModel):
    day: int = Field(ge=1, le=7)
    meals: list[MealDraft]


class MealPlanDraft(BaseModel):
    days: list[DayDraft]


class DaysDraft(BaseModel):
    """Đầu ra của vòng sửa: chỉ các ngày được yêu cầu sửa."""

    days: list[DayDraft]


class SwapDraft(BaseModel):
    items: list[MealItemDraft] = Field(min_length=1, max_length=3)
    reason: str = ""


# ---------------------------------------------------------------- thực đơn: đã tính số


class PlanItem(BaseModel):
    dish_id: str
    name: str
    servings: float
    kcal: float
    protein_g: float
    carb_g: float
    fat_g: float
    price_vnd: int = 0


class Totals(BaseModel):
    kcal: float = 0
    protein_g: float = 0
    carb_g: float = 0
    fat_g: float = 0
    price_vnd: int = 0


class PlanMeal(BaseModel):
    meal: MealType
    items: list[PlanItem]
    totals: Totals


class PlanDay(BaseModel):
    day: int
    meals: list[PlanMeal]
    totals: Totals


class Violation(BaseModel):
    code: str
    severity: Literal["error", "warning"]
    day: int | None = None
    meal: MealType | None = None
    message: str
    actual: float | None = None
    expected: str | None = None


class ValidationReport(BaseModel):
    valid: bool
    violations: list[Violation] = []
    repair_rounds: int = 0
    fallback_scaled: bool = False


class MealPlan(BaseModel):
    id: str | None = None
    profile_id: int | None = None
    parent_plan_id: str | None = None
    version: int = 1
    mode: str = "full"
    status: PlanStatus = PlanStatus.valid
    days: list[PlanDay]
    report: ValidationReport | None = None
    target: NutritionTarget | None = None
    distinct_dishes: int = 0
    created_at: str | None = None


# ---------------------------------------------------------------- lịch tập


class WorkoutExerciseDraft(BaseModel):
    exercise_id: str
    sets: int = 3
    reps: int | None = 10
    duration_s: int | None = None
    rest_s: int = 60


class WorkoutSessionDraft(BaseModel):
    session_day: int = Field(ge=1, le=7)
    focus: str = ""
    exercises: list[WorkoutExerciseDraft]


class WorkoutPlanDraft(BaseModel):
    sessions: list[WorkoutSessionDraft]


class WorkoutItem(BaseModel):
    exercise_id: str
    name_vi: str
    name_en: str
    primary_muscles: list[str]
    equipment: Equipment
    instructions_vi: list[str] = []
    image_url: str | None = None
    image_urls: list[str] = []
    video_url: str | None = None
    sets: int
    reps: int | None = None
    duration_s: int | None = None
    rest_s: int = 60


class WorkoutSession(BaseModel):
    session_day: int
    focus: str
    items: list[WorkoutItem]


class WorkoutPlan(BaseModel):
    id: str | None = None
    profile_id: int | None = None
    split_type: str
    status: str = "valid"
    sessions: list[WorkoutSession]
    issues: list[str] = []
    created_at: str | None = None


# ---------------------------------------------------------------- đổi bài tập (công cụ replace_exercise)


class ExerciseAction(BaseModel):
    """Quyết định của LLM khi người dùng nhờ đổi/giảm một bài tập (công cụ replace_exercise)."""

    action: Literal["substitute", "reduce_reps", "none"]
    exercise_id: str | None = None
    reps: int | None = None
    reason: str = ""
