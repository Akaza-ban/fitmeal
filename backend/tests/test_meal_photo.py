"""Ảnh bữa ăn và câu trả lời cá nhân hóa: kiểm tra phần CODE (ánh xạ món, tính kcal, so ngân sách).

Phần nhận diện ảnh / viết lời khuyên do LLM thật làm, không giả lập ở đây.
"""
from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from app.config import settings
from app.core.nutrition import NutritionCalculator
from app.llm.cached import CachedLLMClient
from app.llm.mock import MockLLM
from app.models.enums import MealType
from app.pipeline.meal_photo import MealPhotoPipeline, PhotoItem, PhotoOut, guess_meal
from app.rag.qa import RagQA, clean_followups
from tests.conftest import profile


def _analyze(svc, items, meal=MealType.lunch, p=None):
    p = p if p is not None else profile()
    t = NutritionCalculator.compute_target(p)
    return MealPhotoPipeline(svc).analyze(PhotoOut(items=items, note="test"), meal, p, t), t


def test_match_exact_name_then_rag(svc):
    pipe = MealPhotoPipeline(svc)
    d, how = pipe.match("Trứng gà luộc")  # bỏ "(2 quả)" khi so tên
    assert d.id == "trung_luoc" and how == "exact"
    d, how = pipe.match("phở bò tái chín")
    assert d.id == "pho_bo" and how == "rag"


def test_code_computes_kcal_by_portion_and_budget(svc):
    a, t = _analyze(svc, [PhotoItem(name="Cơm tấm sườn nướng", portion=1.5, confidence=0.9),
                          PhotoItem(name="Cơm tấm sườn nướng", portion=0.5, confidence=0.9)])
    d = svc.catalog.dish("com_tam_suon")
    assert len(a.items) == 1 and a.items[0].portion == 2  # cùng món nhận 2 lần → cộng khẩu phần
    assert a.total["kcal"] == round(d.kcal * 2)
    assert a.budget_kcal == round(t.kcal * 0.40)  # bữa trưa = 40% mục tiêu ngày
    assert a.pct_budget == round(a.total["kcal"] / (t.kcal * 0.40) * 100)
    assert a.verdict == "high" and a.alternatives
    assert all(x["kcal"] <= t.kcal * 0.40 for x in a.alternatives)


def test_allergy_warning_and_unknown_dish(svc):
    a, _ = _analyze(svc, [PhotoItem(name="Tôm rang thịt", confidence=0.9),
                          PhotoItem(name="pizza hải sản kiểu Ý", confidence=0.2)])
    assert any("Tôm rang" in w for w in a.warnings)  # hồ sơ mẫu dị ứng hải sản
    assert "pizza hải sản kiểu Ý" in a.unmatched  # độ tin thấp → không đoán kcal
    assert a.total["kcal"] == round(svc.catalog.dish("tom_rang").kcal)


def test_not_food(svc):
    a, _ = _analyze(svc, [])
    assert a.is_food is False and a.total == {}


def test_facts_text_numbers_are_code_numbers(svc):
    a, t = _analyze(svc, [PhotoItem(name="Phở bò", confidence=0.9)], meal=MealType.breakfast)
    facts = MealPhotoPipeline.facts_text(a, profile(), t)
    assert f"{a.pct_budget}% ngân sách kcal" in facts and "[pho_bo]" in facts


def test_guess_meal_by_hour():
    assert guess_meal(7) == MealType.breakfast and guess_meal(12) == MealType.lunch
    assert guess_meal(19) == MealType.dinner and guess_meal(15) == MealType.snack


def test_personal_facts_for_rag_answer(svc):
    p = profile()
    t = NutritionCalculator.compute_target(p)
    hits = svc.retriever.search("phở bò", k=1, kind="dish")
    facts = RagQA(svc).personal_facts(hits, p, t)
    assert facts and f"{round(430 / t.kcal * 100)}% kcal mục tiêu ngày" in facts[0]
    assert RagQA(svc).personal_facts(hits, None, None) == []


def test_clean_followups():
    assert clean_followups(["  Món nào nhiều đạm? ", "món nào nhiều đạm?", "x", "a" * 120, "Bữa tối ăn gì?",
                            "Tập bụng thế nào?"]) == ["Món nào nhiều đạm?", "Bữa tối ăn gì?", "Tập bụng thế nào?"]


def test_meal_photo_api_rejects_non_image(tmp_path):
    from app.main import create_app

    cfg = replace(settings, database_url=f"sqlite:///{(tmp_path / 'p.db').as_posix()}", rag_embedder="hash",
                  rag_store="memory")
    app = create_app(cfg, llm=CachedLLMClient(MockLLM(), None, use_cache=False))
    with TestClient(app) as c:
        r = c.post("/api/meal-photo", json={"image": "data:text/html;base64," + "A" * 200})
        assert r.status_code == 422


def test_rag_match_needs_real_name_overlap(svc):
    from app.pipeline.meal_photo import close_enough

    assert not close_enough("Nước ngọt", "Canh rau ngót thịt băm")
    assert not close_enough("Rau sống", "Rau cải luộc")
    assert close_enough("phở bò tái chín", "Phở bò") and close_enough("phở", "Phở gà")
    assert MealPhotoPipeline(svc).match("Nước ngọt") == (None, "none")


def test_strip_sentences_keeps_labels_and_lines():
    from app.agent.grounding import GroundingChecker

    a = "**Trả lời:** Bò kho 28 g đạm.\n\n**Với bạn:** Mục tiêu 140 g. Tổng khoảng 36 g đạm.\n\n**Gợi ý:** Ăn rau."
    assert GroundingChecker.strip_sentences(a, ["36 g"]) == \
        "**Trả lời:** Bò kho 28 g đạm.\n\n**Với bạn:** Mục tiêu 140 g.\n\n**Gợi ý:** Ăn rau."


def test_followups_drop_questions_back_to_user():
    assert clean_followups(["Bạn có thích ăn canh không?", "Bữa tối nên ăn gì?"]) == ["Bữa tối nên ăn gì?"]
