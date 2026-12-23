"""Hồ sơ bắt buộc qua form (không LLM) và lộ trình do code tính."""
from __future__ import annotations

from dataclasses import replace
from datetime import date

from fastapi.testclient import TestClient

from app.config import settings
from app.core.nutrition import NutritionCalculator
from app.core.roadmap import build_roadmap
from app.core.safety import SafetyGuard
from app.llm.cached import CachedLLMClient
from app.llm.mock import MockLLM
from app.models.schemas import RiskFlags
from app.pipeline.profile import ProfileForm, ProfilePipeline
from tests.conftest import ScriptedLLM, make_services, profile


def _rm(**kw):
    p = profile(**kw)
    t = SafetyGuard.clamp(NutritionCalculator.compute_target(p), p)
    return build_roadmap(p, t, today=date(2026, 1, 1))


def test_roadmap_lose_fat_suggested_target():
    r = _rm(age=30, sex="male", weight_kg=85, height_cm=172, goal="lose_fat", sessions_per_week=4)
    assert r.bmi_category == "Béo phì" and not r.target_from_user
    assert r.healthy_weight_min_kg < r.target_weight_kg < 85
    assert -0.85 <= r.rate_kg_per_week < 0  # ≤ 1 % cân nặng/tuần
    assert r.checkpoints[0].weight_kg == 85 and r.checkpoints[-1].week == r.weeks
    assert r.checkpoints[-1].weight_kg == r.target_weight_kg
    assert len(r.phases) == 3 and r.phases[-1].week_to == r.weeks
    assert r.target_date > "2026-01-01"


def test_roadmap_user_target_and_wrong_direction():
    p = profile(age=25, sex="female", weight_kg=60, height_cm=160, goal="lose_fat")
    t = SafetyGuard.clamp(NutritionCalculator.compute_target(p), p)
    p.risk_flags = RiskFlags(target_weight_kg=55)
    assert build_roadmap(p, t).target_weight_kg == 55
    p.risk_flags = RiskFlags(target_weight_kg=65)  # muốn giảm mỡ nhưng mục tiêu cao hơn hiện tại
    r = build_roadmap(p, t)
    assert not r.target_from_user and r.target_weight_kg < 60 and any("không khớp" in n for n in r.notes)


def test_roadmap_gain_and_maintain():
    g = _rm(age=22, sex="male", weight_kg=60, height_cm=175, goal="gain_muscle")
    assert g.target_weight_kg > 60 and 0 < g.rate_kg_per_week <= 0.25
    m = _rm(age=40, sex="female", weight_kg=55, height_cm=158, goal="maintain")
    assert m.rate_kg_per_week == 0 and m.weeks == 12 and m.target_weight_kg == 55


def test_form_profile_no_llm(session, catalog):
    llm = ScriptedLLM({})
    form = ProfileForm(age=28, sex="female", weight_kg=62, height_cm=158, goal="lose_fat", target_weight_kg=56,
                       sessions_per_week=3, equipment=["dumbbell"], allergens=["seafood"])
    r = ProfilePipeline(make_services(catalog, llm)).create_from_form(session, form)
    assert r.profile.status.value == "ok" and r.target is not None
    assert r.profile.equipment[0] == "bodyweight" and r.profile.risk_flags.target_weight_kg == 56
    assert llm.calls == []


def test_form_profile_refused_by_guard(session, catalog):
    pipe = ProfilePipeline(make_services(catalog))
    r = pipe.create_from_form(session, ProfileForm(age=30, sex="female", weight_kg=60, height_cm=160, goal="maintain",
                                                   pregnant_or_breastfeeding=True))
    assert r.refusal and r.refusal.code == "pregnant"
    r2 = pipe.create_from_form(session, ProfileForm(age=30, sex="male", weight_kg=70, height_cm=170,
                                                    goal="lose_fat", health_conditions=["tiểu đường"]))
    assert r2.refusal and r2.refusal.code == "medical"


def test_form_api_returns_roadmap(tmp_path):
    from app.main import create_app

    cfg = replace(settings, database_url=f"sqlite:///{(tmp_path / 'f.db').as_posix()}", rag_embedder="hash",
                  rag_store="memory")
    app = create_app(cfg, llm=CachedLLMClient(MockLLM(), None, use_cache=False))
    with TestClient(app) as c:
        body = {"age": 22, "sex": "male", "weight_kg": 70, "height_cm": 172, "goal": "lose_fat"}
        r = c.post("/api/profiles/form", json=body).json()
        assert r["status"] == "ok" and r["roadmap"]["weeks"] >= 4
        again = c.get(f"/api/profiles/{r['profile_id']}").json()
        assert again["roadmap"]["target_weight_kg"] == r["roadmap"]["target_weight_kg"]
        assert c.post("/api/profiles/form", json={**body, "age": 5}).status_code == 422


def test_lose_fat_near_underweight_has_no_upward_target():
    from app.core.nutrition import NutritionCalculator
    from app.core.roadmap import build_roadmap
    from app.models.schemas import UserProfile

    for w in (47.6, 48.0, 48.5):  # BMI 18,6–18,9 với chiều cao 160 cm
        p = UserProfile(age=22, sex="female", weight_kg=w, height_cm=160, goal="lose_fat", status="ok")
        r = build_roadmap(p, NutritionCalculator.compute_target(p))
        assert r.target_weight_kg <= w and all(c.weight_kg <= w for c in r.checkpoints)
        if r.target_weight_kg == w:
            assert r.rate_kg_per_week == 0 and any("sát ngưỡng thiếu cân" in n for n in r.notes)
    p = UserProfile(age=22, sex="female", weight_kg=55, height_cm=160, goal="lose_fat", status="ok")
    r = build_roadmap(p, NutritionCalculator.compute_target(p))
    assert r.target_weight_kg < 55 and r.rate_kg_per_week < 0  # BMI bình thường vẫn có lộ trình giảm nhẹ
