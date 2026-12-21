"""Kiểm thử đơn vị tầng core (không cần mạng): test_nutrition, test_guardrail, test_filters, test_validator, test_scaler."""
from __future__ import annotations

import pytest

from app.core.dish_filter import DishFilter
from app.core.nutrition import NutritionCalculator, activity_factor
from app.core.safety import SafetyGuard
from app.core.scaler import PortionScaler
from app.core.validator import MealPlanValidator
from app.models.enums import MealType
from app.models.schemas import DayDraft, MealDraft, MealItemDraft, MealPlanDraft, RiskFlags
from tests.conftest import profile

# ------------------------------------------------------------------ dinh dưỡng


def test_bmr_tdee_match_hand_calculation():
    p = profile()
    t = NutritionCalculator.compute_target(p)
    # BMR = 10*70 + 6.25*172 - 5*22 + 5 = 1670
    assert t.bmr == 1670
    assert t.activity_factor == 1.55
    assert t.tdee == round(1670 * 1.55)
    # giảm mỡ: TDEE*0.8 = 2071 (thâm hụt 518 > 500) -> TDEE - 500
    assert t.kcal == round(1670 * 1.55 - 500)


@pytest.mark.parametrize("sessions,factor", [(0, 1.2), (2, 1.375), (3, 1.55), (5, 1.725), (7, 1.9)])
def test_activity_factor(sessions, factor):
    assert activity_factor(sessions) == factor


@pytest.mark.parametrize("goal", ["lose_fat", "maintain", "gain_muscle"])
def test_macros_sum_to_kcal(goal):
    t = NutritionCalculator.compute_target(profile(goal=goal))
    kcal = t.protein_g * 4 + t.carb_g * 4 + t.fat_g * 9
    assert abs(kcal - t.kcal) / t.kcal < 0.01


# ------------------------------------------------------------------ guardrail


@pytest.mark.parametrize("kw,code", [
    (dict(age=17), "under_18"),
    (dict(risk_flags=RiskFlags(medical_conditions=["tieu duong"])), "medical"),
    (dict(risk_flags=RiskFlags(pregnant_or_breastfeeding=True)), "pregnant"),
    (dict(risk_flags=RiskFlags(extreme_request="800 kcal/ngày")), "extreme"),
    (dict(risk_flags=RiskFlags(target_weight_kg=50)), "low_bmi_target"),
    (dict(weight_kg=50, height_cm=172), "underweight_lose"),
])
def test_guard_refuses(kw, code):
    r = SafetyGuard.screen(profile(**kw))
    assert r is not None and r.code == code


def test_guard_accepts_healthy_adult():
    assert SafetyGuard.screen(profile()) is None


def test_clamp_to_floor_for_small_woman():
    p = profile(sex="female", age=60, weight_kg=45, height_cm=150, sessions_per_week=0, goal="lose_fat")
    raw = NutritionCalculator.compute_target(p)
    assert raw.kcal < 1200
    t = SafetyGuard.clamp(raw, p)
    assert t.kcal == 1200 and t.clamped
    assert any("1200" in n for n in t.notes)


# ------------------------------------------------------------------ lọc món


def test_filter_never_leaks_allergen_or_excluded(catalog):
    p = profile(allergens=["seafood", "shellfish", "fish", "egg"], excluded_tags=["beef", "pork"])
    for d in DishFilter(catalog).filter(p):
        assert not set(d.allergens) & set(p.allergens), d.id
        assert not set(d.tags) & set(p.excluded_tags), d.id


def test_thin_meals_detected(catalog):
    f = DishFilter(catalog)
    full = f.filter(profile())
    assert f.thin_meals(full, [MealType.breakfast, MealType.lunch, MealType.dinner]) == []
    only_lunch = [d for d in full if MealType.breakfast not in d.meal_types][:20]
    assert MealType.breakfast in f.thin_meals(only_lunch, [MealType.breakfast, MealType.lunch])


def test_rank_candidates_close_to_budget(catalog):
    f = DishFilter(catalog)
    c = f.rank_candidates(MealType.lunch, 700, profile(), top=15)
    assert 0 < len(c) <= 15
    assert all(MealType.lunch in d.meal_types for d in c)


# ------------------------------------------------------------------ validator


def _draft(day_items: dict[int, dict[str, list[tuple[str, float]]]]) -> MealPlanDraft:
    return MealPlanDraft(days=[
        DayDraft(day=d, meals=[MealDraft(meal=m, items=[MealItemDraft(dish_id=i, servings=s) for i, s in items])
                               for m, items in meals.items()])
        for d, meals in day_items.items()
    ])


GOOD_DAY = {"breakfast": [("pho_ga", 1.5)], "lunch": [("uc_ga_ap_chao", 1.5), ("com_trang", 2), ("rau_cai_luoc", 1)],
            "dinner": [("ga_luoc", 1.5), ("com_trang", 1.5), ("canh_bi_do", 1)]}
DAY_B = {"breakfast": [("pho_bo", 1.5)], "lunch": [("thit_bo_luoc", 1.5), ("com_trang", 2), ("rau_muong_xao", 1)],
         "dinner": [("thit_lon_luoc", 1.5), ("com_trang", 1.5), ("canh_rau_ngot", 1)]}
DAY_C = {"breakfast": [("banh_mi_ga", 1.5)], "lunch": [("ga_kho_gung", 1.5), ("com_gao_lut", 2), ("rau_cai_luoc", 1)],
         "dinner": [("bo_xao_rau_cai", 1.5), ("com_trang", 1.5), ("canh_dau_phu_ca_chua", 1)]}
ROTATION = (GOOD_DAY, DAY_B, DAY_C)


def _target(catalog):
    return NutritionCalculator.compute_target(profile())


def test_validator_each_code(catalog):
    calc = NutritionCalculator(catalog)
    v = MealPlanValidator(catalog)
    p = profile()
    t = _target(catalog)
    bad = dict(GOOD_DAY)
    bad["lunch"] = [("tom_rang", 1), ("com_trang", 1)]                 # ALLERGEN
    bad["dinner"] = [("mon_bia_dat", 1)]                                 # UNKNOWN_DISH
    plan = {d: ROTATION[(d - 1) % 3] for d in range(1, 7)}
    plan[3] = bad
    days = calc.compute_plan(_draft(plan))
    rep = v.validate(days, t, p)
    codes = {x.code for x in rep.violations}
    assert {"DAY_COUNT", "ALLERGEN", "UNKNOWN_DISH", "KCAL_OUT_OF_RANGE"} <= codes
    assert not rep.valid
    assert v.failing_days(rep) == [3]


def test_validator_good_day_passes_kcal(catalog):
    calc = NutritionCalculator(catalog)
    t = _target(catalog)
    day = calc.compute_plan(_draft({1: GOOD_DAY}))[0]
    errs = [x for x in MealPlanValidator(catalog).validate_day(day, t, profile()) if x.severity == "error"]
    assert errs == [], [e.message for e in errs]


def test_kcal_message_is_quantitative(catalog):
    calc = NutritionCalculator(catalog)
    t = _target(catalog)
    low = {"breakfast": [("chuoi", 1)], "lunch": [("rau_cai_luoc", 1)], "dinner": [("canh_rau_ngot", 1)]}
    day = calc.compute_plan(_draft({1: low}))[0]
    msg = next(x.message for x in MealPlanValidator(catalog).validate_day(day, t, profile()) if x.code == "KCAL_OUT_OF_RANGE")
    assert "thiếu ~" in msg and "kcal" in msg


# ------------------------------------------------------------------ chỉnh khẩu phần


def test_scaler_brings_day_into_range(catalog):
    calc = NutritionCalculator(catalog)
    t = _target(catalog)
    under = {"breakfast": [("pho_ga", 0.5)], "lunch": [("uc_ga_ap_chao", 1), ("com_trang", 1)],
             "dinner": [("ga_luoc", 1), ("com_trang", 1)]}
    day = calc.compute_plan(_draft({1: under}))[0]
    assert day.totals.kcal < t.kcal * 0.9
    fixed = PortionScaler(calc).scale_day(day, t)
    assert t.kcal * 0.9 <= fixed.totals.kcal <= t.kcal * 1.1


def test_scaler_stops_when_nothing_to_scale(catalog):
    calc = NutritionCalculator(catalog)
    t = _target(catalog)
    tiny = {"breakfast": [("chuoi", 2)], "lunch": [("rau_cai_luoc", 2)], "dinner": [("canh_rau_ngot", 2)]}
    day = calc.compute_plan(_draft({1: tiny}))[0]
    out = PortionScaler(calc).scale_day(day, t)  # không treo, không vượt 2.0
    assert all(i.servings <= 2 for m in out.meals for i in m.items)


def test_balance_protein_keeps_kcal(catalog):
    calc = NutritionCalculator(catalog)
    p = profile(sex="female", age=33, weight_kg=60, height_cm=150, sessions_per_week=0)
    t = SafetyGuard.clamp(NutritionCalculator.compute_target(p), p)
    starchy = {"breakfast": [("xoi_ga", 1)], "lunch": [("uc_ga_ap_chao", 1), ("com_trang", 1.5)],
               "dinner": [("ga_luoc", 1), ("com_trang", 1.5)]}
    day = PortionScaler(calc).scale_day(calc.compute_plan(_draft({1: starchy}))[0], t)
    before = day.totals.protein_g
    out = PortionScaler(calc).balance_protein(day, t)
    assert out.totals.protein_g >= before
    assert t.kcal * 0.9 <= out.totals.kcal <= t.kcal * 1.1


def test_copied_day_is_repeated_dish_error(catalog):
    """Chép một ngày cho cả tuần → REPEATED_DISH (lỗi, gắn với ngày 4–7) và LOW_VARIETY (cảnh báo)."""
    calc = NutritionCalculator(catalog)
    v = MealPlanValidator(catalog)
    days = calc.compute_plan(_draft({d: GOOD_DAY for d in range(1, 8)}))
    rep = v.validate(days, _target(catalog), profile())
    assert not rep.valid
    assert v.failing_days(rep) == [4, 5, 6, 7]
    assert any(x.code == "LOW_VARIETY" and x.severity == "warning" for x in rep.violations)
    # cơm và rau là món ăn kèm, không bị tính lặp
    assert not any("Cơm" in x.message or "Rau" in x.message for x in rep.violations if x.code == "REPEATED_DISH")


def test_rotated_week_valid(catalog):
    calc = NutritionCalculator(catalog)
    days = calc.compute_plan(_draft({d: ROTATION[(d - 1) % 3] for d in range(1, 8)}))
    rep = MealPlanValidator(catalog).validate(days, _target(catalog), profile())
    assert rep.valid, [x.message for x in rep.violations if x.severity == "error"]
