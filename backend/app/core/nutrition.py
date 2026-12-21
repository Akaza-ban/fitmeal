"""NutritionCalculator: tính mục tiêu năng lượng và số liệu thực đơn từ DB.

Không gọi LLM. Mọi con số dinh dưỡng của hệ thống đều đi qua đây.
"""
from __future__ import annotations

from app.db.catalog import CatalogStore
from app.models.enums import Goal, MealType, Sex
from app.models.schemas import (
    MealPlanDraft,
    NutritionTarget,
    PlanDay,
    PlanItem,
    PlanMeal,
    Totals,
    UserProfile,
)

MEAL_ORDER = {MealType.breakfast: 0, MealType.lunch: 1, MealType.snack: 2, MealType.dinner: 3}

PROTEIN_G_PER_KG = {Goal.lose_fat: 2.0, Goal.gain_muscle: 1.8, Goal.maintain: 1.6}

# Tỷ lệ kcal gợi ý theo bữa
MEAL_SHARES = {
    3: {MealType.breakfast: 0.25, MealType.lunch: 0.40, MealType.dinner: 0.35},
    4: {MealType.breakfast: 0.25, MealType.lunch: 0.35, MealType.snack: 0.10, MealType.dinner: 0.30},
}


def activity_factor(sessions_per_week: int) -> float:
    s = sessions_per_week
    if s <= 0:
        return 1.2
    if s <= 2:
        return 1.375
    if s <= 4:
        return 1.55
    if s <= 6:
        return 1.725
    return 1.9


def bmr_mifflin(p: UserProfile) -> float:
    base = 10 * p.weight_kg + 6.25 * p.height_cm - 5 * p.age
    return base + (5 if p.sex == Sex.male else -161)


def expected_meals(meals_per_day: int) -> list[MealType]:
    return list(MEAL_SHARES[4 if meals_per_day >= 4 else 3].keys())


def meal_shares(meals_per_day: int) -> dict[MealType, float]:
    return MEAL_SHARES[4 if meals_per_day >= 4 else 3]


class NutritionCalculator:
    def __init__(self, catalog: CatalogStore):
        self.catalog = catalog

    # ------------------------------------------------------------ mục tiêu
    @staticmethod
    def compute_target(p: UserProfile) -> NutritionTarget:
        bmr = bmr_mifflin(p)
        af = activity_factor(p.sessions_per_week)
        tdee = bmr * af
        notes: list[str] = []
        if p.goal == Goal.lose_fat:
            kcal = tdee * 0.8
            if tdee - kcal > 500:
                kcal = tdee - 500
            notes.append("Giảm mỡ: TDEE × 0,8, thâm hụt tối đa 500 kcal/ngày.")
        elif p.goal == Goal.gain_muscle:
            kcal = tdee * 1.1
            notes.append("Tăng cơ: TDEE × 1,1.")
        else:
            kcal = tdee
            notes.append("Giữ cân: ăn bằng TDEE.")
        return NutritionCalculator.split_macros(p, bmr, af, tdee, kcal, notes)

    @staticmethod
    def split_macros(p: UserProfile, bmr: float, af: float, tdee: float, kcal: float,
                     notes: list[str], clamped: bool = False) -> NutritionTarget:
        protein = PROTEIN_G_PER_KG[p.goal] * p.weight_kg
        fat = kcal * 0.25 / 9
        carb = (kcal - protein * 4 - fat * 9) / 4
        if carb * 4 < kcal * 0.20:
            protein = 1.6 * p.weight_kg
            carb = (kcal - protein * 4 - fat * 9) / 4
            notes.append("Tinh bột dưới 20% nên hạ đạm về 1,6 g/kg.")
        return NutritionTarget(
            bmr=round(bmr), tdee=round(tdee), activity_factor=af, kcal=round(kcal),
            protein_g=round(protein), carb_g=round(max(carb, 0)), fat_g=round(fat),
            clamped=clamped, notes=notes,
        )

    # ------------------------------------------------------------ thực đơn
    def item(self, dish_id: str, servings: float) -> PlanItem:
        d = self.catalog.dish(dish_id)
        if d is None:  # món bịa: giữ lại để validator báo UNKNOWN_DISH
            return PlanItem(dish_id=dish_id, name=f"(không có trong DB: {dish_id})", servings=servings,
                            kcal=0, protein_g=0, carb_g=0, fat_g=0)
        return PlanItem(
            dish_id=d.id, name=d.name, servings=servings,
            kcal=round(d.kcal * servings, 1), protein_g=round(d.protein_g * servings, 1),
            carb_g=round(d.carb_g * servings, 1), fat_g=round(d.fat_g * servings, 1),
            price_vnd=int(d.price_vnd * servings),
        )

    @staticmethod
    def totals(items) -> Totals:
        t = Totals()
        for it in items:
            src = it.totals if hasattr(it, "totals") else it
            t.kcal += src.kcal
            t.protein_g += src.protein_g
            t.carb_g += src.carb_g
            t.fat_g += src.fat_g
            t.price_vnd += src.price_vnd
        return Totals(kcal=round(t.kcal, 1), protein_g=round(t.protein_g, 1), carb_g=round(t.carb_g, 1),
                      fat_g=round(t.fat_g, 1), price_vnd=t.price_vnd)

    def recompute_day(self, day: PlanDay) -> PlanDay:
        meals = []
        for m in sorted(day.meals, key=lambda m: MEAL_ORDER[m.meal]):
            items = [self.item(i.dish_id, i.servings) for i in m.items]
            meals.append(PlanMeal(meal=m.meal, items=items, totals=self.totals(items)))
        return PlanDay(day=day.day, meals=meals, totals=self.totals(meals))

    def compute_plan(self, draft: MealPlanDraft) -> list[PlanDay]:
        days: list[PlanDay] = []
        for dd in sorted(draft.days, key=lambda d: d.day):
            meals = []
            for md in sorted(dd.meals, key=lambda m: MEAL_ORDER[m.meal]):
                items = [self.item(i.dish_id, i.servings) for i in md.items]
                meals.append(PlanMeal(meal=md.meal, items=items, totals=self.totals(items)))
            days.append(PlanDay(day=dd.day, meals=meals, totals=self.totals(meals)))
        return days
