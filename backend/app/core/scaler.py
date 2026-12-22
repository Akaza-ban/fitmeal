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

    def swap_for_protein(self, day: PlanDay, t: NutritionTarget, candidates: list,
                         week_counts: dict[str, int] | None = None, locked_meals: set | None = None) -> PlanDay:
        """Đổi món chính ít đạm sang món ứng viên giàu đạm hơn với kcal tương đương.

        Dùng khi chỉnh khẩu phần không đủ: mọi món trong ngày đều ít đạm và kcal đã sát trần.
        - candidates: món đã qua bộ lọc hồ sơ (dị ứng, món kiêng), nên không thể đổi sang món cấm.
        - Chỉ đổi món chính sang món chính (không đụng cơm/rau/canh), giữ kcal ngày trong ±10 %.
        - week_counts: số lần mỗi món chính xuất hiện trong tuần, để không vượt MAX_REPEAT.
        - locked_meals: bữa không được đổi (bữa người dùng vừa tự chọn).
        """
        from app.core.validator import MAX_REPEAT, is_side_dish

        lo, hi = t.kcal * 0.9, t.kcal * 1.1
        need = t.protein_g * 0.9
        counts = dict(week_counts or {})
        locked = locked_meals or set()
        cat = self.calc.catalog
        day = self.calc.recompute_day(day)
        mains = [c for c in candidates if not is_side_dish(c) and c.kcal > 0]
        for _ in range(6):
            k, p = day.totals.kcal, day.totals.protein_g
            if p >= need:
                break
            in_day = {it.dish_id for m in day.meals for it in m.items}
            best = None  # (khóa so sánh, mi, ii, món mới, khẩu phần)
            for mi, m in enumerate(day.meals):
                if m.meal in locked:
                    continue
                for ii, it in enumerate(m.items):
                    d = cat.dish(it.dish_id)
                    if d is None or is_side_dish(d):
                        continue
                    dens = d.protein_g / d.kcal
                    for c in mains:
                        if m.meal not in c.meal_types or c.id in in_day or c.protein_g / c.kcal <= dens:
                            continue
                        if counts.get(c.id, 0) >= MAX_REPEAT:
                            continue
                        s = min(SERVING_STEPS, key=lambda x: abs(c.kcal * x - it.kcal))
                        nk = k - it.kcal + c.kcal * s
                        np_ = p - it.protein_g + c.protein_g * s
                        if not lo <= nk <= hi or np_ <= p:
                            continue
                        # đủ đạm thì chọn phương án gần mục tiêu đạm nhất; chưa đủ thì chọn bước tăng nhiều nhất
                        key = (np_ < need, abs(np_ - t.protein_g) if np_ >= need else -(np_ - p), abs(nk - t.kcal))
                        if best is None or key < best[0]:
                            best = (key, mi, ii, c, s)
            if best is None:
                break
            _, mi, ii, c, s = best
            old_id = day.meals[mi].items[ii].dish_id
            day.meals[mi].items[ii] = self.calc.item(c.id, s)
            counts[old_id] = max(0, counts.get(old_id, 0) - 1)
            counts[c.id] = counts.get(c.id, 0) + 1
            day = self.calc.recompute_day(day)
        return day

    def scale(self, days: list[PlanDay], t: NutritionTarget) -> list[PlanDay]:
        return [self.balance_protein(self.scale_day(d, t), t) for d in days]
