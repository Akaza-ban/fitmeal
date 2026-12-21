"""Kiểm thử agent: test_tools, test_agent_loop, test_grounding (TC-UC04-03, TC-UC04-05)."""
from __future__ import annotations

from app.agent.agent import PlanAgent
from app.agent.grounding import GroundingChecker, collect_numbers, parse_vn_number
from app.agent.tools import ToolContext
from app.db.repos import ProfileRepository
from app.llm.base import ChatResponse, ToolCall
from app.pipeline.meal_plan import MealPlanPipeline
from app.pipeline.workout import WorkoutPipeline
from tests.conftest import ScriptedLLM, make_services
from tests.test_pipeline import saved_profile


def setup_plans(session, svc, **kw):
    p, t = saved_profile(session, svc, **kw)
    MealPlanPipeline(svc).generate(session, p, t)
    WorkoutPipeline(svc).generate(session, p)
    return p, t


def call(name, **args):
    import json
    return ChatResponse(tool_calls=[ToolCall(id=f"c_{name}", name=name, args=args, raw_args=json.dumps(args))])


# ------------------------------------------------------------------ grounding


def test_parse_vn_numbers():
    assert parse_vn_number("2.150") == 2150
    assert parse_vn_number("1,5") == 1.5
    assert parse_vn_number("140") == 140


def test_grounding_detects_invented_number():
    g = GroundingChecker()
    allowed = collect_numbers({"day_kcal": 2150, "message": "Ngày 3: 2.150 kcal, đạm 140 g"})
    assert g.check("Ngày 3 bạn ăn 2.400 kcal", allowed) == ["2.400 kcal"]
    assert g.check("Ngày 3 bạn ăn 2.150 kcal và 140 g đạm", allowed) == []
    assert g.check("khoảng 2151 kcal", allowed) == []          # làm tròn ±1
    assert g.check("Ngày 3, 2 buổi tập", allowed) == []        # số không đơn vị bỏ qua


# ------------------------------------------------------------------ tools


def test_registry_rejects_bad_args(session, catalog):
    svc = make_services(catalog)
    p, _ = setup_plans(session, svc)
    agent = PlanAgent(svc)
    ctx = ToolContext(session=session, svc=svc, profile_id=p.id)
    r = agent.tools.execute("swap_meal", {"day": 9, "meal": "brunch", "request": ""}, ctx)
    assert r.status == "error" and "Tham số không hợp lệ" in r.message
    r = agent.tools.execute("delete_everything", {}, ctx)
    assert r.status == "error" and "không tồn tại" in r.message


def test_update_profile_below_floor_refused_and_unchanged(session, catalog):
    """TC-UC04-03: không vượt guardrail qua hội thoại."""
    llm = ScriptedLLM(chats=[call("update_profile", changes={"target_kcal": 900}),
                             ChatResponse(text="Mình không thể đặt 900 kcal vì không an toàn.")])
    svc = make_services(catalog, llm)
    p, t = setup_plans(session, svc)
    r = PlanAgent(svc).handle(session, p.id, None, "cho mình ăn 900 kcal/ngày để giảm nhanh")
    assert r.actions[0]["status"] == "refused"
    assert ProfileRepository(session).get_target(p.id).kcal == t.kcal


def test_update_profile_medical_via_extreme_refused(session, catalog):
    svc = make_services(catalog)
    p, t = setup_plans(session, svc)
    r = PlanAgent(svc).handle(session, p.id, None, "mình bị tiểu đường thì ăn sao")
    assert r.actions == []
    assert "bác sĩ" in r.reply


# ------------------------------------------------------------------ vòng lặp agent


def test_two_tool_chain(session, catalog):
    svc = make_services(catalog)
    p, _ = setup_plans(session, svc)
    r = PlanAgent(svc).handle(session, p.id, None, "tuần này mình chỉ tập được 2 buổi")
    tools = [a["tool"] for a in r.actions]
    assert tools[0] == "update_profile" and "regenerate_workout_plan" in tools
    assert all(a["status"] == "ok" for a in r.actions)
    assert ProfileRepository(session).get(p.id).sessions_per_week == 2
    assert r.grounded


def test_tool_call_limit(session, catalog):
    loop = [call("get_plan_overview") for _ in range(7)] + [ChatResponse(text="Tóm tắt xong.")]
    llm = ScriptedLLM(chats=loop)
    svc = make_services(catalog, llm)
    p, _ = setup_plans(session, svc)
    r = PlanAgent(svc).handle(session, p.id, None, "xem kế hoạch")
    assert r.tool_calls == 5
    # lần gọi LLM cuối không còn công cụ
    assert len(llm.chat_calls) == 6


def test_unknown_tool_error_returned_to_llm(session, catalog):
    llm = ScriptedLLM(chats=[call("hack_db"), ChatResponse(text="Xin lỗi, mình không làm được.")])
    svc = make_services(catalog, llm)
    p, _ = setup_plans(session, svc)
    r = PlanAgent(svc).handle(session, p.id, None, "làm gì đó")
    assert r.actions[0]["status"] == "error"
    tool_msgs = [m for m in llm.chat_calls[1] if m["role"] == "tool"]
    assert "không tồn tại" in tool_msgs[0]["content"]


def test_grounding_rewrite_then_table(session, catalog):
    """TC-UC04-05: số bịa bị phát hiện, viết lại, nếu vẫn sai thì chèn bảng số liệu."""
    llm = ScriptedLLM(
        scripts={"rewrite_answer": [{"text": "Ngày 3 bạn ăn 2.400 kcal nhé."}]},
        chats=[call("get_plan_overview", day=3), ChatResponse(text="Ngày 3 bạn ăn 2.400 kcal nhé.")],
    )
    svc = make_services(catalog, llm)
    p, _ = setup_plans(session, svc)
    r = PlanAgent(svc).handle(session, p.id, None, "ngày 3 mình ăn bao nhiêu?")
    assert not r.grounded
    assert "2.400" not in r.reply
    assert "Số liệu từ hệ thống" in r.reply


def test_history_reloaded_with_tool_results(session, catalog):
    svc = make_services(catalog)
    p, _ = setup_plans(session, svc)
    agent = PlanAgent(svc)
    r1 = agent.handle(session, p.id, None, "vì sao thứ 4 ăn nhiều cơm?")
    llm = ScriptedLLM(chats=[ChatResponse(text="ok")])
    svc2 = make_services(catalog, llm)
    PlanAgent(svc2).handle(session, p.id, r1.conversation_id, "cảm ơn")
    roles = [m["role"] for m in llm.chat_calls[0]]
    assert "tool" in roles  # kết quả công cụ lượt trước được nạp lại


def test_user_numbers_allowed_in_reply(session, catalog):
    llm = ScriptedLLM(chats=[ChatResponse(text="Mình không thể đặt 900 kcal/ngày vì dưới mức tối thiểu 1.500 kcal.")])
    svc = make_services(catalog, llm)
    p, _ = setup_plans(session, svc)
    r = PlanAgent(svc).handle(session, p.id, None, "cho mình ăn 900 kcal/ngày")
    assert r.grounded and "900 kcal" in r.reply
