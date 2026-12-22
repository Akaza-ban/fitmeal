"""MealPlanValidator: kiểm tra thực đơn đã tính số. Trả về thông điệp định lượng để LLM tự sửa."""
from __future__ import annotations

from collections import Counter

from app.core.nutrition import expected_meals
from app.db.catalog import CatalogStore
from app.models.enums import MEAL_LABELS_VI, expand_allergens
from app.models.schemas import (
    NutritionTarget,
    PlanDay,
    UserProfile,
    ValidationReport,
    Violation,
)

KCAL_TOL = 0.10  # biên rộng nhất; biên thực tế theo mục tiêu: NutritionTarget.kcal_low / kcal_high
PROTEIN_MIN_RATIO = 0.90
MACRO_DRIFT = 0.20
MIN_VARIETY = 15
MAX_REPEAT = 3


def _fmt(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


def is_side_dish(dish) -> bool:
    """Cơm, rau luộc/xào, canh nhẹ: món ăn kèm, được lặp lại trong tuần."""
    if "rice" in dish.tags and dish.serving_g <= 200:
        return True
    return dish.kcal < 200 and ("soup" in dish.tags or dish.id.startswith("rau"))


class MealPlanValidator:
    def __init__(self, catalog: CatalogStore):
        self.catalog = catalog

    def validate_day(self, day: PlanDay, t: NutritionTarget, p: UserProfile) -> list[Violation]:
        v: list[Violation] = []
        meals_expected = expected_meals(p.meals_per_day)
        present = [m.meal for m in day.meals]
        if sorted(present) != sorted(meals_expected):
            v.append(Violation(
                code="MEAL_COUNT", severity="error", day=day.day,
                message=f"Ngày {day.day}: cần đúng các bữa {', '.join(m.value for m in meals_expected)}, "
                        f"đang có {', '.join(m.value for m in present) or 'không có bữa nào'}.",
                actual=len(present), expected=str(len(meals_expected)),
            ))
        for m in day.meals:
            for it in m.items:
                d = self.catalog.dish(it.dish_id)
                if d is None:
                    v.append(Violation(code="UNKNOWN_DISH", severity="error", day=day.day, meal=m.meal,
                                       message=f"Ngày {day.day}, {MEAL_LABELS_VI[m.meal]}: mã món “{it.dish_id}” "
                                               f"không có trong danh sách. Chỉ được dùng mã trong bảng món."))
                    continue
                bad_a = set(d.allergens) & expand_allergens(p.allergens)
                if bad_a:
                    v.append(Violation(code="ALLERGEN", severity="error", day=day.day, meal=m.meal,
                                       message=f"Ngày {day.day}: “{d.name}” chứa chất gây dị ứng "
                                               f"({', '.join(sorted(a.value for a in bad_a))}). Hãy thay món."))
                bad_t = set(d.tags) & set(p.excluded_tags)
                if bad_t:
                    v.append(Violation(code="EXCLUDED", severity="error", day=day.day, meal=m.meal,
                                       message=f"Ngày {day.day}: “{d.name}” thuộc nhóm người dùng không ăn "
                                               f"({', '.join(sorted(x.value for x in bad_t))}). Hãy thay món."))
                if m.meal not in d.meal_types:
                    v.append(Violation(code="WRONG_MEAL_TYPE", severity="warning", day=day.day, meal=m.meal,
                                       message=f"Ngày {day.day}: “{d.name}” thường không dùng cho "
                                               f"{MEAL_LABELS_VI[m.meal].lower()}."))
        lo, hi = t.kcal_low, t.kcal_high
        k = day.totals.kcal
        if not lo <= k <= hi:
            gap = (lo - k) if k < lo else (k - hi)
            word = "thiếu" if k < lo else "thừa"
            v.append(Violation(
                code="KCAL_OUT_OF_RANGE", severity="error", day=day.day,
                message=f"Ngày {day.day}: {_fmt(k)} kcal, cần {_fmt(lo)}–{_fmt(hi)} kcal, {word} ~{_fmt(gap)} kcal. "
                        f"Hãy {'tăng khẩu phần hoặc thêm món' if k < lo else 'giảm khẩu phần hoặc bớt món'}.",
                actual=round(k), expected=f"{round(lo)}–{round(hi)} kcal",
            ))
        if day.totals.protein_g < t.protein_g * PROTEIN_MIN_RATIO:
            v.append(Violation(
                code="PROTEIN_LOW", severity="error", day=day.day,
                message=f"Ngày {day.day}: đạm {_fmt(day.totals.protein_g)} g, cần ít nhất "
                        f"{_fmt(t.protein_g * PROTEIN_MIN_RATIO)} g. Hãy chọn thêm món giàu đạm (thịt nạc, cá, trứng, đậu phụ).",
                actual=day.totals.protein_g, expected=f">= {round(t.protein_g * PROTEIN_MIN_RATIO)} g",
            ))
        if day.totals.protein_g > t.protein_max:
            v.append(Violation(
                code="PROTEIN_HIGH", severity="error", day=day.day,
                message=f"Ngày {day.day}: đạm {_fmt(day.totals.protein_g)} g, tối đa {_fmt(t.protein_max)} g "
                        f"(mục tiêu {_fmt(t.protein_g)} g). Hãy giảm khẩu phần thịt/cá và tăng cơm, bún, khoai "
                        f"để giữ đủ kcal.",
                actual=day.totals.protein_g, expected=f"<= {round(t.protein_max)} g",
            ))
        for name, actual, target in (("tinh bột", day.totals.carb_g, t.carb_g), ("chất béo", day.totals.fat_g, t.fat_g)):
            if target > 0 and abs(actual - target) / target > MACRO_DRIFT:
                v.append(Violation(
                    code="MACRO_DRIFT", severity="warning", day=day.day,
                    message=f"Ngày {day.day}: {name} {_fmt(actual)} g, mục tiêu {_fmt(target)} g (lệch >20%).",
                    actual=actual, expected=f"{round(target)} g",
                ))
        return v

    def validate(self, days: list[PlanDay], t: NutritionTarget, p: UserProfile) -> ValidationReport:
        v: list[Violation] = []
        if len(days) != 7 or sorted(d.day for d in days) != list(range(1, 8)):
            v.append(Violation(code="DAY_COUNT", severity="error",
                               message=f"Thực đơn phải có đúng 7 ngày (1–7), đang có {len(days)} ngày.",
                               actual=len(days), expected="7"))
        for d in days:
            v.extend(self.validate_day(d, t, p))
        counts = Counter(it.dish_id for d in days for m in d.meals for it in m.items)
        if len(counts) < MIN_VARIETY:
            v.append(Violation(code="LOW_VARIETY", severity="warning",
                               message=f"Cả tuần chỉ có {len(counts)} món khác nhau, nên có ít nhất {MIN_VARIETY}.",
                               actual=len(counts), expected=f">= {MIN_VARIETY}"))
        # Món chính lặp quá MAX_REPEAT lần/tuần là LỖI gắn với ngày (để vòng sửa đổi món ở các ngày đó).
        # Món ăn kèm (cơm, rau, canh nhẹ) được lặp lại.
        seen: Counter = Counter()
        for d in sorted(days, key=lambda x: x.day):
            for dish_id in dict.fromkeys(it.dish_id for m in d.meals for it in m.items):
                dish = self.catalog.dish(dish_id)
                if dish is None or is_side_dish(dish):
                    continue
                seen[dish_id] += 1
                if seen[dish_id] > MAX_REPEAT:
                    v.append(Violation(
                        code="REPEATED_DISH", severity="error", day=d.day,
                        message=f"Ngày {d.day}: “{dish.name}” đã có {MAX_REPEAT} lần trong tuần; hãy đổi sang món khác "
                                f"(tối đa {MAX_REPEAT} lần/tuần, các ngày nên khác nhau).",
                        actual=seen[dish_id], expected=f"<= {MAX_REPEAT}"))
        return ValidationReport(valid=not any(x.severity == "error" for x in v), violations=v)

    @staticmethod
    def failing_days(report: ValidationReport) -> list[int]:
        return sorted({x.day for x in report.violations if x.severity == "error" and x.day is not None})
