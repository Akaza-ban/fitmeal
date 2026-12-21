"""Services: gom các thành phần dùng chung, khởi tạo một lần khi chạy app."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.core.dish_filter import DishFilter
from app.core.nutrition import NutritionCalculator
from app.core.safety import SafetyGuard
from app.core.scaler import PortionScaler
from app.core.validator import MealPlanValidator
from app.core.workout import ExerciseFilter, WorkoutValidator
from app.db.catalog import CatalogStore
from app.llm.cached import CachedLLMClient
from app.llm.factory import PromptRepository

if TYPE_CHECKING:
    from app.rag.retriever import HybridRetriever


@dataclass
class Services:
    catalog: CatalogStore
    llm: CachedLLMClient
    prompts: PromptRepository
    calc: NutritionCalculator
    guard: SafetyGuard
    dish_filter: DishFilter
    validator: MealPlanValidator
    scaler: PortionScaler
    exercise_filter: ExerciseFilter
    workout_validator: WorkoutValidator
    retriever: "HybridRetriever"
    rag_top_k: int = 5

    @classmethod
    def build(cls, catalog: CatalogStore, llm: CachedLLMClient, prompts: PromptRepository | None = None,
              retriever: "HybridRetriever | None" = None, rag_top_k: int = 5) -> "Services":
        from app.rag.factory import build_retriever

        calc = NutritionCalculator(catalog)
        return cls(
            catalog=catalog, llm=llm, prompts=prompts or PromptRepository(), calc=calc, guard=SafetyGuard(),
            dish_filter=DishFilter(catalog), validator=MealPlanValidator(catalog), scaler=PortionScaler(calc),
            exercise_filter=ExerciseFilter(catalog), workout_validator=WorkoutValidator(catalog),
            retriever=retriever or build_retriever(catalog), rag_top_k=rag_top_k,
        )
