"""Truy xuất theo MỤC TIÊU ("ăn gì để giảm cân", "bữa nào tốt cho tăng cơ").

Tài liệu món ăn không chứa chữ "giảm cân", nên tìm theo từ khóa / vector không trả lời được loại câu này.
Thay vào đó CODE xếp hạng các món / bài (đã lọc theo hồ sơ và ràng buộc của câu hỏi) bằng tiêu chí dinh dưỡng
của mục tiêu; LLM chỉ giải thích thứ hạng đó. Tiêu chí:
  giảm cân / giảm mỡ: tỷ lệ năng lượng từ đạm cao, từ chất béo thấp, năng lượng vừa phải (≤ 550 kcal/phần)
  tăng cơ:            nhiều gam đạm mỗi phần, đủ năng lượng (≥ 350 kcal/phần)
"""
from __future__ import annotations

from app.models.schemas import Dish, Exercise
from app.rag.documents import MEAL_VI
from app.rag.retriever import Hit

GOAL_VI = {"lose_fat": "giảm cân / giảm mỡ", "gain_muscle": "tăng cơ"}
CRITERIA = {
    "lose_fat": "nhiều đạm so với năng lượng, ít chất béo, năng lượng vừa phải; bài tập ưu tiên cardio và bài nhiều nhóm cơ",
    "gain_muscle": "nhiều gam đạm mỗi phần và đủ năng lượng; bài tập ưu tiên sức mạnh, nhiều nhóm cơ",
}
MAIN_MEALS = ("breakfast", "lunch", "dinner")
MIN_MEAL_KCAL = 200  # món quá nhẹ (rau, trái cây) không tính là một bữa
PER_MEAL = 2


def energy_shares(d: Dish) -> tuple[int, int]:
    """% năng lượng đến từ đạm và từ chất béo (4 kcal/g đạm, 9 kcal/g béo)."""
    if not d.kcal:
        return 0, 0
    return round(d.protein_g * 4 / d.kcal * 100), round(d.fat_g * 9 / d.kcal * 100)


def dish_score(d: Dish, goal: str) -> float:
    p, f = energy_shares(d)
    if goal == "gain_muscle":
        return d.protein_g + 0.02 * min(d.kcal, 800) - (20 if d.kcal < 350 else 0) - 0.3 * max(f - 35, 0)
    return p - 0.5 * f - 0.05 * max(d.kcal - 550, 0)


def exercise_score(e: Exercise, goal: str) -> float:
    many = 0.4 * len(e.primary_muscles)
    if goal == "lose_fat":
        return (2 if e.category == "cardio" else 0) + many
    return (2 if e.category == "strength" else 0) + many + (0.5 if e.equipment.value != "bodyweight" else 0)


def rank_dishes(dishes: list[Dish], goal: str, meal_types: set[str]) -> list[Dish]:
    """Không nêu bữa: lấy PER_MEAL món tốt nhất cho mỗi bữa chính (đa dạng hơn một danh sách chung)."""
    pool = [d for d in dishes if d.kcal >= MIN_MEAL_KCAL or "snack" in meal_types]
    pool.sort(key=lambda d: -dish_score(d, goal))
    if meal_types:
        return [d for d in pool if {m.value for m in d.meal_types} & meal_types][:6]
    out: list[Dish] = []
    for meal in MAIN_MEALS:
        for d in [x for x in pool if meal in {m.value for m in x.meal_types} and x not in out][:PER_MEAL]:
            out.append(d)
    return out


def goal_hits(retriever, catalog, goal: str, kind: str | None, allowed: set[str], meal_types: set[str]) -> list[Hit]:
    docs = {d.id: d for d in retriever.docs}
    hits: list[Hit] = []
    if kind in (None, "dish"):
        dishes = rank_dishes([d for d in catalog.all_dishes() if d.id in allowed], goal, meal_types)
        hits += [Hit(d.id, "dish", d.name, docs[d.id].text, round(1 - i * 0.05, 2), 0.0, None)
                 for i, d in enumerate(dishes) if d.id in docs]
    if kind in (None, "exercise"):
        exs = sorted((e for e in catalog.all_exercises() if e.id in allowed), key=lambda e: -exercise_score(e, goal))
        hits += [Hit(e.id, "exercise", e.name_vi, docs[e.id].text, round(0.9 - i * 0.05, 2), 0.0, None)
                 for i, e in enumerate(exs[: 4 if kind == "exercise" else 2]) if e.id in docs]
    return hits


def goal_facts(hits: list[Hit], catalog, goal: str) -> list[str]:
    lines = [f"Hệ thống đã xếp hạng theo tiêu chí {GOAL_VI[goal]}: {CRITERIA[goal]}. "
             f"Thứ tự TÀI LIỆU là thứ tự xếp hạng (tốt nhất trước), đã chia theo bữa."]
    for h in hits:
        d = catalog.dish(h.id) if h.kind == "dish" else None
        if d is not None:
            p, f = energy_shares(d)
            meals = ", ".join(MEAL_VI[m.value] for m in d.meal_types)
            lines.append(f"[{d.id}] {d.name} ({meals}): {p}% năng lượng từ đạm, {f}% từ chất béo")
    return lines
