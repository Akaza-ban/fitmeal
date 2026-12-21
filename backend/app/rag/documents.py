"""Biến món ăn và bài tập thành tài liệu (document) để nhúng vector và tìm từ khóa.

Mỗi món / bài là MỘT tài liệu (không cắt nhỏ hơn): đủ ngắn để nhúng, và mã (id) của tài liệu
chính là mã trong CSDL nên số liệu luôn đọc lại được từ SQLite.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from app.core.text import fmt_num
from app.db.catalog import CatalogStore
from app.models.schemas import Dish, Exercise

MEAL_VI = {"breakfast": "bữa sáng", "lunch": "bữa trưa", "dinner": "bữa tối", "snack": "bữa phụ"}
TAG_VI = {"pork": "thịt lợn", "beef": "thịt bò", "chicken": "thịt gà", "duck": "thịt vịt", "organ": "nội tạng",
          "vegetarian": "món chay", "fried": "đồ chiên", "low_fat": "ít béo", "spicy": "cay", "noodle": "món sợi",
          "rice": "cơm", "soup": "món nước"}
ALLERGEN_VI = {"seafood": "hải sản", "shellfish": "giáp xác, nhuyễn thể", "fish": "cá", "peanut": "lạc",
               "tree_nut": "hạt cây", "egg": "trứng", "milk": "sữa", "soy": "đậu nành", "gluten": "gluten"}
EQUIP_VI = {"bodyweight": "tay không, tập tại nhà", "dumbbell": "tạ đơn", "barbell": "tạ đòn", "machine": "máy tập",
            "cable": "cáp", "band": "dây kháng lực", "kettlebell": "tạ ấm"}
LEVEL_VI = {"beginner": "người mới", "intermediate": "trung bình", "advanced": "nâng cao"}
MUSCLE_VI = {"abdominals": "cơ bụng", "biceps": "tay trước", "calves": "bắp chân", "chest": "ngực", "glutes": "mông",
             "hamstrings": "đùi sau", "lats": "xô (lưng rộng)", "lower back": "lưng dưới", "middle back": "lưng giữa",
             "quadriceps": "đùi trước", "shoulders": "vai", "triceps": "tay sau"}
CATEGORY_VI = {"strength": "sức mạnh", "cardio": "tim mạch"}


# Tên gọi khác thường gặp (làm giàu tài liệu khi nạp): người dùng hay gọi khác với tên trong dữ liệu
ALIASES = [("chống đẩy", "hít đất"), ("gập bụng", "tập bụng"), ("plank", "tấm ván"), ("squat", "ngồi xổm"),
           ("deadlift", "kéo tạ"), ("leo núi", "mountain climber"), ("cầu mông", "nâng hông"),
           ("cơm tấm", "cơm sườn"), ("bánh mì", "banh mi"), ("phở", "pho")]


def aliases_for(name: str) -> list[str]:
    low = name.lower()
    return [b for a, b in ALIASES if a in low and b not in low]


@dataclass
class RagDoc:
    id: str
    kind: str  # dish | exercise
    title: str
    text: str
    meta: dict = field(default_factory=dict)


def _protein_label(d: Dish) -> str:
    share = d.protein_g * 4 / d.kcal if d.kcal else 0
    return "nhiều đạm" if share >= 0.25 else ("ít đạm" if share < 0.12 else "đạm vừa")


def dish_doc(d: Dish) -> RagDoc:
    meals = ", ".join(MEAL_VI[m.value] for m in d.meal_types)
    tags = ", ".join(TAG_VI.get(t.value, t.value) for t in d.tags)
    allergens = ", ".join(ALLERGEN_VI.get(a.value, a.value) for a in d.allergens) or "không"
    text = (
        f"{d.name}. Món ăn Việt, dùng cho {meals}. {('Đặc điểm: ' + tags + '. ') if tags else ''}"
        f"Một phần {d.serving_g} g: {fmt_num(d.kcal)} kcal, đạm {fmt_num(d.protein_g)} g, "
        f"tinh bột {fmt_num(d.carb_g)} g, chất béo {fmt_num(d.fat_g)} g ({_protein_label(d)}). "
        f"Chất gây dị ứng: {allergens}. Giá khoảng {fmt_num(d.price_vnd)} đồng."
    )
    meta = {"kind": "dish", "name": d.name, "meal_types": ",".join(m.value for m in d.meal_types)}
    return RagDoc(id=d.id, kind="dish", title=d.name, text=text, meta=meta)


def exercise_doc(e: Exercise) -> RagDoc:
    muscles = ", ".join(MUSCLE_VI.get(m, m) for m in e.primary_muscles)
    steps = " ".join(e.instructions_vi[:4])
    alias = aliases_for(f"{e.name_vi} {e.name_en}")
    text = (
        f"{e.name_vi} ({e.name_en}{', còn gọi: ' + ', '.join(alias) if alias else ''}). Bài tập {CATEGORY_VI.get(e.category, e.category)}, nhóm cơ chính: {muscles}. "
        f"Dụng cụ: {EQUIP_VI.get(e.equipment.value, e.equipment.value)}. Trình độ: {LEVEL_VI[e.level.value]}. "
        f"Cách tập: {steps}"
    ).strip()
    meta = {"kind": "exercise", "name": e.name_vi, "equipment": e.equipment.value, "level": e.level.value}
    return RagDoc(id=e.id, kind="exercise", title=e.name_vi, text=text, meta=meta)


def build_documents(catalog: CatalogStore) -> list[RagDoc]:
    return [dish_doc(d) for d in catalog.all_dishes()] + [exercise_doc(e) for e in catalog.all_exercises()]


def fingerprint(docs: list[RagDoc], embedder_name: str) -> str:
    """Dấu vân tay của kho: đổi dữ liệu hoặc mô hình nhúng thì phải nạp lại."""
    h = hashlib.sha256(embedder_name.encode())
    for d in sorted(docs, key=lambda x: x.id):
        h.update(json.dumps([d.id, d.text], ensure_ascii=False).encode())
    return h.hexdigest()[:16]
