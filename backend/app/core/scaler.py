"""PortionScaler: lưới an toàn khi vòng sửa của LLM không hội tụ."""
from __future__ import annotations

from app.core.nutrition import NutritionCalculator
from app.models.enums import SERVING_STEPS
from app.models.schemas import NutritionTarget, PlanDay

MAX_STEPS = 40


class PortionScaler:
    def __init__(self, calc: NutritionCalculator):
        self.calc = calc

    def scale_day(self, day: PlanDay, t: NutritionTarget) -> PlanDay:
        lo, hi = t.kcal * 0.9, t.kcal * 1.1
        day = self.calc.recompute_day(day)
        for _ in range(MAX_STEPS):
            k = day.totals.kcal
            if lo <= k <= hi:
                break
            up = k < lo
            # ứng viên: (kcal/khẩu phần, meal idx, item idx)
            best = None
            for mi, m in enumerate(day.meals):
                for ii, it in enumerate(m.items):
                    d = self.calc.catalog.dish(it.dish_id)
                    if d is None:
                        continue
                    can = it.servings < SERVING_STEPS[-1] if up else it.servings > SERVING_STEPS[0]
                    if not can:
                        continue
                    # Không chỉnh quá đà: bước 0,5 khẩu phần không được làm vượt sang phía kia quá xa
                    delta = d.kcal * 0.5
                    new_k = k + delta if up else k - delta
                    overshoot = (new_k > hi) if up else (new_k < lo)
                    key = (overshoot, -d.kcal)
                    if best is None or key < best[0]:
                        best = (key, mi, ii)
            if best is None:
                break
            _, mi, ii = best
            it = day.meals[mi].items[ii]
            it.servings = it.servings + 0.5 if up else it.servings - 0.5
            day = self.calc.recompute_day(day)
        return day

    def balance_protein(self, day: PlanDay, t: NutritionTarget) -> PlanDay:
        """Tăng món giàu đạm (đạm/kcal cao) thêm 0,5 khẩu phần, bớt món ít đạm nếu kcal vượt khoảng ±10%.
        Chỉ nhận bước làm tăng đạm mà vẫn giữ kcal trong khoảng."""
        lo, hi = t.kcal * 0.9, t.kcal * 1.1
        need = t.protein_g * 0.9
        day = self.calc.recompute_day(day)
        cat = self.calc.catalog
        for _ in range(MAX_STEPS):
            if day.totals.protein_g >= need:
                break
            items = [(mi, ii, it, cat.dish(it.dish_id)) for mi, m in enumerate(day.meals) for ii, it in enumerate(m.items)]
            items = [x for x in items if x[3] is not None and x[3].kcal > 0]
            dens = lambda x: x[3].protein_g / x[3].kcal  # noqa: E731
            ups = sorted((x for x in items if x[2].servings < SERVING_STEPS[-1]), key=dens, reverse=True)
            downs = sorted((x for x in items if x[2].servings > SERVING_STEPS[0]), key=dens)
            done = False
            for u in ups[:3]:
                k = day.totals.kcal + u[3].kcal * 0.5
                p = day.totals.protein_g + u[3].protein_g * 0.5
                if k <= hi:
                    u[2].servings += 0.5
                    done = True
                    break
                for d in downs:
                    if d is u or dens(d) >= dens(u):
                        continue
                    k2, p2 = k - d[3].kcal * 0.5, p - d[3].protein_g * 0.5
                    if lo <= k2 <= hi and p2 > day.totals.protein_g:
                        u[2].servings += 0.5
                        d[2].servings -= 0.5
                        done = True
                        break
                if done:
                    break
            if not done:
                break
            day = self.calc.recompute_day(day)
        return day

    def scale(self, days: list[PlanDay], t: NutritionTarget) -> list[PlanDay]:
        return [self.balance_protein(self.scale_day(d, t), t) for d in days]
