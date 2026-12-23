"""RoadmapPlanner: lộ trình đạt mục tiêu từ hồ sơ + mục tiêu dinh dưỡng. Thuần code, không gọi LLM.

- BMI theo ngưỡng châu Á – Thái Bình Dương (WHO WPRO): < 18,5 thiếu cân, 18,5–22,9 bình thường,
  23–24,9 thừa cân, ≥ 25 béo phì.
- Tốc độ thay đổi cân: 7.700 kcal ≈ 1 kg; giảm tối đa 1 %/tuần, tăng cơ giới hạn theo trình độ.
- Ước tính tuyến tính: chỉ để định hướng, cần đánh giá lại mỗi 4 tuần.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

from app.models.enums import Goal, Level
from app.models.schemas import NutritionTarget, Roadmap, RoadmapCheckpoint, RoadmapPhase, UserProfile

KCAL_PER_KG = 7700
BMI_LOW, BMI_HIGH = 18.5, 22.9
MAX_LOSS_PCT = 0.01  # tối đa 1 % cân nặng / tuần
GAIN_CAP = {Level.beginner: 0.25, Level.intermediate: 0.18, Level.advanced: 0.1}  # kg/tuần
MAINTAIN_WEEKS = 12
MAX_WEEKS = 104


def _vi(x: float) -> str:
    """Số thập phân kiểu Việt: 0,45."""
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def bmi_category(b: float) -> str:
    if b < 18.5:
        return "Thiếu cân"
    if b < 23:
        return "Bình thường"
    if b < 25:
        return "Thừa cân"
    return "Béo phì"


def _w_at(bmi: float, h_m: float) -> float:
    return round(bmi * h_m * h_m, 1)


def suggest_target(p: UserProfile) -> float:
    """Cân nặng mục tiêu gợi ý cho một chặng (không vượt khỏi vùng BMI an toàn)."""
    h = p.height_cm / 100
    w = p.weight_kg
    lo, hi = _w_at(BMI_LOW, h), _w_at(BMI_HIGH, h)
    if p.goal == Goal.lose_fat:
        if w > hi:
            return round(max(hi, w * 0.9), 1)  # một chặng giảm tối đa 10 %
        t = max(w * 0.95, _w_at(20, h))
        if t >= w - 0.5:
            t = w - 1
        t = max(t, lo + 0.5)
        # Sát cận dưới vùng khỏe mạnh (BMI ≈ 18,5–19): không còn chỗ giảm an toàn → giữ nguyên cân nặng
        return round(t if t <= w - 0.3 else w, 1)
    if p.goal == Goal.gain_muscle:
        t = min(w + max(2.0, w * 0.04), _w_at(24.9, h))
        return round(t if t > w else w + 1, 1)
    return round(w, 1)


def _rate(p: UserProfile, t: NutritionTarget) -> float:
    """kg/tuần, có dấu (âm = giảm)."""
    if p.goal == Goal.lose_fat:
        deficit = max(t.tdee - t.kcal, 0)
        return -round(min(deficit * 7 / KCAL_PER_KG, p.weight_kg * MAX_LOSS_PCT), 2)
    if p.goal == Goal.gain_muscle:
        surplus = max(t.kcal - t.tdee, 0)
        return round(min(surplus * 7 / KCAL_PER_KG, GAIN_CAP[p.level]), 2)
    return 0.0


FOCUS = {
    Goal.lose_fat: [
        ("Làm quen", "Ăn đúng mức kcal, đủ đạm mỗi bữa; bớt đồ chiên, nước ngọt.",
         "Học kỹ thuật, tạ nhẹ, đi bộ thêm 20–30 phút ngày nghỉ."),
        ("Giảm mỡ đều", "Giữ thâm hụt ổn định, cân mỗi sáng và xem trung bình tuần.",
         "Tăng dần tạ hoặc số lần lặp; thêm cardio nhẹ 2 buổi/tuần."),
        ("Về đích", "Giữ nguyên thói quen; nếu chững 2 tuần, giảm thêm ~100 kcal (không dưới sàn an toàn).",
         "Duy trì sức mạnh để giữ cơ, ngủ đủ 7–8 giờ."),
    ],
    Goal.gain_muscle: [
        ("Làm quen", "Ăn dư nhẹ, rải đạm đều các bữa; thêm bữa phụ nếu khó ăn đủ.",
         "Học kỹ thuật các bài cơ bản, tập toàn thân."),
        ("Tăng cơ", "Theo dõi cân: tăng 0,1–0,25 kg/tuần là hợp lý; tăng nhanh hơn thì bớt tinh bột.",
         "Tăng tải dần mỗi tuần (thêm tạ hoặc số lần), mỗi nhóm cơ 10–20 hiệp/tuần."),
        ("Củng cố", "Giữ mức ăn, ưu tiên thực phẩm ít chế biến.",
         "Ổn định kỹ thuật ở mức tạ mới, tuần nhẹ (deload) nếu thấy mệt kéo dài."),
    ],
    Goal.maintain: [
        ("Xây thói quen", "Ăn quanh mức TDEE, đủ đạm, nhiều rau.", "Tập đều số buổi đã chọn, học kỹ thuật."),
        ("Nâng thể lực", "Giữ cân dao động trong ±1 kg.", "Tăng dần cường độ, thêm vận động hằng ngày."),
        ("Duy trì", "Linh hoạt món ăn nhưng giữ tổng kcal.", "Đặt mục tiêu sức mạnh hoặc sức bền mới."),
    ],
}


def build_roadmap(p: UserProfile, t: NutritionTarget, today: date | None = None) -> Roadmap:
    today = today or date.today()
    h = p.height_cm / 100
    w0 = float(p.weight_kg)
    b = round(w0 / (h * h), 1)
    notes: list[str] = []

    user_target = p.risk_flags.target_weight_kg
    target, from_user = suggest_target(p), False
    if user_target:
        ok_dir = (p.goal == Goal.lose_fat and user_target < w0) or (p.goal == Goal.gain_muscle and user_target > w0) \
            or (p.goal == Goal.maintain and abs(user_target - w0) <= 2)
        if ok_dir:
            target, from_user = round(float(user_target), 1), True
        else:
            notes.append(f"Cân nặng mục tiêu {user_target:g} kg không khớp với mục tiêu đã chọn nên hệ thống dùng mức gợi ý.")
    if p.goal == Goal.maintain:
        target = round(w0, 1)

    rate = _rate(p, t)
    no_room = p.goal == Goal.lose_fat and target >= w0 - 0.05
    if no_room:
        notes.append(f"BMI {_vi(b)} đã sát ngưỡng thiếu cân (18,5) nên không nên giảm cân thêm. Lộ trình chuyển sang giữ "
                     f"cân ở {w0:g} kg, ưu tiên tập sức mạnh để săn chắc; nên ăn quanh mức TDEE ({round(t.tdee)} kcal).")
        rate, target = 0.0, round(w0, 1)
    delta = target - w0
    if p.goal == Goal.maintain or no_room or abs(delta) < 0.05:
        weeks = MAINTAIN_WEEKS
        rate = 0.0
    elif rate == 0:
        weeks = MAINTAIN_WEEKS
        notes.append("Mức kcal hiện tại không tạo chênh lệch năng lượng (đã kẹp sàn an toàn) nên chưa ước được thời gian; "
                     "hãy tăng vận động hằng ngày.")
    else:
        weeks = max(4, math.ceil(abs(delta) / abs(rate)))
        if weeks > MAX_WEEKS:
            notes.append(f"Mục tiêu cần hơn {MAX_WEEKS} tuần: nên chia thành nhiều chặng và đánh giá lại sau chặng đầu.")
            weeks = MAX_WEEKS

    def weight_at(week: int) -> float:
        if rate == 0:
            return round(w0, 1)
        v = w0 + rate * week
        return round(max(v, target) if rate < 0 else min(v, target), 1)

    p1 = max(1, round(weeks * 0.25))
    p2 = max(p1 + 1, round(weeks * 0.75))
    bounds = [(1, p1), (p1 + 1, p2), (p2 + 1, weeks)]
    phases = [
        RoadmapPhase(name=f"Giai đoạn {i + 1}: {name}", week_from=a, week_to=z, weight_end_kg=weight_at(z),
                     focus_nutrition=fn, focus_training=ft)
        for i, ((a, z), (name, fn, ft)) in enumerate(zip(bounds, FOCUS[p.goal]))
        if a <= z
    ]

    step = 4 * max(1, math.ceil(weeks / 4 / 8))  # tối đa ~8 mốc
    marks = list(range(step, weeks, step)) + [weeks]
    checkpoints = [RoadmapCheckpoint(week=0, weight_kg=round(w0, 1))] + [
        RoadmapCheckpoint(week=k, weight_kg=weight_at(k)) for k in marks]

    if rate < 0:
        notes.append(f"Thâm hụt ~{round(t.tdee - t.kcal)} kcal/ngày ≈ {_vi(abs(rate))} kg/tuần (7.700 kcal ≈ 1 kg mỡ).")
    elif rate > 0:
        notes.append(f"Dư ~{round(t.kcal - t.tdee)} kcal/ngày; tốc độ tăng được giới hạn {_vi(rate)} kg/tuần để chủ yếu là cơ.")
    notes.append("Ước tính tuyến tính để định hướng; cân nặng thực tế dao động, hãy đánh giá lại mỗi 4 tuần.")

    return Roadmap(
        bmi=b, bmi_category=bmi_category(b),
        healthy_weight_min_kg=_w_at(BMI_LOW, h), healthy_weight_max_kg=_w_at(BMI_HIGH, h),
        start_weight_kg=round(w0, 1), target_weight_kg=target, target_from_user=from_user,
        rate_kg_per_week=rate, weeks=weeks, target_date=(today + timedelta(weeks=weeks)).isoformat(),
        daily_kcal=t.kcal, daily_protein_g=t.protein_g, sessions_per_week=p.sessions_per_week,
        water_l=round(w0 * 0.035, 1), phases=phases, checkpoints=checkpoints, notes=notes,
    )
