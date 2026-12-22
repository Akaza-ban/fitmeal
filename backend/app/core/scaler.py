"""PortionScaler: lưới an toàn khi vòng sửa của LLM không hội tụ."""
from __future__ import annotations

from app.core.nutrition import NutritionCalculator
from app.models.enums import SERVING_STEPS
from app.models.schemas import NutritionTarget, PlanDay

MAX_STEPS = 40
# Món có từ ngần này gam đạm mỗi khẩu phần được coi là "món mặn giàu đạm" của bữa
PROTEIN_MAIN_G = 15
# Nhãn món tinh bột chính: mỗi bữa chỉ một món loại này
STARCH = {"rice", "noodle"}
# Phạt nhỏ cho thao tác đổi/thêm món (theo đơn vị "vi phạm cứng") để ưu tiên chỉnh khẩu phần
SWAP_COST = 0.005
# Một bữa được lệch tối đa ±35 % ngân sách kcal của bữa đó trước khi bị tính là mất cân đối
MEAL_SLACK = 0.35
# Món "độn" năng lượng: dưới 3,5 g đạm / 100 kcal
FILLER_PROTEIN_DENSITY = 0.035


class PortionScaler:
    def __init__(self, calc: NutritionCalculator):
        self.calc = calc

    def scale_day(self, day: PlanDay, t: NutritionTarget) -> PlanDay:
        lo, hi = t.kcal_low, t.kcal_high
        day = self.calc.recompute_day(day)
        for _ in range(MAX_STEPS):
            k = day.totals.kcal
            if lo <= k <= hi:
                break
            up = k < lo
            p_now = day.totals.protein_g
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
                    # thêm kcal khi đạm đã đủ: ưu tiên món ít đạm (cơm, bún); bớt kcal khi dư đạm: bớt món giàu đạm
                    dens = d.protein_g / d.kcal if d.kcal else 0
                    if up:
                        tilt = dens if p_now >= t.protein_g else -dens
                    else:
                        tilt = -dens if p_now > t.protein_g else dens
                    key = (overshoot, round(tilt, 3), -d.kcal)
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
        lo, hi = t.kcal_low, t.kcal_high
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

        lo, hi = t.kcal_low, t.kcal_high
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

    # ------------------------------------------------------------ cân bằng tổng hợp
    @staticmethod
    def _score(k: float, p: float, c: float, f: float, t: NutritionTarget, inner: bool = False) -> tuple[float, float]:
        """(phần vi phạm cứng, độ lệch mềm). So sánh theo thứ tự từ điển: luôn ưu tiên hết vi phạm cứng.
        inner=True: dùng nửa trong của biên (giữa mục tiêu và mép), để kết quả không nằm sát mép."""
        klo, khi, plo, phi = t.kcal_low, t.kcal_high, t.protein_min, t.protein_max
        if inner:
            klo, khi = (klo + t.kcal) / 2, (khi + t.kcal) / 2
            plo, phi = (plo + t.protein_g) / 2, (phi + t.protein_g) / 2
        hard = (max(0.0, klo - k) + max(0.0, k - khi)) / t.kcal
        hard += (max(0.0, plo - p) + max(0.0, p - phi)) / max(t.protein_g, 1)
        soft = abs(k - t.kcal) / t.kcal + abs(p - t.protein_g) / max(t.protein_g, 1)
        soft += 0.5 * abs(c - t.carb_g) / max(t.carb_g, 1) + 0.5 * abs(f - t.fat_g) / max(t.fat_g, 1)
        return round(hard, 6), round(soft, 6)

    @classmethod
    def _rank(cls, macros: tuple, t: NutritionTarget, meal_kcal: list[float] | None = None,
              budgets: list[float] | None = None) -> tuple[float, float, float]:
        """(vi phạm biên thật, vi phạm nửa trong của biên + lệch bữa, độ lệch mềm).
        Không bước nào được làm xấu biên thật. Lệch bữa: một bữa vượt quá ±MEAL_SLACK ngân sách của nó."""
        outer, soft = cls._score(*macros, t)
        inner, _ = cls._score(*macros, t, inner=True)
        if meal_kcal and budgets:
            for k, b in zip(meal_kcal, budgets):
                inner += max(0.0, abs(k - b) - MEAL_SLACK * b) / t.kcal
                soft += 0.5 * abs(k - b) / t.kcal
        return round(outer, 6), round(inner, 6), round(soft, 6)

    def rebalance_day(self, day: PlanDay, t: NutritionTarget, candidates: list,
                      week_counts: dict[str, int] | None = None, locked_meals: set | None = None,
                      max_iter: int = 40) -> PlanDay:
        """Đưa ngày về đúng biên kcal + đạm (thiếu VÀ dư), giữ kcal từng bữa gần ngân sách của bữa.

        Mỗi bước chọn thay đổi tốt nhất trong các thao tác:
        - tăng/giảm 0,5 khẩu phần một món, hoặc bớt 0,5 món này + thêm 0,5 món kia (vd. bớt thịt, thêm cơm);
        - đổi một món chính sang món ứng viên khác (cùng bữa, kcal tương đương);
        - thêm cơm vào bữa trưa/tối chưa có món tinh bột chính, hoặc thêm một món tinh bột ít đạm
          (khoai, ngô, trái cây, xôi đậu xanh...) đúng loại bữa.
        Chỉ nhận bước làm điểm tốt hơn; dừng ngay khi đã vào nửa trong của biên và các bữa cân đối
        (đổi ít nhất có thể); không đụng bữa bị khóa; không để món chính vượt MAX_REPEAT/tuần.
        Giữ cấu trúc bữa ăn hợp lý: món mặn giàu đạm chỉ được đổi sang món giàu đạm khác,
        mỗi bữa có tối đa một món cơm/bún/mì.
        """
        from app.core.nutrition import meal_shares
        from app.core.validator import MAX_REPEAT, is_side_dish

        cat = self.calc.catalog
        locked = locked_meals or set()
        counts = dict(week_counts or {})
        day = self.calc.recompute_day(day)
        shares = meal_shares(len(day.meals))
        budgets = [shares.get(m.meal, 1 / len(day.meals)) * t.kcal for m in day.meals]
        mains = [c for c in candidates if c.kcal > 0 and not is_side_dish(c)]
        starch_sides = [c for c in candidates if c.kcal > 0 and is_side_dish(c) and "rice" in c.tags]
        # món nhiều tinh bột, ít đạm (khoai, ngô, chuối, xôi đậu xanh...): thêm năng lượng mà không thêm đạm
        fillers = [c for c in candidates if c.kcal > 0 and c.protein_g / c.kcal < FILLER_PROTEIN_DENSITY
                   and c.carb_g * 4 >= 0.6 * c.kcal and not (STARCH & {g.value for g in c.tags})]

        def macro(d, s):
            return d.kcal * s, d.protein_g * s, d.carb_g * s, d.fat_g * s

        def is_starch(d):
            return d is not None and bool(STARCH & {g.value for g in d.tags})

        for _ in range(max_iter):
            T = day.totals
            base = (T.kcal, T.protein_g, T.carb_g, T.fat_g)
            mk = [m.totals.kcal for m in day.meals]
            cur = self._rank(base, t, mk, budgets)
            if cur[0] == 0.0 and cur[1] == 0.0:
                break
            in_day = {it.dish_id for m in day.meals for it in m.items}
            best = None  # (điểm, thao tác)

            def consider(changes, op):
                """changes: [(meal idx, (dkcal, dprot, dcarb, dfat)), ...]"""
                nonlocal best
                tot = list(base)
                meals = list(mk)
                for mi, dl in changes:
                    tot = [a + b for a, b in zip(tot, dl)]
                    meals[mi] += dl[0]
                sc = self._rank(tuple(tot), t, meals, budgets)
                if op[0] not in ("serv", "pair"):  # ưu tiên chỉnh khẩu phần hơn đổi/thêm món
                    sc = (sc[0], sc[1] + SWAP_COST, sc[2])
                if sc < cur and (best is None or sc < best[0]):
                    best = (sc, op)

            free = [(mi, ii, it, cat.dish(it.dish_id)) for mi, m in enumerate(day.meals) if m.meal not in locked
                    for ii, it in enumerate(m.items) if cat.dish(it.dish_id) is not None]
            for a in free:
                if a[2].servings - 0.5 < SERVING_STEPS[0]:
                    continue
                for b in free:
                    if b is a or b[2].servings + 0.5 > SERVING_STEPS[-1]:
                        continue
                    neg = tuple(-x for x in macro(a[3], 0.5))
                    consider([(a[0], neg), (b[0], macro(b[3], 0.5))],
                             ("pair", a[0], a[1], a[2].servings - 0.5, b[0], b[1], b[2].servings + 0.5))
            for mi, ii, it, d in free:
                m = day.meals[mi]
                for step in (0.5, -0.5):
                    ns = it.servings + step
                    if SERVING_STEPS[0] <= ns <= SERVING_STEPS[-1]:
                        consider([(mi, macro(d, step))], ("serv", mi, ii, ns))
                if is_side_dish(d):
                    continue
                old = macro(d, it.servings)
                starch_else = any(j != ii and is_starch(cat.dish(o.dish_id)) for j, o in enumerate(m.items))
                for c in mains:
                    if m.meal not in c.meal_types or c.id in in_day or counts.get(c.id, 0) >= MAX_REPEAT:
                        continue
                    if d.protein_g >= PROTEIN_MAIN_G and c.protein_g < PROTEIN_MAIN_G:
                        continue  # không bỏ món mặn giàu đạm để thay bằng món chay/tinh bột
                    if starch_else and is_starch(c):
                        continue  # đã có cơm/bún/mì trong bữa
                    s = min(SERVING_STEPS, key=lambda x: abs(c.kcal * x - old[0]))
                    consider([(mi, tuple(n - o for n, o in zip(macro(c, s), old)))], ("swap", mi, ii, c.id, s))
            for mi, m in enumerate(day.meals):
                if m.meal in locked or len(m.items) >= 4:
                    continue
                adds = [c for c in fillers if c.id not in in_day
                        and (is_side_dish(c) or counts.get(c.id, 0) < MAX_REPEAT)]
                if m.meal.value in ("lunch", "dinner") and not any(is_starch(cat.dish(i.dish_id)) for i in m.items):
                    adds += starch_sides
                for c in adds:
                    if m.meal in c.meal_types:
                        for s in (0.5, 1.0):
                            consider([(mi, macro(c, s))], ("add", mi, c.id, s))
            if best is None:
                break
            op = best[1]
            if op[0] == "pair":
                _, ma, ia, sa, mb, ib, sb = op
                day.meals[ma].items[ia] = self.calc.item(day.meals[ma].items[ia].dish_id, sa)
                day.meals[mb].items[ib] = self.calc.item(day.meals[mb].items[ib].dish_id, sb)
            elif op[0] == "serv":
                _, mi, ii, ns = op
                day.meals[mi].items[ii] = self.calc.item(day.meals[mi].items[ii].dish_id, ns)
            elif op[0] == "swap":
                _, mi, ii, cid, s = op
                old_id = day.meals[mi].items[ii].dish_id
                day.meals[mi].items[ii] = self.calc.item(cid, s)
                counts[old_id] = max(0, counts.get(old_id, 0) - 1)
                counts[cid] = counts.get(cid, 0) + 1
            else:
                _, mi, cid, s = op
                day.meals[mi].items.append(self.calc.item(cid, s))
                counts[cid] = counts.get(cid, 0) + 1
            day = self.calc.recompute_day(day)
        return day

    def scale(self, days: list[PlanDay], t: NutritionTarget) -> list[PlanDay]:
        return [self.balance_protein(self.scale_day(d, t), t) for d in days]
