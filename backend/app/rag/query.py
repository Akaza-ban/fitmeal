"""Phân tích câu hỏi thành ràng buộc CỨNG (chạy bằng code, trước khi truy xuất).

Mô hình nhúng không hiểu phủ định ("không có trứng" vẫn gần "trứng ốp la"), nên các ràng buộc
dị ứng / kiêng / dụng cụ / loại bữa được tách bằng luật rồi lọc theo metadata.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.text import norm

ALLERGEN_TERMS = [
    (r"hai san", {"seafood", "shellfish", "fish"}),
    (r"\b(tom|cua|muc|oc|ngao|so)\b", {"shellfish"}),
    (r"\bca\b", {"fish"}),
    (r"\btrung\b", {"egg"}),
    (r"\bsua\b", {"milk"}),
    (r"\b(lac|dau phong)\b", {"peanut"}),
    (r"(hat dieu|oc cho|hanh nhan|hat cay)", {"tree_nut"}),
    (r"(dau nanh|dau phu|dau hu|tau hu)", {"soy"}),
    (r"(gluten|bot mi)", {"gluten"}),
]
TAG_TERMS = [
    (r"(thit bo|\bbo\b)", "beef"), (r"(thit lon|thit heo|\blon\b|\bheo\b)", "pork"), (r"(thit ga|\bga\b)", "chicken"),
    (r"(thit vit|\bvit\b)", "duck"), (r"(noi tang|\blong\b)", "organ"), (r"(chien|dau mo|ran)", "fried"),
    (r"\bcay\b", "spicy"),
]
MEAL_TERMS = [(r"(bua sang|an sang|buoi sang)", "breakfast"), (r"(bua trua|an trua|buoi trua)", "lunch"),
              (r"(bua toi|an toi|buoi toi)", "dinner"), (r"(bua phu|an vat|an xe|bua xe)", "snack")]
NEGATION = r"(?:khong|ko|k|tranh|kieng|di ung(?: voi)?|bo|tru)\s+(?:co|an|chua|dung|duoc|voi)?\s*([a-z ]{1,25})"

EXERCISE_WORDS = r"(bai tap|dong tac|tap luyen|\btap\b|nhom co|co bung|co nguc|\bnguc\b|\bvai\b|\blung\b|\bdui\b|\bmong\b|bap tay|tay truoc|tay sau|bap chan|squat|plank|deadlift|gym|cardio|hit dat|chong day|gap bung|nhay day|keo xa|chay bo|ta don|ta dong|ta am|day khang luc|khoi dong)"
DISH_WORDS = r"(\bmon\b|\ban\b|\bbua\b|kcal|calo|\bdam\b|protein|tinh bot|chat beo|thuc an|thuc don|\bchay\b(?! bo)|\bthit\b|\bpho\b|\bbun\b|\bcom\b|\bchao\b|\bxoi\b|\bbanh\b|\bcanh\b|\bsua\b|\btrung\b|\bga\b|(?<!chay )\bbo\b)"


GOAL_TERMS = {
    "lose_fat": r"(giam can|giam mo|giam beo|siet (dang|mo|co)|dot (mo|calo)|eo thon|bung phang|it calo|it kcal|de giam)",
    "gain_muscle": r"(tang co|len co|tang can|len can|bulk|to co|nhieu co)",
}
MY_GOAL = r"(muc tieu cua (minh|toi|em)|hop voi (minh|toi|em)|phu hop (voi|cho) (minh|toi|em)|tot cho (minh|toi|em))"


@dataclass
class QueryConstraints:
    kind: str | None = None  # dish | exercise | None (cả hai)
    in_domain: bool = False  # câu hỏi có từ thuộc lĩnh vực món ăn / bài tập
    avoid_allergens: set[str] = field(default_factory=set)
    avoid_tags: set[str] = field(default_factory=set)
    require_tags: set[str] = field(default_factory=set)
    meal_types: set[str] = field(default_factory=set)
    equipment: set[str] | None = None  # None = không giới hạn
    beginner_only: bool = False
    goal: str | None = None  # lose_fat | gain_muscle: câu hỏi theo mục tiêu → code xếp hạng (app.rag.goal)

    def describe(self) -> dict:
        out: dict = {}
        if self.kind:
            out["kind"] = self.kind
        if self.avoid_allergens:
            out["avoid_allergens"] = sorted(self.avoid_allergens)
        if self.avoid_tags:
            out["avoid_tags"] = sorted(self.avoid_tags)
        if self.require_tags:
            out["require_tags"] = sorted(self.require_tags)
        if self.meal_types:
            out["meal_types"] = sorted(self.meal_types)
        if self.equipment is not None:
            out["equipment"] = sorted(self.equipment)
        if self.beginner_only:
            out["level"] = "beginner"
        if self.goal:
            out["goal"] = self.goal
        return out


def parse_query(question: str) -> QueryConstraints:
    t = norm(question)
    c = QueryConstraints()
    is_ex = bool(re.search(EXERCISE_WORDS, t))
    is_dish = bool(re.search(DISH_WORDS, t))
    if re.search(GOAL_TERMS["lose_fat"], t):
        c.goal = "lose_fat"
    elif re.search(GOAL_TERMS["gain_muscle"], t):
        c.goal = "gain_muscle"
    c.in_domain = is_ex or is_dish or c.goal is not None
    if is_ex and not is_dish:
        c.kind = "exercise"
    elif is_dish and not is_ex:
        c.kind = "dish"
    for m in re.finditer(NEGATION, t):
        phrase = m.group(1)
        for pat, codes in ALLERGEN_TERMS:
            if re.search(pat, phrase):
                c.avoid_allergens |= codes
        for pat, tag in TAG_TERMS:
            if re.search(pat, phrase):
                c.avoid_tags.add(tag)
    if re.search(r"(mon chay|an chay|do chay|\bchay\b(?! bo))", t):
        c.require_tags.add("vegetarian")
    if c.kind != "exercise":
        for pat, meal in MEAL_TERMS:
            if re.search(pat, t):
                c.meal_types.add(meal)
    if re.search(r"(tai nha|khong co ta|khong (can|dung|co) dung cu|tay khong)", t):
        c.equipment = {"bodyweight", "band"}
    if re.search(r"(nguoi moi|moi tap|moi bat dau|de tap)", t):
        c.beginner_only = True
    return c
