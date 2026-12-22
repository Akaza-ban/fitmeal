"""Dư đạm và biên kcal theo mục tiêu (giảm mỡ không được thừa nhiều, tăng cơ không được thiếu nhiều)."""
from __future__ import annotations

import copy

from app.core.dish_filter import DishFilter
from app.core.nutrition import NutritionCalculator
from app.core.safety import SafetyGuard
from app.core.scaler import PortionScaler
from app.core.validator import MAX_REPEAT, MealPlanValidator, is_side_dish
from app.models.schemas import MealPlanDraft
from app.pipeline.meal_plan import MealPlanPipeline, week_counts
from tests.conftest import ScriptedLLM, make_services, profile
from tests.test_pipeline import saved_profile

# Ngày 1 của hồ sơ tăng cơ trong lần chạy thật với gpt-4o-mini: 204 g đạm (mục tiêu 112 g), 2.910 kcal (mục tiêu 3.062).
HIGH_PROTEIN_DAY = {"day": 1, "meals": [
    {"meal": "breakfast", "items": [{"dish_id": "pho_bo", "servings": 1}, {"dish_id": "sua_dau_nanh", "servings": 1},
                                    {"dish_id": "chuoi", "servings": 1}, {"dish_id": "xoi_ga", "servings": 1.5}]},
    {"meal": "lunch", "items": [{"dish_id": "ga_kho_gung", "servings": 2}, {"dish_id": "com_trang", "servings": 2},
                                {"dish_id": "canh_chua_ca", "servings": 1}]},
    {"meal": "dinner", "items": [{"dish_id": "chao_ga", "servings": 1}, {"dish_id": "rau_cai_luoc", "servings": 1},
                                 {"dish_id": "thit_bo_luoc", "servings": 1}]},
]}


def _gain():
    return profile(age=21, weight_kg=62, height_cm=175, goal="gain_muscle", sessions_per_week=5,
                   allergens=[], excluded_tags=["pork"])


def _target(p):
    return SafetyGuard.clamp(NutritionCalculator.compute_target(p), p)


def _day(catalog, raw):
    return NutritionCalculator(catalog).compute_plan(MealPlanDraft(days=[raw]))[0]


def test_kcal_band_follows_goal():
    lose = _target(profile(age=25, weight_kg=78, height_cm=170, goal="lose_fat"))
    gain = _target(_gain())
    keep = _target(profile(goal="maintain"))
    assert (round(lose.kcal_low / lose.kcal, 2), round(lose.kcal_high / lose.kcal, 2)) == (0.90, 1.05)
    assert (round(gain.kcal_low / gain.kcal, 2), round(gain.kcal_high / gain.kcal, 2)) == (0.95, 1.10)
    assert (round(keep.kcal_low / keep.kcal, 2), round(keep.kcal_high / keep.kcal, 2)) == (0.90, 1.10)


def test_validator_flags_high_protein(catalog):
    p = _gain()
    t = _target(p)
    day = _day(catalog, HIGH_PROTEIN_DAY)
    codes = {v.code for v in MealPlanValidator(catalog).validate_day(day, t, p)}
    assert "PROTEIN_HIGH" in codes
    # tăng cơ: thiếu quá 5 % kcal là lỗi (trước đây phải thiếu tới 10 %)
    light = t.model_copy(update={"kcal": day.totals.kcal / 0.93, "tdee": day.totals.kcal / 0.93 / 1.1})
    assert any(v.code == "KCAL_OUT_OF_RANGE" for v in MealPlanValidator(catalog).validate_day(day, light, p))


def test_rebalance_fixes_high_protein_gain_day(catalog):
    p = _gain()
    t = _target(p)
    day = _day(catalog, HIGH_PROTEIN_DAY)
    cands = DishFilter(catalog).filter(p)
    fixed = PortionScaler(NutritionCalculator(catalog)).rebalance_day(day, t, cands)
    T = fixed.totals
    assert t.protein_min <= T.protein_g <= t.protein_max
    assert t.kcal_low <= T.kcal <= t.kcal_high
    assert T.carb_g > day.totals.carb_g  # năng lượng bù bằng tinh bột chứ không bằng thịt
    errs = [v for v in MealPlanValidator(catalog).validate_day(fixed, t, p) if v.severity == "error"]
    assert not errs, errs
    assert all(i.dish_id in {c.id for c in cands} | {i.dish_id for m in day.meals for i in m.items}
               for m in fixed.meals for i in m.items)


def test_rebalance_respects_lock_and_weekly_repeat(catalog):
    p = _gain()
    t = _target(p)
    day = _day(catalog, HIGH_PROTEIN_DAY)
    cands = DishFilter(catalog).filter(p)
    full = {c.id: MAX_REPEAT for c in cands if not is_side_dish(c)}  # mọi món chính đã đủ số lần trong tuần
    fixed = PortionScaler(NutritionCalculator(catalog)).rebalance_day(day, t, cands, full, locked_meals={"lunch"})
    lunch_before = [(i.dish_id, i.servings) for m in day.meals if m.meal.value == "lunch" for i in m.items]
    lunch_after = [(i.dish_id, i.servings) for m in fixed.meals if m.meal.value == "lunch" for i in m.items]
    assert lunch_before == lunch_after
    before = {i.dish_id for m in day.meals for i in m.items if not is_side_dish(catalog.dish(i.dish_id))}
    after = {i.dish_id for m in fixed.meals for i in m.items if not is_side_dish(catalog.dish(i.dish_id))}
    assert after <= before  # không đổi sang món chính mới nào


def test_pipeline_fixes_high_protein_when_llm_never_does(session, catalog):
    raw = [{**copy.deepcopy(HIGH_PROTEIN_DAY), "day": d} for d in range(1, 8)]
    llm = ScriptedLLM({"draft_meal_plan": [{"days": raw}], "repair_days": [{"days": raw}] * 3})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc, age=21, weight_kg=62, height_cm=175, goal="gain_muscle",
                         sessions_per_week=5, allergens=[], excluded_tags=["pork"])
    plan = MealPlanPipeline(svc).generate(session, p, t)
    errs = [v for v in plan.report.violations if v.severity == "error"]
    assert not errs, errs
    assert plan.status.value == "scaled"
    for d in plan.days:
        assert t.protein_min <= d.totals.protein_g <= t.protein_max
        assert t.kcal_low <= d.totals.kcal <= t.kcal_high
    assert max(week_counts(plan.days, catalog).values()) <= MAX_REPEAT
    draft_prompt = next(u for task, u in llm.calls if task == "draft_meal_plan")
    assert f"{t.protein_max:.0f}" in draft_prompt.replace(".", "")


def test_lose_fat_day_over_five_percent_is_trimmed(catalog):
    """Giảm mỡ: ngày thừa 7,5 % kcal trước đây hợp lệ, giờ là lỗi và được code cắt bớt."""
    p = profile(age=25, weight_kg=78, height_cm=170, allergens=[])
    base = _target(p)
    day = _day(catalog, HIGH_PROTEIN_DAY)
    kcal = day.totals.kcal / 1.075
    t = base.model_copy(update={"kcal": kcal, "tdee": kcal + 500, "protein_g": day.totals.protein_g / 1.1})
    assert t.kcal * 1.05 < day.totals.kcal <= t.kcal * 1.10
    assert any(v.code == "KCAL_OUT_OF_RANGE" for v in MealPlanValidator(catalog).validate_day(day, t, p))
    fixed = PortionScaler(NutritionCalculator(catalog)).rebalance_day(day, t, DishFilter(catalog).filter(p))
    assert t.kcal_low <= fixed.totals.kcal <= t.kcal_high
    assert t.protein_min <= fixed.totals.protein_g <= t.protein_max


def test_rebalance_fixes_failing_days_before_polishing(catalog):
    """Ngày lỗi phải được sửa trước khi các ngày hợp lệ được tinh chỉnh (không để hết lượt lặp món)."""
    from app.pipeline.meal_plan import rebalance

    p = _gain()
    t = _target(p)
    svc = make_services(catalog)
    calc = NutritionCalculator(catalog)
    bad = _day(catalog, {**copy.deepcopy(HIGH_PROTEIN_DAY), "day": 7})
    ok = PortionScaler(calc).rebalance_day(_day(catalog, HIGH_PROTEIN_DAY), t, DishFilter(catalog).filter(p))
    days = [ok.model_copy(update={"day": d}, deep=True) for d in range(1, 7)] + [bad]
    out = rebalance(svc, days, t, DishFilter(catalog).filter(p))
    v = MealPlanValidator(catalog)
    assert not [x for x in v.validate_day(out[-1], t, p) if x.severity == "error"]
