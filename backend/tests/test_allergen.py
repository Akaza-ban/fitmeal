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
