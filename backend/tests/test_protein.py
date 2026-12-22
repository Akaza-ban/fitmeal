"""Thực đơn thiếu đạm: lưới an toàn đổi món chính sang món giàu đạm hơn (code, không LLM)."""
from __future__ import annotations

import copy

from app.core.dish_filter import DishFilter
from app.core.nutrition import NutritionCalculator
from app.core.safety import SafetyGuard
from app.core.scaler import PortionScaler
from app.core.validator import MAX_REPEAT, MealPlanValidator
from app.models.schemas import MealPlanDraft
from app.pipeline.meal_plan import MealPlanPipeline, protein_dishes
from app.pipeline.swap import SwapService
from tests.conftest import ScriptedLLM, make_services, profile
from tests.test_pipeline import saved_profile, tpl

# Ngày lấy từ một lần chạy thật với gpt-4o-mini: kcal sát trần, mọi món đều ít đạm,
# chỉnh khẩu phần không thể đủ đạm.
LOW_PROTEIN_DAY = {"day": 0, "meals": [
    {"meal": "breakfast", "items": [{"dish_id": "xoi_ga", "servings": 0.5}]},
    {"meal": "lunch", "items": [{"dish_id": "bun_thit_nuong", "servings": 1}, {"dish_id": "com_gao_lut", "servings": 1.5},
                                {"dish_id": "canh_dau_phu_ca_chua", "servings": 2}]},
    {"meal": "dinner", "items": [{"dish_id": "suon_xao_chua_ngot", "servings": 2}, {"dish_id": "com_trang", "servings": 1},
                                 {"dish_id": "bong_cai_xao", "servings": 2}]},
]}


def _p():
    return profile(age=25, weight_kg=78, height_cm=170, allergens=["seafood", "shellfish", "fish"])


def _setup(catalog):
    p = _p()
    t = SafetyGuard.clamp(NutritionCalculator.compute_target(p), p)
    calc = NutritionCalculator(catalog)
    day = calc.compute_plan(MealPlanDraft(days=[{**LOW_PROTEIN_DAY, "day": 3}]))[0]
    return p, t, calc, day


def test_balance_protein_alone_cannot_fix(catalog):
    p, t, calc, day = _setup(catalog)
    assert t.kcal * 0.9 <= day.totals.kcal <= t.kcal * 1.1
    assert day.totals.protein_g < t.protein_g * 0.9
    out = PortionScaler(calc).balance_protein(copy.deepcopy(day), t)
    assert out.totals.protein_g < t.protein_g * 0.9  # lý do cần bước đổi món


def test_swap_for_protein_fixes_day_safely(catalog):
    p, t, calc, day = _setup(catalog)
    cands = DishFilter(catalog).filter(p)
    out = PortionScaler(calc).swap_for_protein(day, t, cands)
    assert out.totals.protein_g >= t.protein_g * 0.9
    assert t.kcal * 0.9 <= out.totals.kcal <= t.kcal * 1.1
    assert out.totals.protein_g <= t.protein_g * 1.15  # không đẩy đạm quá xa mục tiêu
    errors = [v for v in MealPlanValidator(catalog).validate_day(out, t, p) if v.severity == "error"]
    assert errors == []  # không dị ứng, đúng loại bữa, đủ kcal và đạm
    ids = [i.dish_id for m in out.meals for i in m.items]
    assert {"com_trang", "com_gao_lut", "bong_cai_xao"} <= set(ids)  # không đụng cơm, rau, canh


def test_swap_for_protein_respects_weekly_repeats_and_locked_meal(catalog):
    p, t, calc, day = _setup(catalog)
    cands = DishFilter(catalog).filter(p)
    first = PortionScaler(calc).swap_for_protein(copy.deepcopy(day), t, cands)
    new_ids = {i.dish_id for m in first.meals for i in m.items} - {i.dish_id for m in day.meals for i in m.items}
    full = {d: MAX_REPEAT for d in new_ids}  # các món đó đã đủ 3 lần trong tuần
    out = PortionScaler(calc).swap_for_protein(copy.deepcopy(day), t, cands, full, locked_meals={"dinner"})
    ids = {i.dish_id for m in out.meals for i in m.items}
    assert not ids & new_ids
    assert [i.dish_id for i in out.meals[2].items] == [i.dish_id for i in day.meals[2].items]


def test_pipeline_fixes_protein_when_llm_never_does(session, catalog):
    low = {**copy.deepcopy(LOW_PROTEIN_DAY), "day": 3}
    w = {"days": [low if d == 3 else {**copy.deepcopy(tpl(d)), "day": d} for d in range(1, 8)]}
    llm = ScriptedLLM({"draft_meal_plan": [w], "repair_days": [{"days": [low]}] * 3})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc, age=25, weight_kg=78, height_cm=170)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    assert plan.report.repair_rounds == 3
    assert not any(v.code == "PROTEIN_LOW" for v in plan.report.violations)
    assert plan.status.value == "scaled"
    d3 = next(d for d in plan.days if d.day == 3)
    assert d3.totals.protein_g >= t.protein_g * 0.9
    # LLM được gợi ý món giàu đạm ngay từ đầu
    draft_prompt = next(u for task, u in llm.calls if task == "draft_meal_plan")
    assert "uc_ga_ap_chao" in draft_prompt or "ga_luoc" in draft_prompt


def test_swap_keeps_user_meal_and_restores_protein(session, catalog):
    llm = ScriptedLLM({"draft_meal_plan": [{"days": [{**copy.deepcopy(tpl(d)), "day": d} for d in range(1, 8)]}]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    # người dùng đổi bữa trưa sang món rất ít đạm
    cands = svc.dish_filter.rank_candidates("lunch", 700, p, exclude={"uc_ga_ap_chao"}, top=15)
    weak = min(cands, key=lambda d: d.protein_g / d.kcal)
    llm.scripts["swap_meal"] = [{"items": [{"dish_id": weak.id, "servings": 1}, {"dish_id": "com_trang", "servings": 1}],
                                 "reason": "nhẹ bụng"}] * 2
    new, _ = SwapService(svc).swap(session, plan.id, 1, "lunch", "ăn nhẹ thôi", p, t)
    d1 = new.days[0]
    lunch = next(m for m in d1.meals if m.meal.value == "lunch")
    assert {i.dish_id for i in lunch.items} == {weak.id, "com_trang"}  # giữ lựa chọn của người dùng
    assert d1.totals.protein_g >= t.protein_g * 0.9 or not new.report.valid


def test_protein_dishes_hint_sorted_by_density(catalog):
    hint = protein_dishes(DishFilter(catalog).filter(_p()), n=3)
    assert hint.split(",")[0].startswith(("whey", "uc_ga_ap_chao"))
    assert "tom_rang" not in hint and "ca_" not in hint  # đã lọc dị ứng hải sản/cá
