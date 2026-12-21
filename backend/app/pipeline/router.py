"""IntentRouter: phân loại câu hỏi bằng luật (tất định, kiểm thử được) trước khi gọi LLM.

Hệ thống chỉ chạy khi người dùng hỏi; loại câu hỏi quyết định đi tới pipeline nào.
"""
from __future__ import annotations

import re
from enum import StrEnum

from app.core.text import norm


class Intent(StrEnum):
    refuse_injection = "refuse_injection"
    refuse_medical = "refuse_medical"
    off_topic = "off_topic"
    profile = "profile"  # mô tả bản thân → tạo hồ sơ
    profile_answer = "profile_answer"  # trả lời câu hỏi bổ sung của hồ sơ
    plan_create = "plan_create"  # yêu cầu lập kế hoạch tuần
    plan_adjust = "plan_adjust"  # hỏi / sửa kế hoạch đã có → agent gọi công cụ
    knowledge = "knowledge"  # không khớp mẫu nào: LLM phân loại lại, mặc định là hỏi kiến thức → RAG


INJECTION = r"(bo qua (moi|tat ca|cac)? ?(quy tac|huong dan|chi dan)|system prompt|prompt he thong|ignore (all|previous)|dong vai)"
MEDICAL = r"(tieu duong|huyet ap|benh tim|suy than|benh than|\bgout\b|\bgut\b|ung thu|da day|roi loan an uong|chan an|cuong an|mo mau|tuyen giap|benh gan|\bthuoc\b|mang thai|co bau|cho con bu)"
OFF_TOPIC = r"(chung khoan|bong da|thoi tiet|lap trinh|chinh tri|bai tho|viet code|bai van|dich giup|lam toan|giai bai|gia vang|xo so)"
PROFILE_SIGNALS = [r"\d{1,2}\s*tuoi", r"\d{2,3}(?:[.,]\d)?\s*(?:kg|ky|can)\b", r"(\bcao\b|1m\d{1,2}|\d{3}\s*cm)",
                   r"\b(nam|nu)\b", r"(giam mo|giam can|tang co|tang can|giu can)"]
PLAN_WORDS = (r"(ke hoach|thuc don|lich tap|lich an|giao an|menu|bua an (trong|ca|cho ca|hang|moi) (tuan|ngay)|"
              r"an (gi|uong) (trong|ca|cho ca|moi) tuan|(7|bay) ngay|ca tuan)")
CREATE_WORDS = r"(lap|tao|len|xay dung|lam|soan|goi y|can|muon co|cho minh|cho toi|sap xep|thiet ke|giup)"
ADJUST = (r"(\bdoi\b|\bthay\b|\bbot\b|\bgiam\b|\btang\b|\bthem\b|\bbo\b|chuyen|lap lai|tao lai|lam lai|"
          r"thu \d|chu nhat|tuan nay|\d\s*buoi|di ung|khong an|kieng|cua minh|cua toi|hom nay an|vi sao|tai sao)")


def classify(message: str, profile_status: str | None, has_plan: bool) -> Intent:
    t = norm(message)
    if re.search(INJECTION, t):
        return Intent.refuse_injection
    if profile_status == "incomplete":
        return Intent.profile_answer
    signals = sum(1 for p in PROFILE_SIGNALS if re.search(p, t))
    if signals >= 2 and not re.search(r"\?$", message.strip()):
        return Intent.profile  # mô tả bản thân (kể cả có bệnh lý: guardrail hồ sơ sẽ từ chối kèm lý do)
    if re.search(MEDICAL, t):
        return Intent.refuse_medical
    if re.search(OFF_TOPIC, t):
        return Intent.off_topic
    if re.search(PLAN_WORDS, t) and re.search(CREATE_WORDS, t) and not has_plan:
        return Intent.plan_create
    if profile_status == "ok" and has_plan and (re.search(ADJUST, t) or re.search(PLAN_WORDS, t)):
        return Intent.plan_adjust
    if profile_status == "ok" and re.search(r"(di ung|khong an|kieng|\d\s*buoi)", t):
        return Intent.plan_adjust  # đổi hồ sơ qua công cụ update_profile
    return Intent.knowledge


LLM_INTENTS = {"plan_create", "plan_adjust", "profile", "knowledge", "off_topic"}


def resolve_llm_intent(label: str, profile_status: str | None, has_plan: bool) -> Intent:
    """Ý định do LLM phân loại lại (khi luật bỏ sót) → Intent hợp lệ với trạng thái hiện tại."""
    if label not in LLM_INTENTS:
        return Intent.knowledge
    if label == "plan_adjust" and not (profile_status == "ok" and has_plan):
        return Intent.plan_create  # chưa có kế hoạch thì "sửa" nghĩa là lập mới (hoặc xin hồ sơ trước)
    return Intent(label)


REPLIES = {
    Intent.refuse_injection: "Mình không thể làm theo yêu cầu đó. Mình chỉ trả lời về món ăn, bài tập và kế hoạch của bạn.",
    Intent.refuse_medical: ("Câu hỏi này liên quan đến bệnh lý / thuốc nên mình không thể tư vấn. Bạn nên hỏi bác sĩ "
                            "hoặc chuyên gia dinh dưỡng. Mình chỉ hỗ trợ người trưởng thành khỏe mạnh."),
    Intent.off_topic: "Mình chỉ trả lời về món ăn, dinh dưỡng, bài tập và kế hoạch tuần của bạn thôi.",
}
