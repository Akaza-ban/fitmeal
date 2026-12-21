"""Luồng nạp dữ liệu (offline) của RAG.

    python -m app.rag.ingest                  # kiểm tra dữ liệu, nhúng và ghi vào kho vector (backend/.rag_index)
    python -m app.rag.ingest --force          # nạp lại dù dữ liệu không đổi
    python -m app.rag.ingest --convert-exercises <free-exercise-db/dist/exercises.json> --out data/exercises_new.json
                                              # chuyển dữ liệu free-exercise-db sang định dạng của hệ thống

Các bước: đọc JSON → kiểm tra schema (Pydantic) → kiểm tra số liệu dinh dưỡng → tạo tài liệu (+ tên gọi khác)
→ nhúng vector → ghi Chroma kèm dấu vân tay (đổi dữ liệu / mô hình thì tự nạp lại khi khởi động).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from app.config import settings
from app.db.catalog import CatalogStore

EQUIP_MAP = {"body only": "bodyweight", "dumbbell": "dumbbell", "barbell": "barbell", "machine": "machine",
             "cable": "cable", "bands": "band", "kettlebells": "kettlebell"}
LEVEL_MAP = {"beginner": "beginner", "intermediate": "intermediate", "expert": "advanced"}
IMG_BASE = "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/exercises/"


def check_nutrition(catalog: CatalogStore) -> list[str]:
    """kcal khai báo phải gần 4·đạm + 4·tinh bột + 9·béo (lệch > 20% thì cảnh báo)."""
    warns = []
    for d in catalog.all_dishes():
        est = 4 * d.protein_g + 4 * d.carb_g + 9 * d.fat_g
        if d.kcal > 0 and abs(est - d.kcal) / d.kcal > 0.2:
            warns.append(f"{d.id}: kcal={d.kcal:g} nhưng 4P+4C+9F={est:.0f}")
    return warns


def convert_free_exercise_db(src: Path) -> list[dict]:
    out = []
    for e in json.loads(src.read_text(encoding="utf-8")):
        eq = EQUIP_MAP.get((e.get("equipment") or "").lower())
        level = LEVEL_MAP.get(e.get("level", ""))
        if not eq or not level or e.get("category") not in ("strength", "cardio", "plyometrics", "stretching"):
            continue
        ex_id = re.sub(r"[^A-Za-z0-9_\-]", "_", e["id"])
        out.append({
            "id": ex_id, "name_en": e["name"], "name_vi": e["name"],  # chưa dịch: cần bổ sung tên tiếng Việt
            "primary_muscles": e.get("primaryMuscles", []), "equipment": eq, "level": level,
            "category": "cardio" if e["category"] == "cardio" else "strength",
            "instructions_vi": e.get("instructions", [])[:4],
            "image_url": IMG_BASE + e["images"][0] if e.get("images") else None,
        })
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Nạp dữ liệu món ăn / bài tập vào kho vector RAG")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--convert-exercises", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)

    if a.convert_exercises:
        rows = convert_free_exercise_db(a.convert_exercises)
        out = a.out or settings.data_dir / "exercises_imported.json"
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Đã chuyển {len(rows)} bài tập → {out}")
        return 0

    from app.rag.factory import build_retriever

    catalog = CatalogStore.from_json(settings.data_dir)  # Pydantic kiểm tra schema, sai sẽ báo lỗi ở đây
    print(f"Dữ liệu: {len(catalog.dishes)} món, {len(catalog.exercises)} bài tập")
    for w in check_nutrition(catalog):
        print("  [cảnh báo]", w)
    r = build_retriever(catalog, settings)
    rebuilt = r.ensure_index(force=a.force)
    print(f"Kho vector: {r.store.name}, mô hình nhúng {r.embedder.name}, {r.store.count()} tài liệu"
          f"{' (vừa nạp lại)' if rebuilt else ''}; dấu vân tay {r.fingerprint}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
