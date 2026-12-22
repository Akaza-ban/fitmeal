"""Dị ứng "hải sản" phải loại cả cá và giáp xác/nhuyễn thể, kể cả món chỉ gắn nhãn fish/shellfish."""
from __future__ import annotations

from app.core.dish_filter import DishFilter
from app.core.nutrition import NutritionCalculator
from app.core.validator import MealPlanValidator
from app.models.enums import Allergen, expand_allergens
from tests.conftest import profile
from tests.test_core import GOOD_DAY, ROTATION, _draft

SEA = {Allergen.seafood, Allergen.fish, Allergen.shellfish}


def test_expand_seafood_covers_fish_and_shellfish():
    assert expand_allergens(["seafood"]) == SEA
    assert expand_allergens(["fish"]) == {Allergen.fish}  # chiều ngược lại không mở rộng
    assert expand_allergens(["peanut"]) == {Allergen.peanut}


def test_filter_drops_fish_only_dishes_for_seafood(catalog):
    p = profile(allergens=["seafood"])
    fish_only = [d for d in catalog.all_dishes() if set(d.allergens) & SEA and Allergen.seafood not in d.allergens]
    assert fish_only, "dữ liệu cần có món chỉ gắn nhãn fish/shellfish để test có ý nghĩa"
    allowed = {d.id for d in DishFilter(catalog).filter(p)}
    assert not any(set(d.allergens) & SEA for d in catalog.all_dishes() if d.id in allowed)


def test_fish_allergy_alone_keeps_shrimp(catalog):
    p = profile(allergens=["fish"])
    allowed = DishFilter(catalog).filter(p)
    assert not any(Allergen.fish in d.allergens for d in allowed)
    assert any(Allergen.shellfish in d.allergens for d in allowed) or not any(
        Allergen.shellfish in d.allergens for d in catalog.all_dishes())


def test_validator_flags_fish_dish_for_seafood(catalog):
    p = profile(allergens=["seafood"])
    fish = next(d for d in catalog.all_dishes() if Allergen.fish in d.allergens and Allergen.seafood not in d.allergens)
    plan = {d: ROTATION[(d - 1) % 3] for d in range(1, 8)}
    day = dict(GOOD_DAY)
    day["lunch"] = [(fish.id, 1), ("com_trang", 1)]
    plan[2] = day
    days = NutritionCalculator(catalog).compute_plan(_draft(plan))
    rep = MealPlanValidator(catalog).validate(days, NutritionCalculator.compute_target(p), p)
    assert any(x.code == "ALLERGEN" and x.day == 2 for x in rep.violations)


def test_swap_reports_blocked_dish(catalog):
    from app.pipeline.swap import SwapService
    from tests.conftest import make_services
    svc = SwapService(make_services(catalog))
    p = profile(allergens=["seafood"])
    fish = next(d for d in catalog.all_dishes() if Allergen.fish in d.allergens and Allergen.seafood not in d.allergens)
    notes = svc.blocked_requests(f"Đổi bữa trưa sang {fish.name.lower()} nhé", p)
    assert len(notes) == 1 and fish.name in notes[0] and "cá" in notes[0]
    assert svc.blocked_requests("Đổi sang gà luộc bỏ da", p) == []
    assert svc.blocked_requests(f"Đổi sang {fish.name}", profile(allergens=[])) == []


def test_swap_respects_weekly_repeat(catalog, session):
    """Đổi bữa không được đẩy một món chính lên quá MAX_REPEAT ngày/tuần."""
    import copy

    from app.core.validator import MAX_REPEAT
    from app.pipeline.meal_plan import MealPlanPipeline, week_counts
    from app.pipeline.swap import SwapService
    from tests.conftest import ScriptedLLM, make_services
    from tests.test_pipeline import saved_profile, tpl

    llm = ScriptedLLM({"draft_meal_plan": [{"days": [{**copy.deepcopy(tpl(d)), "day": d} for d in range(1, 8)]}]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    hot = max(week_counts(plan.days, catalog).items(), key=lambda kv: kv[1])
    assert hot[1] == MAX_REPEAT
    day = next(d.day for d in plan.days if hot[0] not in {i.dish_id for m in d.meals for i in m.items})
    # LLM cố chọn đúng món đã đủ số lần
    llm.scripts["swap_meal"] = [{"items": [{"dish_id": hot[0], "servings": 1}], "reason": "thích"}] * 2
    new, _ = SwapService(svc).swap(session, plan.id, day, "lunch", "đổi món", p, t)
    assert week_counts(new.days, catalog).get(hot[0], 0) <= MAX_REPEAT
    assert not any(v.code == "REPEATED_DISH" for v in new.report.violations)


def test_swap_tops_up_too_light_meal(catalog, session):
    """LLM chỉ chọn canh + cơm cho bữa trưa: giữ các món đó và thêm một món chính để ngày hợp lệ."""
    import copy

    from app.pipeline.meal_plan import MealPlanPipeline
    from app.pipeline.swap import SwapService
    from tests.conftest import ScriptedLLM, make_services
    from tests.test_pipeline import saved_profile, tpl

    llm = ScriptedLLM({"draft_meal_plan": [{"days": [{**copy.deepcopy(tpl(d)), "day": d} for d in range(1, 8)]}]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc, age=25, weight_kg=78, height_cm=170)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    light = [{"dish_id": "canh_rau_ngot", "servings": 1}, {"dish_id": "com_gao_lut", "servings": 1}]
    llm.scripts["swap_meal"] = [{"items": light, "reason": "ít dầu mỡ"}] * 2
    new, _ = SwapService(svc).swap(session, plan.id, 2, "lunch", "món ít dầu mỡ", p, t)
    lunch = next(m for m in new.days[1].meals if m.meal.value == "lunch")
    ids = {i.dish_id for i in lunch.items}
    assert {"canh_rau_ngot", "com_gao_lut"} <= ids and len(ids) == 3
    errs = [v for v in new.report.violations if v.severity == "error"]
    assert not errs, errs
