"""CatalogStore: nạp toàn bộ món ăn và bài tập vào bộ nhớ khi khởi động."""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.tables import DishRow, ExerciseRow
from app.models.schemas import Dish, Exercise


class CatalogStore:
    def __init__(self, dishes: list[Dish], exercises: list[Exercise]):
        self.dishes: dict[str, Dish] = {d.id: d for d in dishes}
        self.exercises: dict[str, Exercise] = {e.id: e for e in exercises}

    # ---- truy vấn
    def dish(self, dish_id: str) -> Dish | None:
        return self.dishes.get(dish_id)

    def exercise(self, exercise_id: str) -> Exercise | None:
        return self.exercises.get(exercise_id)

    def all_dishes(self) -> list[Dish]:
        return list(self.dishes.values())

    def all_exercises(self) -> list[Exercise]:
        return list(self.exercises.values())

    # ---- nạp
    @classmethod
    def from_json(cls, data_dir: Path) -> "CatalogStore":
        dishes = [Dish(**d) for d in json.loads((data_dir / "dishes.json").read_text(encoding="utf-8"))]
        exercises = [Exercise(**e) for e in json.loads((data_dir / "exercises.json").read_text(encoding="utf-8"))]
        return cls(dishes, exercises)

    @classmethod
    def load(cls, session: Session, data_dir: Path) -> "CatalogStore":
        """Đồng bộ tệp JSON vào bảng dishes/exercises (upsert) rồi nạp vào bộ nhớ."""
        store = cls.from_json(data_dir)
        for d in store.dishes.values():
            session.merge(DishRow(**d.model_dump(mode="json")))
        for e in store.exercises.values():
            session.merge(ExerciseRow(**e.model_dump(mode="json")))
        session.flush()
        # Món đã có trong DB nhưng không còn trong JSON vẫn được giữ (kế hoạch cũ tham chiếu tới)
        db_dishes = session.scalars(select(DishRow)).all()
        for row in db_dishes:
            if row.id not in store.dishes:
                store.dishes[row.id] = Dish.model_validate(row, from_attributes=True)
        return store
