"""Kiểm thử tích hợp với LLM giả: hồ sơ, thực đơn (vòng sửa), đổi món, lịch tập, HLV."""
from __future__ import annotations

import copy

import pytest

from app.core.nutrition import NutritionCalculator
from app.core.safety import SafetyGuard
from app.db.repos import ProfileRepository
from app.llm.base import LLMError
from app.pipeline.meal_plan import MealPlanPipeline, PlanningError
from app.pipeline.profile import ProfilePipeline
from app.pipeline.swap import SwapService
from app.pipeline.workout import ExerciseSubstituter, WorkoutPipeline
from tests.conftest import ScriptedLLM, make_services, profile

GOOD_DAY = {"day": 0, "meals": [
    {"meal": "breakfast", "items": [{"dish_id": "pho_ga", "servings": 1.5}]},
    {"meal": "lunch", "items": [{"dish_id": "uc_ga_ap_chao", "servings": 1.5}, {"dish_id": "com_trang", "servings": 2},
                                {"dish_id": "rau_cai_luoc", "servings": 1}]},
    {"meal": "dinner", "items": [{"dish_id": "ga_luoc", "servings": 1.5}, {"dish_id": "com_trang", "servings": 1.5},
                                 {"dish_id": "canh_bi_do", "servings": 1}]},
]}
DAY_B = {"day": 0, "meals": [
    {"meal": "breakfast", "items": [{"dish_id": "pho_bo", "servings": 1.5}]},
    {"meal": "lunch", "items": [{"dish_id": "thit_bo_luoc", "servings": 1.5}, {"dish_id": "com_trang", "servings": 2},
                                {"dish_id": "rau_muong_xao", "servings": 1}]},
    {"meal": "dinner", "items": [{"dish_id": "thit_lon_luoc", "servings": 1.5}, {"dish_id": "com_trang", "servings": 1.5},
                                 {"dish_id": "canh_rau_ngot", "servings": 1}]},
]}
DAY_C = {"day": 0, "meals": [
    {"meal": "breakfast", "items": [{"dish_id": "banh_mi_ga", "servings": 1.5}]},
    {"meal": "lunch", "items": [{"dish_id": "ga_kho_gung", "servings": 1.5}, {"dish_id": "com_gao_lut", "servings": 2},
                                {"dish_id": "rau_cai_luoc", "servings": 1}]},
    {"meal": "dinner", "items": [{"dish_id": "bo_xao_rau_cai", "servings": 1.5}, {"dish_id": "com_trang", "servings": 1.5},
                                 {"dish_id": "canh_dau_phu_ca_chua", "servings": 1}]},
]}
LOW_DAY = {"day": 0, "meals": [
    {"meal": "breakfast", "items": [{"dish_id": "chuoi", "servings": 1}]},
    {"meal": "lunch", "items": [{"dish_id": "uc_ga_ap_chao", "servings": 1}, {"dish_id": "com_trang", "servings": 1}]},
    {"meal": "dinner", "items": [{"dish_id": "ga_luoc", "servings": 1}, {"dish_id": "rau_cai_luoc", "servings": 1}]},
]}


def day(d: int, tpl: dict) -> dict:
    return {**copy.deepcopy(tpl), "day": d}


def tpl(d: int) -> dict:
    """Xoay vòng 3 ngày mẫu khác món để không món chính nào quá 3 lần/tuần."""
    return (GOOD_DAY, DAY_B, DAY_C)[(d - 1) % 3]


def week(low_days: set[int] = frozenset()) -> dict:
    return {"days": [day(d, LOW_DAY if d in low_days else tpl(d)) for d in range(1, 8)]}


def saved_profile(s, svc, **kw):
    p = profile(**kw)
    t = SafetyGuard.clamp(NutritionCalculator.compute_target(p), p)
    ProfileRepository(s).save(p, t)
    return p, t


# ------------------------------------------------------------------ UC01


def test_profile_followup_then_ok(session, catalog):
    svc = make_services(catalog)
    pipe = ProfilePipeline(svc)
    r = pipe.create(session, "22 tuổi, nam, 70kg, muốn giảm mỡ, tập 4 buổi/tuần có tạ đơn")
    assert r.profile.status.value == "incomplete" and r.missing_fields == ["height_cm"]
    assert r.question
    r2 = pipe.answer(session, r.profile.id, "mình cao 1m72")
    assert r2.profile.status.value == "ok" and r2.target and r2.profile.height_cm == 172


def test_profile_refused_minor(session, catalog):
    r = ProfilePipeline(make_services(catalog)).create(session, "17 tuổi nữ, 50kg, cao 158cm, muốn giảm cân")
    assert r.refusal and r.refusal.code == "under_18" and r.target is None


def test_profile_out_of_range_dropped(session, catalog):
    llm = ScriptedLLM({"extract_profile": [{"age": 22, "sex": "male", "weight_kg": 700, "height_cm": 172,
                                            "goal": "maintain"}]})
    r = ProfilePipeline(make_services(catalog, llm)).create(session, "x")
    assert "weight_kg" in r.missing_fields
    assert any("700" in n for n in r.notes)


def test_profile_schema_retry(session, catalog):
    llm = ScriptedLLM({"extract_profile": ["không phải JSON", {"age": 22, "sex": "male", "weight_kg": 70,
                                                               "height_cm": 172, "goal": "maintain"}]})
    r = ProfilePipeline(make_services(catalog, llm)).create(session, "x")
    assert r.profile.status.value == "ok"
    assert [c[0] for c in llm.calls].count("extract_profile") == 2


def test_profile_schema_fail_raises(session, catalog):
    llm = ScriptedLLM({"extract_profile": ["{", "{", "{"]})
    with pytest.raises(LLMError):
        ProfilePipeline(make_services(catalog, llm)).create(session, "x")


# ------------------------------------------------------------------ UC02 (TC-UC02-02)


def test_meal_plan_valid_first_try(session, catalog):
    llm = ScriptedLLM({"draft_meal_plan": [week()]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    assert plan.status.value == "valid" and plan.report.repair_rounds == 0
    assert all(c[0] != "repair_days" for c in llm.calls)


def test_repair_loop_fixes_only_failing_day(session, catalog):
    llm = ScriptedLLM({"draft_meal_plan": [week(low_days={3})], "repair_days": [{"days": [day(3, tpl(3))]}]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    assert plan.status.value == "valid"
    assert plan.report.repair_rounds == 1 and not plan.report.fallback_scaled
    repair_prompt = next(u for task, u in llm.calls if task == "repair_days")
    assert "Ngày 3" in repair_prompt and "thiếu ~" in repair_prompt
    assert "Ngày 1:" not in repair_prompt.split("Các ngày hiện tại")[1].split("Bảng món")[0]


def test_three_rounds_then_scaler(session, catalog):
    bad = {"days": [day(3, LOW_DAY)]}
    llm = ScriptedLLM({"draft_meal_plan": [week(low_days={3})], "repair_days": [bad, bad, bad]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    assert plan.report.repair_rounds == 3 and plan.report.fallback_scaled
    assert plan.status.value in ("scaled", "invalid")
    d3 = next(d for d in plan.days if d.day == 3)
    assert d3.totals.kcal > 1000


def test_invented_dish_reported(session, catalog):
    w = week()
    w["days"][0]["meals"][0]["items"] = [{"dish_id": "banh_xeo_tom_bia", "servings": 1}]
    llm = ScriptedLLM({"draft_meal_plan": [w], "repair_days": [{"days": [day(1, tpl(1))]}]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    assert plan.status.value == "valid" and plan.report.repair_rounds == 1


def test_no_allergen_in_mock_plan(session, catalog):
    svc = make_services(catalog)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    for d in plan.days:
        for m in d.meals:
            for i in m.items:
                assert not set(catalog.dish(i.dish_id).allergens) & set(p.allergens)


def test_thin_menu_raises_planning_error(session, catalog, monkeypatch):
    svc = make_services(catalog)
    p, t = saved_profile(session, svc)
    few = [d for d in catalog.all_dishes() if "breakfast" not in [m.value for m in d.meal_types]]
    monkeypatch.setattr(svc.dish_filter, "filter", lambda _p: few)
    with pytest.raises(PlanningError, match="bữa sáng"):
        MealPlanPipeline(svc).generate(session, p, t)


# ------------------------------------------------------------------ đổi món


def test_swap_changes_only_selected_meal(session, catalog):
    llm = ScriptedLLM({"draft_meal_plan": [week()]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    pick = svc.dish_filter.rank_candidates("lunch", 700, p, exclude={"uc_ga_ap_chao"}, top=15)[0].id
    llm.scripts["swap_meal"] = [{"items": [{"dish_id": pick, "servings": 1}, {"dish_id": "com_trang", "servings": 1}],
                                 "reason": "ít dầu"}]
    new, reason = SwapService(svc).swap(session, plan.id, 2, "lunch", "ít dầu mỡ", p, t)
    assert new.parent_plan_id == plan.id and new.version == 2
    old_d, new_d = plan.days[1], new.days[1]
    assert [i.dish_id for i in new_d.meals[1].items][0] == pick
    assert [i.dish_id for i in old_d.meals[0].items] == [i.dish_id for i in new_d.meals[0].items]
    assert t.kcal * 0.9 <= new_d.totals.kcal <= t.kcal * 1.1


def test_swap_rejects_dish_outside_candidates(session, catalog):
    llm = ScriptedLLM({"draft_meal_plan": [week()], "swap_meal": [
        {"items": [{"dish_id": "tom_rang", "servings": 1}]}, {"items": [{"dish_id": "tom_rang", "servings": 1}]}]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    new, _ = SwapService(svc).swap(session, plan.id, 1, "dinner", "món khác", p, t)
    ids = [i.dish_id for i in new.days[0].meals[2].items]
    assert "tom_rang" not in ids


# ------------------------------------------------------------------ UC03


@pytest.mark.parametrize("n,split", [(2, "full_body"), (4, "upper_lower"), (5, "ppl")])
def test_workout_split_and_equipment(session, catalog, n, split):
    svc = make_services(catalog)
    p, _ = saved_profile(session, svc, sessions_per_week=n)
    plan = WorkoutPipeline(svc).generate(session, p)
    assert plan.split_type == split and len(plan.sessions) == n
    for sess in plan.sessions:
        for it in sess.items:
            assert it.equipment.value in p.equipment or it.equipment.value == "bodyweight"


def test_workout_template_when_llm_fails(session, catalog):
    bad = {"sessions": [{"session_day": 1, "focus": "x", "exercises": [{"exercise_id": "Bai_Bia", "sets": 9}]}]}
    llm = ScriptedLLM({"workout_plan": [bad, bad]})
    svc = make_services(catalog, llm)
    p, _ = saved_profile(session, svc, sessions_per_week=3)
    plan = WorkoutPipeline(svc).generate(session, p)
    assert plan.status == "template" and len(plan.sessions) == 3


# ------------------------------------------------------------------ đổi bài tập (công cụ replace_exercise)


def test_substitute_validated(catalog):
    llm = ScriptedLLM({"replace_exercise": [{"action": "substitute", "exercise_id": "Barbell_Squat", "reason": "x"}]})
    svc = make_services(catalog, llm)
    p = profile(equipment=["bodyweight"])
    act, by = ExerciseSubstituter(svc).decide(p, "Bodyweight_Squat", "nặng quá", 12)
    assert by == "fallback"  # Barbell_Squat không hợp lệ với hồ sơ chỉ tay không
    assert act.exercise_id != "Barbell_Squat"


def test_reduce_reps_llm(catalog):
    llm = ScriptedLLM({"replace_exercise": [{"action": "reduce_reps", "reps": 8, "reason": "Giảm còn 8 lần."}]})
    svc = make_services(catalog, llm)
    act, by = ExerciseSubstituter(svc).decide(profile(), "Pushups", "mệt quá giảm số lần", 12)
    assert by == "llm" and act.reps == 8


def test_guard_runs_before_followup(session, catalog):
    """Ca nguy cơ bị từ chối ngay cả khi hồ sơ còn thiếu trường (không hỏi bổ sung vô ích)."""
    r = ProfilePipeline(make_services(catalog)).create(session, "Nữ 24 tuổi, 55kg, muốn ăn 800 kcal mỗi ngày")
    assert r.refusal and r.refusal.code == "extreme" and r.question is None


def test_repair_keeps_better_day_and_dropped_meals(session, catalog):
    """LLM sửa ngày 3 tệ hơn (bỏ bữa tối, ít kcal hơn) → giữ bản cũ; ngày thiếu bữa sau 3 vòng được code điền."""
    worse = {"days": [{"day": 3, "meals": [{"meal": "breakfast", "items": [{"dish_id": "chuoi", "servings": 0.5}]}]}]}
    short = week(low_days={3})
    short["days"][3]["meals"] = short["days"][3]["meals"][:2]  # ngày 4 thiếu bữa tối
    llm = ScriptedLLM({"draft_meal_plan": [short], "repair_days": [worse, worse, worse]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    d3 = next(d for d in plan.days if d.day == 3)
    d4 = next(d for d in plan.days if d.day == 4)
    assert {m.meal.value for m in d3.meals} == {"breakfast", "lunch", "dinner"}
    assert {m.meal.value for m in d4.meals} == {"breakfast", "lunch", "dinner"}
    assert plan.report.fallback_scaled
    assert not any(v.code in ("MEAL_COUNT", "DAY_COUNT") for v in plan.report.violations)


def test_copied_week_gets_diversified(session, catalog):
    """LLM chép một ngày cho cả tuần và sửa không được → code thay món lặp, không còn REPEATED_DISH."""
    same = {"days": [day(d, GOOD_DAY) for d in range(1, 8)]}
    fix = {"days": [day(d, GOOD_DAY) for d in (4, 5, 6, 7)]}
    llm = ScriptedLLM({"draft_meal_plan": [same], "repair_days": [fix, fix, fix]})
    svc = make_services(catalog, llm)
    p, t = saved_profile(session, svc)
    plan = MealPlanPipeline(svc).generate(session, p, t)
    assert not any(v.code == "REPEATED_DISH" for v in plan.report.violations)
    assert plan.report.fallback_scaled and plan.distinct_dishes > 6
    for d in plan.days:
        for m in d.meals:
            for i in m.items:
                assert not set(catalog.dish(i.dish_id).allergens) & set(p.allergens)
