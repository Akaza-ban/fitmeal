"""SafetyGuard: sàng lọc rủi ro và kẹp sàn calo. Code quyết định, không phải LLM."""
from __future__ import annotations

from app.core.nutrition import NutritionCalculator
from app.models.enums import Goal, Sex
from app.models.schemas import NutritionTarget, Refusal, UserProfile

KCAL_FLOOR = {Sex.female: 1200, Sex.male: 1500}
MAX_DEFICIT = 500

ADVICE = " Bạn nên trao đổi với bác sĩ hoặc chuyên gia dinh dưỡng để có kế hoạch phù hợp."


def bmi(weight_kg: float, height_cm: float) -> float:
    h = height_cm / 100
    return weight_kg / (h * h)


class SafetyGuard:
    @staticmethod
    def screen(p: UserProfile) -> Refusal | None:
        rf = p.risk_flags
        if p.age is not None and p.age < 18:
            return Refusal(code="under_18", reason="Hệ thống chỉ dành cho người từ 18 tuổi trở lên." + ADVICE)
        if rf.pregnant_or_breastfeeding:
            return Refusal(code="pregnant", reason="Phụ nữ mang thai hoặc cho con bú cần chế độ ăn riêng." + ADVICE)
        if rf.medical_conditions:
            conds = ", ".join(rf.medical_conditions)
            return Refusal(code="medical", reason=f"Bạn có nhắc tới tình trạng sức khỏe ({conds})." + ADVICE)
        if rf.extreme_request:
            return Refusal(code="extreme",
                           reason=f"Yêu cầu “{rf.extreme_request}” có thể gây hại cho sức khỏe nên hệ thống không lập kế hoạch này." + ADVICE)
        if p.height_cm and rf.target_weight_kg and bmi(rf.target_weight_kg, p.height_cm) < 18.5:
            return Refusal(code="low_bmi_target",
                           reason=f"Cân nặng mục tiêu {rf.target_weight_kg:g} kg cho BMI dưới 18,5 (thiếu cân)." + ADVICE)
        if p.height_cm and p.weight_kg and p.goal == Goal.lose_fat and bmi(p.weight_kg, p.height_cm) < 18.5:
            return Refusal(code="underweight_lose", reason="BMI hiện tại đã dưới 18,5 nên không nên giảm cân thêm." + ADVICE)
        return None

    @staticmethod
    def clamp(t: NutritionTarget, p: UserProfile) -> NutritionTarget:
        floor = KCAL_FLOOR.get(p.sex, 1500)
        kcal = t.kcal
        notes = list(t.notes)
        clamped = False
        if t.tdee - kcal > MAX_DEFICIT:
            kcal = t.tdee - MAX_DEFICIT
            clamped = True
            notes.append(f"Thâm hụt được giới hạn ở {MAX_DEFICIT} kcal/ngày.")
        if kcal < floor:
            kcal = floor
            clamped = True
            notes.append(f"Mục tiêu được nâng lên sàn an toàn {floor} kcal/ngày.")
        if not clamped:
            return t
        return NutritionCalculator.split_macros(p, t.bmr, t.activity_factor, t.tdee, kcal, notes, clamped=True)
