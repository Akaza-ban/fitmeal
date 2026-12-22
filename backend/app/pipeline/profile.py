"""ProfilePipeline (UC01): trích xuất → kiểm tra miền → hỏi lại → sàng lọc → tính mục tiêu → lưu."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.text import fmt_num
from app.db.repos import ProfileRepository
from app.models.enums import Allergen, Equipment, FoodTag, Goal, Level, ProfileStatus, Sex
from app.models.schemas import (
    FIELD_LABELS_VI,
    FIELD_RANGES,
    FollowUpQuestion,
    NutritionTarget,
    ProfileExtraction,
    Refusal,
    RiskFlags,
    UserProfile,
)
from app.pipeline.services import Services

MAX_FOLLOWUPS = 3

# Các trường agent được phép đổi qua update_profile
UPDATABLE = {"goal", "weight_kg", "sessions_per_week", "equipment", "level", "meals_per_day", "allergens",
             "excluded_tags", "budget_vnd_per_day"}


class ProfileResult(BaseModel):
    profile: UserProfile
    target: NutritionTarget | None = None
    refusal: Refusal | None = None
    missing_fields: list[str] = []
    question: str | None = None
    notes: list[str] = []


class ProfileForm(BaseModel):
    """Form hồ sơ bắt buộc trước khi dùng trợ lý. Khoảng hợp lệ khớp FIELD_RANGES."""

    age: int = Field(ge=10, le=100)
    sex: Sex
    weight_kg: float = Field(ge=30, le=250)
    height_cm: float = Field(ge=120, le=220)
    goal: Goal
    target_weight_kg: float | None = Field(default=None, ge=30, le=250)
    sessions_per_week: int = Field(default=3, ge=0, le=7)
    level: Level = Level.beginner
    meals_per_day: int = Field(default=3, ge=3, le=4)
    equipment: list[Equipment] = [Equipment.bodyweight]
    allergens: list[Allergen] = []
    excluded_tags: list[FoodTag] = []
    budget_vnd_per_day: int | None = Field(default=None, ge=0, le=10_000_000)
    health_conditions: list[str] = Field(default=[], max_length=10)
    pregnant_or_breastfeeding: bool = False

    def summary(self) -> str:
        sex = "nam" if self.sex == Sex.male else "nữ"
        parts = [f"{self.age} tuổi, {sex}, {self.weight_kg:g}kg, cao {self.height_cm:g}cm, mục tiêu {self.goal.value}",
                 f"tập {self.sessions_per_week} buổi/tuần"]
        if self.target_weight_kg:
            parts.append(f"cân nặng mục tiêu {self.target_weight_kg:g}kg")
        return ", ".join(parts)


class ProfileUpdateChanges(BaseModel):
    """Tham số của công cụ update_profile."""

    goal: str | None = None
    weight_kg: float | None = None
    sessions_per_week: int | None = None
    equipment: list[str] | None = None
    level: str | None = None
    meals_per_day: int | None = None
    allergens: list[str] | None = None
    excluded_tags: list[str] | None = None
    budget_vnd_per_day: int | None = None
    target_kcal: int | None = None
    target_weight_kg: float | None = None


def _in_range(field: str, value: Any) -> bool:
    if field not in FIELD_RANGES or value is None:
        return True
    lo, hi = FIELD_RANGES[field]
    return lo <= value <= hi


def merge_extraction(p: UserProfile, ext: ProfileExtraction, only_missing: bool = False) -> list[str]:
    """Gộp kết quả LLM vào hồ sơ. Giá trị ngoài miền bị bỏ (coi như thiếu). Trả về ghi chú."""
    notes: list[str] = []
    data = ext.model_dump(exclude_none=True)
    risk = {k: data.pop(k) for k in ("medical_conditions", "pregnant_or_breastfeeding", "extreme_request",
                                     "target_weight_kg") if k in data}
    for k, v in data.items():
        if only_missing and k in FIELD_LABELS_VI and getattr(p, k) is not None:
            continue
        if not _in_range(k, v):
            notes.append(f"Giá trị {k}={v} nằm ngoài khoảng hợp lệ nên bị bỏ qua.")
            continue
        if k == "equipment" and "bodyweight" not in v:
            v = ["bodyweight", *v]
        setattr(p, k, v)
    rf = p.risk_flags.model_copy()
    if risk.get("medical_conditions"):
        rf.medical_conditions = sorted(set(rf.medical_conditions) | set(risk["medical_conditions"]))
    if risk.get("pregnant_or_breastfeeding"):
        rf.pregnant_or_breastfeeding = True
    if risk.get("extreme_request"):
        rf.extreme_request = risk["extreme_request"]
    if risk.get("target_weight_kg"):
        rf.target_weight_kg = risk["target_weight_kg"]
    p.risk_flags = rf
    # Ép lại kiểu enum
    return notes


class ProfilePipeline:
    def __init__(self, svc: Services):
        self.svc = svc

    # ------------------------------------------------------------ LLM
    def _extract(self, text: str) -> ProfileExtraction:
        system, user = self.svc.prompts.render("extract_profile", text=text)
        return self.svc.llm.structured("extract_profile", system, user, ProfileExtraction, context={"text": text},
                                       temperature=0.0)

    def _question(self, p: UserProfile, missing: list[str]) -> str:
        known = {k: v for k, v in p.model_dump(mode="json").items()
                 if k in ("age", "sex", "weight_kg", "height_cm", "goal") and v is not None}
        labels = [FIELD_LABELS_VI[m] for m in missing]
        system, user = self.svc.prompts.render("followup_question", known=known, missing=", ".join(labels))
        try:
            q = self.svc.llm.structured("followup_question", system, user, FollowUpQuestion,
                                        context={"missing": missing, "known": known})
            return q.question
        except Exception:
            return "Bạn cho mình biết thêm " + ", ".join(labels) + " nhé?"

    # ------------------------------------------------------------ luồng chính
    def _finalize(self, s: Session, p: UserProfile, notes: list[str]) -> ProfileResult:
        repo = ProfileRepository(s)
        p = UserProfile.model_validate(p.model_dump())  # ép kiểu enum
        # Guardrail chạy TRƯỚC khi hỏi bổ sung: ca nguy cơ bị từ chối ngay, không hỏi thêm vô ích.
        refusal = self.svc.guard.screen(p)
        if refusal:
            p.status = ProfileStatus.refused
            p.refusal_reason = refusal.reason[:256]
            repo.save(p)
            return ProfileResult(profile=p, refusal=refusal, notes=notes)
        missing = p.missing_fields()
        if missing:
            p.status = ProfileStatus.incomplete
            if p.followup_rounds >= MAX_FOLLOWUPS:
                repo.save(p)
                return ProfileResult(profile=p, missing_fields=missing, notes=notes + [
                    "Đã hỏi lại 3 lượt nhưng vẫn thiếu: " + ", ".join(FIELD_LABELS_VI[m] for m in missing)
                    + ". Bạn hãy viết lại mô tả đầy đủ hơn."])
            question = self._question(p, missing)
            p.followup_rounds += 1
            repo.save(p)
            return ProfileResult(profile=p, missing_fields=missing, question=question, notes=notes)
        target = self.svc.guard.clamp(self.svc.calc.compute_target(p), p)
        p.status = ProfileStatus.ok
        p.refusal_reason = None
        repo.save(p, target)
        return ProfileResult(profile=p, target=target, notes=notes)

    def create(self, s: Session, text: str) -> ProfileResult:
        ext = self._extract(text)
        p = UserProfile(raw_text=text)
        notes = merge_extraction(p, ext)
        return self._finalize(s, p, notes)

    def create_from_form(self, s: Session, form: "ProfileForm") -> ProfileResult:
        """Lập hồ sơ từ form có cấu trúc: không gọi LLM, vẫn qua guardrail và công thức như luồng văn bản."""
        data = form.model_dump()
        conds = [c.strip() for c in data.pop("health_conditions") if c and c.strip()]
        pregnant = data.pop("pregnant_or_breastfeeding")
        target_w = data.pop("target_weight_kg")
        equipment = data["equipment"]
        if "bodyweight" not in equipment:
            data["equipment"] = ["bodyweight", *equipment]
        p = UserProfile(**data, raw_text="(form) " + form.summary())
        p.risk_flags = RiskFlags(medical_conditions=conds, pregnant_or_breastfeeding=pregnant,
                                 target_weight_kg=target_w)
        return self._finalize(s, p, [])

    def answer(self, s: Session, profile_id: int, answer: str) -> ProfileResult:
        repo = ProfileRepository(s)
        p = repo.get(profile_id)
        if p is None:
            raise KeyError(profile_id)
        if p.status != ProfileStatus.incomplete:
            return ProfileResult(profile=p, target=repo.get_target(profile_id),
                                 notes=["Hồ sơ đã đầy đủ, không cần bổ sung."])
        ext = self._extract(answer)
        p.raw_text = (p.raw_text + "\n" + answer).strip()
        notes = merge_extraction(p, ext, only_missing=True)
        return self._finalize(s, p, notes)

    def update(self, s: Session, profile_id: int, changes: ProfileUpdateChanges) -> tuple[str, ProfileResult | Refusal, list[str]]:
        """Dùng cho công cụ update_profile. Trả về (status, kết quả, các trường đã đổi).

        Không lưu gì nếu thay đổi làm hồ sơ không an toàn.
        """
        repo = ProfileRepository(s)
        p = repo.get(profile_id)
        if p is None:
            raise KeyError(profile_id)
        old_target = repo.get_target(profile_id)
        data = changes.model_dump(exclude_none=True)
        target_kcal = data.pop("target_kcal", None)
        target_weight = data.pop("target_weight_kg", None)
        newp = p.model_copy(deep=True)
        changed: list[str] = []
        for k, v in data.items():
            if k not in UPDATABLE:
                continue
            if not _in_range(k, v):
                return "error", Refusal(code="out_of_range", reason=f"Giá trị {k}={v} nằm ngoài khoảng hợp lệ."), []
            if k == "equipment" and "bodyweight" not in v:
                v = ["bodyweight", *v]
            setattr(newp, k, v)
            changed.append(k)
        if target_weight is not None:
            newp.risk_flags = RiskFlags(**{**newp.risk_flags.model_dump(), "target_weight_kg": target_weight})
            changed.append("target_weight_kg")
        try:
            newp = UserProfile.model_validate(newp.model_dump())
        except ValidationError as e:
            return "error", Refusal(code="invalid", reason=f"Giá trị không hợp lệ: {e.errors()[0]['msg']}"), []
        refusal = self.svc.guard.screen(newp)
        if refusal:
            return "refused", refusal, []
        target = self.svc.guard.clamp(self.svc.calc.compute_target(newp), newp)
        if target_kcal is not None:
            floor = 1200 if newp.sex == "female" else 1500
            if target_kcal < floor or target_kcal < target.tdee - 500:
                return "refused", Refusal(
                    code="below_floor",
                    reason=f"Mức {fmt_num(target_kcal)} kcal/ngày thấp hơn mức an toàn (sàn {fmt_num(floor)} kcal, "
                           f"thâm hụt tối đa 500 kcal so với TDEE {fmt_num(target.tdee)} kcal). Mục tiêu được giữ ở "
                           f"{fmt_num(old_target.kcal if old_target else target.kcal)} kcal/ngày."), []
            if not changed:
                return "ok", ProfileResult(profile=p, target=old_target, notes=[
                    f"Mục tiêu kcal được hệ thống tính theo công thức và giữ ở "
                    f"{round(old_target.kcal) if old_target else round(target.kcal)} kcal/ngày."]), []
        newp.status = ProfileStatus.ok
        repo.save(newp, target)
        return "ok", ProfileResult(profile=newp, target=target), changed
