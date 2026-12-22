"""SwapService: đổi một bữa (dùng qua công cụ swap_meal của trợ lý)."""
from __future__ import annotations

import itertools

from sqlalchemy.orm import Session

from app.core.dish_filter import DishFilter
from app.core.text import fmt_num, norm
from app.db.repos import PlanRepository
from app.models.enums import MEAL_LABELS_VI, SERVING_STEPS, MealType, PlanStatus, expand_allergens
from app.models.schemas import (
    MealItemDraft,
    MealPlan,
    NutritionTarget,
    PlanDay,
    PlanMeal,
    SwapDraft,
    UserProfile,
)
from app.core.validator import MAX_REPEAT, is_side_dish
from app.pipeline.meal_plan import boost_protein, dish_table, rebalance, week_counts
from app.pipeline.services import Services
from app.rag.documents import ALLERGEN_VI, TAG_VI

TOP_CANDIDATES = 15


class SwapError(Exception):
    pass


class SwapService:
    def blocked_requests(self, request: str, p: UserProfile) -> list[str]:
        """Món người dùng gọi tên trong yêu cầu nhưng hồ sơ không cho ăn (dị ứng / không ăn / vượt ngân sách)."""
        r = f" {norm(request)} "
        mine = expand_allergens(p.allergens)
        notes: list[str] = []
        for d in sorted(self.svc.catalog.all_dishes(), key=lambda x: -len(x.name)):
            if f" {norm(d.name)} " not in r or DishFilter.allowed(d, p):
                continue
            why = [ALLERGEN_VI.get(a.value, a.value) for a in d.allergens if a in mine]
            why += [TAG_VI.get(x.value, x.value) for x in d.tags if x in set(p.excluded_tags)]
            reason = f"có {', '.join(why)} mà bạn đã khai báo dị ứng / không ăn" if why else "vượt ngân sách mỗi món của bạn"
            notes.append(f"Không thể dùng “{d.name}” vì món này {reason}.")
            r = r.replace(f" {norm(d.name)} ", " ")
        return notes

    def __init__(self, svc: Services):
        self.svc = svc

    def _fit_servings(self, day: PlanDay, meal: MealType, items: list[MealItemDraft], t: NutritionTarget) -> list[MealItemDraft]:
        """Chọn khẩu phần cho các món mới để tổng ngày gần mục tiêu nhất."""
        others = sum(m.totals.kcal for m in day.meals if m.meal != meal)
        dishes = [self.svc.catalog.dish(i.dish_id) for i in items]
        best, best_err = None, float("inf")
        for combo in itertools.product(SERVING_STEPS, repeat=len(items)):
            k = others + sum(d.kcal * s for d, s in zip(dishes, combo))
            err = abs(k - t.kcal) + 10 * sum(abs(s - i.servings) for s, i in zip(combo, items))
            if err < best_err:
                best, best_err = combo, err
        return [MealItemDraft(dish_id=i.dish_id, servings=s) for i, s in zip(items, best)]

    def _top_up(self, items: list[MealItemDraft], day: PlanDay, meal: MealType, cands, t: NutritionTarget
                ) -> list[MealItemDraft]:
        """Bữa người dùng chọn quá nhẹ (vd. chỉ canh + cơm) làm ngày thiếu kcal/đạm:
        giữ nguyên các món đó, thêm MỘT món chính từ danh sách ứng viên để ngày về đúng ngưỡng."""
        others = [m for m in day.meals if m.meal != meal]
        k0 = sum(m.totals.kcal for m in others) + sum(self.svc.catalog.dish(i.dish_id).kcal * i.servings for i in items)
        p0 = sum(m.totals.protein_g for m in others) + sum(self.svc.catalog.dish(i.dish_id).protein_g * i.servings
                                                          for i in items)
        lo, hi, need = t.kcal_low, t.kcal_high, t.protein_min
        if lo <= k0 <= hi and p0 >= need:
            return items
        if k0 > hi:
            return items  # thừa kcal: để bước cân đối khác xử lý, không thêm món
        have = {i.dish_id for i in items}
        best, best_key = None, None
        for d in cands:
            if d.id in have or is_side_dish(d):
                continue
            for s in SERVING_STEPS:
                k, pr = k0 + d.kcal * s, p0 + d.protein_g * s
                if k > hi:
                    continue
                key = (not (lo <= k), pr < need, abs(k - t.kcal), -pr)
                if best_key is None or key < best_key:
                    best, best_key = MealItemDraft(dish_id=d.id, servings=s), key
        return items + [best] if best else items

    def swap(self, s: Session, plan_id: str, day: int, meal: MealType | str, request: str,
             p: UserProfile, t: NutritionTarget) -> tuple[MealPlan, str]:
        meal = MealType(meal)
        repo = PlanRepository(s, self.svc.catalog)
        plan = repo.load_meal_plan(plan_id, t)
        if plan is None:
            raise SwapError("Không tìm thấy thực đơn.")
        dayobj = next((d for d in plan.days if d.day == day), None)
        if dayobj is None:
            raise SwapError(f"Thực đơn không có ngày {day}.")
        old = next((m for m in dayobj.meals if m.meal == meal), None)
        if old is None:
            raise SwapError(f"Ngày {day} không có {MEAL_LABELS_VI[meal].lower()}.")
        budget = max(150.0, t.kcal - (dayobj.totals.kcal - old.totals.kcal))
        others_p = sum(m.totals.protein_g for m in dayobj.meals if m.meal != meal)
        budget_p = max(10.0, t.protein_g - others_p)
        exclude = {i.dish_id for i in old.items if i.dish_id not in ("com_trang", "com_gao_lut")}
        # Món chính đã đủ MAX_REPEAT ngày ở phần còn lại của tuần thì không được chọn thêm
        # (trừ khi chính ngày này đã có món đó ở bữa khác: không tăng số ngày).
        same_day = {i.dish_id for m in dayobj.meals if m.meal != meal for i in m.items}
        rest = [d if d.day != day else d.model_copy(update={"meals": [m for m in d.meals if m.meal != meal]})
                for d in plan.days]
        exclude |= {k for k, n in week_counts(rest, self.svc.catalog).items() if n >= MAX_REPEAT and k not in same_day}
        cands = self.svc.dish_filter.rank_candidates(meal, budget, p, exclude=exclude, top=TOP_CANDIDATES)
        # cho phép thêm cơm/rau ăn kèm cho bữa chính
        if meal in (MealType.lunch, MealType.dinner):
            extra = [d for d in self.svc.dish_filter.filter(p) if meal in d.meal_types and d not in cands
                     and (d.id in ("com_trang", "com_gao_lut") or ("soup" in d.tags and d.kcal < 200)
                          or d.id.startswith("rau"))]
            cands = cands + extra[:6]
        if not cands:
            raise SwapError("Không tìm được món thay thế phù hợp với hồ sơ của bạn.")
        cand_ids = {d.id for d in cands}
        system, user = self.svc.prompts.render(
            "swap_meal", budget=fmt_num(budget), protein=fmt_num(budget_p), meal=MEAL_LABELS_VI[meal], day=day,
            current=", ".join(f"{i.name}×{i.servings:g}" for i in old.items), request=request,
            table=dish_table(cands, with_meals=False),
        )
        ctx = {"meal": meal.value, "budget_kcal": budget, "budget_protein": budget_p, "request": request,
               "candidates": [d.model_dump(mode="json") for d in cands]}
        draft: SwapDraft | None = None
        for _ in range(2):
            try:
                d = self.svc.llm.structured("swap_meal", system, user, SwapDraft, context=ctx, temperature=0.5)
            except Exception:
                break
            if all(i.dish_id in cand_ids for i in d.items):
                draft = d
                break
            user += "\n\nLần trước có mã món ngoài danh sách ứng viên. Chỉ dùng mã trong danh sách."
        reason = draft.reason if draft else "Chọn món ứng viên gần ngân sách kcal nhất."
        blocked = self.blocked_requests(request, p)
        if blocked:
            # lý do của LLM có thể nhắc lại món bị cấm: thay bằng thông báo do code viết
            reason = " ".join(blocked) + " Đã chọn món khác phù hợp với hồ sơ thay thế."
        items = draft.items if draft else [MealItemDraft(dish_id=cands[0].id, servings=1)]
        items = self._fit_servings(dayobj, meal, items, t)
        items = self._top_up(items, dayobj, meal, cands, t)
        new_items = [self.svc.calc.item(i.dish_id, i.servings) for i in items]
        dayobj.meals = [PlanMeal(meal=meal, items=new_items, totals=self.svc.calc.totals(new_items))
                        if m.meal == meal else m for m in dayobj.meals]
        new_day = self.svc.calc.recompute_day(dayobj)
        days = [new_day if d.day == day else d for d in plan.days]
        # Bữa mới làm ngày thiếu đạm: cân lại bằng các bữa khác, giữ nguyên bữa người dùng vừa chọn
        allowed = self.svc.dish_filter.filter(p)
        days = boost_protein(self.svc, days, t, allowed, only_day=day, locked_meals={meal})
        # chỉ sửa khi ngày còn lỗi: người dùng chỉ yêu cầu đổi một bữa, không tự ý chỉnh các bữa khác
        days = rebalance(self.svc, days, t, allowed, only_day=day, locked_meals={meal}, polish=False)
        report = self.svc.validator.validate(days, t, p)
        new = MealPlan(
            profile_id=plan.profile_id, parent_plan_id=plan.id, version=plan.version + 1, mode=plan.mode,
            status=PlanStatus.valid if report.valid else PlanStatus.invalid, days=days, report=report, target=t,
            distinct_dishes=len({i.dish_id for d in days for m in d.meals for i in m.items}),
        )
        report.repair_rounds = plan.report.repair_rounds if plan.report else 0
        repo.save_meal_plan(new)
        return new, reason
