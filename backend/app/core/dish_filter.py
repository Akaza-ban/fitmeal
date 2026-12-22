"""DishFilter: lọc món theo hồ sơ trước khi gửi cho LLM."""
from __future__ import annotations

from app.db.catalog import CatalogStore
from app.models.enums import MealType, expand_allergens
from app.models.schemas import Dish, UserProfile

MIN_PER_MEAL = 5
# Một món không được đắt hơn tỷ lệ này của ngân sách ngày
BUDGET_SHARE_PER_DISH = 0.45


class DishFilter:
    def __init__(self, catalog: CatalogStore):
        self.catalog = catalog

    @staticmethod
    def allowed(d: Dish, p: UserProfile) -> bool:
        if set(d.allergens) & expand_allergens(p.allergens):
            return False
        if set(d.tags) & set(p.excluded_tags):
            return False
        if p.budget_vnd_per_day and d.price_vnd > p.budget_vnd_per_day * BUDGET_SHARE_PER_DISH:
            return False
        return True

    def filter(self, p: UserProfile) -> list[Dish]:
        return [d for d in self.catalog.all_dishes() if self.allowed(d, p)]

    @staticmethod
    def thin_meals(candidates: list[Dish], meals: list[MealType]) -> list[MealType]:
        """Các loại bữa còn ít hơn MIN_PER_MEAL món sau khi lọc."""
        return [m for m in meals if sum(1 for d in candidates if m in d.meal_types) < MIN_PER_MEAL]

    def rank_candidates(self, meal: MealType, kcal_budget: float, p: UserProfile,
                        exclude: set[str] | None = None, top: int = 15) -> list[Dish]:
        exclude = exclude or set()
        pool = [d for d in self.filter(p) if meal in d.meal_types and d.id not in exclude]
        # Món đơn lẻ gần ngân sách nhất, hoặc món chính ~60% ngân sách (ăn kèm cơm/rau)
        def score(d: Dish) -> float:
            return min(abs(d.kcal - kcal_budget), abs(d.kcal - 0.6 * kcal_budget) + 20)
        return sorted(pool, key=score)[:top]
