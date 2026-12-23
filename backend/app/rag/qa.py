"""RagQA: hỏi – đáp có truy xuất.

câu hỏi → ràng buộc cứng (code) + lọc theo hồ sơ → truy xuất lai top-k → (không có gì liên quan ⇒ "không có thông tin")
→ LLM trả lời CHỈ từ tài liệu, trích mã nguồn → kiểm tra: nguồn phải nằm trong tài liệu truy xuất,
mọi con số phải có trong tài liệu.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import BaseModel

from app.agent.grounding import GroundingChecker, collect_numbers
from app.core.dish_filter import DishFilter
from app.models.enums import expand_allergens
from app.rag.documents import ALLERGEN_VI, TAG_VI
from app.core.text import norm
from app.core.nutrition import meal_shares
from app.models.enums import LEVEL_RANK, MealType
from app.models.schemas import NutritionTarget, UserProfile
from app.rag.goal import goal_facts, goal_hits
from app.rag.query import MY_GOAL, QueryConstraints, parse_query
from app.rag.retriever import Hit

NO_INFO = ("Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh "
           "nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bài tập (nhóm cơ, dụng cụ, cách tập).")
CITE = re.compile(r"\[([a-z0-9_\-]+)\]")
# Liều lượng tập (thời lượng, số hiệp, số lần): tài liệu không có thì LLM không được tự đặt
DOSE = re.compile(r"(\d+(?:\s*[-–]\s*\d+)?)\s*(phút|giây|hiệp|lần|reps?)\b", re.IGNORECASE)


GOAL_VI = {"lose_fat": "giảm mỡ", "maintain": "giữ cân", "gain_muscle": "tăng cơ"}
MEAL_VI = {"breakfast": "bữa sáng", "lunch": "bữa trưa", "dinner": "bữa tối", "snack": "bữa phụ"}
SNACK_SHARE = 0.10  # bữa phụ khi hồ sơ chỉ có 3 bữa chính
MAX_FOLLOWUPS = 3


class RagAnswerOut(BaseModel):
    answer: str
    sources: list[str] = []
    found: bool = True
    followups: list[str] = []


def clean_followups(xs: list[str], limit: int = MAX_FOLLOWUPS) -> list[str]:
    """Câu hỏi gợi ý tiếp theo do LLM sinh: bỏ trùng, bỏ câu quá dài, tối đa 3 câu."""
    out: list[str] = []
    for x in xs:
        x = re.sub(r"\s+", " ", str(x)).strip(" -•\"'")
        # câu gợi ý là câu NGƯỜI DÙNG gửi cho trợ lý; câu trợ lý hỏi ngược ("Bạn có thích…?") thì bỏ
        if re.match(r"(?i)bạn\b", x):
            continue
        if 4 <= len(x) <= 90 and x.lower() not in {o.lower() for o in out}:
            out.append(x)
    return out[:limit]


def meal_budget(p: UserProfile, t: NutritionTarget, meal: MealType) -> tuple[float, float]:
    """Ngân sách kcal và đạm của một bữa = mục tiêu ngày × tỷ lệ bữa (cùng tỷ lệ với khi lập thực đơn)."""
    share = meal_shares(p.meals_per_day).get(meal, SNACK_SHARE)
    return t.kcal * share, t.protein_g * share


def pct(a: float, b: float) -> int:
    return round(a / b * 100) if b else 0


@dataclass
class QAResult:
    reply: str
    hits: list[Hit] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    found: bool = True
    grounded: bool = True
    constraints: dict = field(default_factory=dict)
    followups: list[str] = field(default_factory=list)
    facts: list[str] = field(default_factory=list)  # số liệu code tính đưa cho LLM (eval dùng để chấm)


class RagQA:
    def __init__(self, svc, top_k: int = 5):
        self.svc = svc
        self.top_k = top_k
        self.grounding = GroundingChecker()

    # ---------------------------------------------------------------- lọc cứng
    def allowed_ids(self, c: QueryConstraints, p: UserProfile | None) -> set[str]:
        cat = self.svc.catalog
        ids: set[str] = set()
        if c.kind in (None, "dish"):
            for d in cat.all_dishes():
                if p is not None and not DishFilter.allowed(d, p):
                    continue
                if {a.value for a in d.allergens} & c.avoid_allergens or {t.value for t in d.tags} & c.avoid_tags:
                    continue
                if c.require_tags and not (c.require_tags <= {t.value for t in d.tags}):
                    continue
                if c.meal_types and not ({m.value for m in d.meal_types} & c.meal_types):
                    continue
                ids.add(d.id)
        if c.kind in (None, "exercise"):
            for e in cat.all_exercises():
                if p is not None:
                    eq = {x.value for x in p.equipment} | {"bodyweight"}
                    if e.equipment.value not in eq or LEVEL_RANK[e.level] > LEVEL_RANK[p.level]:
                        continue
                if c.equipment is not None and e.equipment.value not in c.equipment:
                    continue
                if c.beginner_only and e.level.value != "beginner":
                    continue
                ids.add(e.id)
        return ids

    # ---------------------------------------------------------------- trả lời
    @staticmethod
    def _profile_text(p: UserProfile | None, t: NutritionTarget | None) -> str:
        if p is None:
            return "Hồ sơ người dùng: chưa có."
        parts = [f"Hồ sơ người dùng: mục tiêu {GOAL_VI.get(p.goal.value, p.goal.value) if p.goal else 'chưa rõ'}",
                 f"trình độ tập {p.level.value}, {p.sessions_per_week} buổi/tuần, {p.meals_per_day} bữa/ngày"]
        if t:
            parts.append(f"mục tiêu {round(t.kcal)} kcal/ngày, đạm {round(t.protein_g)} g/ngày")
        if p.allergens:
            parts.append("dị ứng " + ", ".join(a.value for a in p.allergens))
        return "; ".join(parts) + ". (Tài liệu bên dưới đã được lọc theo hồ sơ.)"

    def personal_facts(self, hits: list[Hit], p: UserProfile | None, t: NutritionTarget | None) -> list[str]:
        """Số liệu cá nhân hóa do CODE tính (LLM chỉ được chép lại): % mục tiêu ngày, so với ngân sách bữa."""
        if p is None or t is None:
            return []
        facts = []
        for h in hits:
            d = self.svc.catalog.dish(h.id) if h.kind == "dish" else None
            if d is None:
                continue
            line = (f"[{d.id}] {d.name}: {round(d.kcal)} kcal = {pct(d.kcal, t.kcal)}% kcal mục tiêu ngày; "
                    f"{round(d.protein_g)} g đạm = {pct(d.protein_g, t.protein_g)}% đạm mục tiêu ngày")
            meal = next((m for m in d.meal_types if m in meal_shares(p.meals_per_day)), None)
            if meal is not None:
                kb, pb = meal_budget(p, t, meal)
                share = pct(d.kcal, kb)
                verdict = "vừa" if 80 <= share <= 115 else ("thấp hơn, nên ăn kèm thêm" if share < 80 else "vượt")
                line += (f"; ngân sách {MEAL_VI[meal.value]} của bạn ≈ {round(kb)} kcal, món này bằng {share}% "
                         f"ngân sách ({verdict})")
            facts.append(line)
        return facts

    def blocked_by_profile(self, question: str, p: UserProfile | None) -> list[tuple]:
        """Món được nhắc đích danh trong câu hỏi nhưng bị hồ sơ loại (dị ứng / không ăn / quá ngân sách)."""
        if p is None:
            return []
        q = f" {norm(question)} "
        out = []
        for d in self.svc.catalog.all_dishes():
            name = norm(re.sub(r"\(.*?\)", "", d.name)).strip()
            if f" {name} " not in q or DishFilter.allowed(d, p):
                continue
            why = [f"dị ứng {ALLERGEN_VI.get(a.value, a.value)}" for a in d.allergens if a in expand_allergens(p.allergens)]
            why += [f"không ăn {TAG_VI.get(x.value, x.value)}" for x in d.tags if x in p.excluded_tags]
            out.append((d, ", ".join(why) or "vượt ngân sách ăn mỗi ngày"))
        return out

    def retrieve(self, question: str, p: UserProfile | None = None) -> tuple[QueryConstraints, list[Hit], list[tuple]]:
        """Phần truy xuất (không gọi LLM): ràng buộc → lọc → tìm lai / xếp hạng theo mục tiêu.

        Trả về (ràng buộc, tài liệu, món bị hồ sơ loại mà câu hỏi nhắc tới). Danh sách rỗng = ngoài lĩnh vực.
        """
        c = parse_query(question)
        if not c.in_domain and not self.svc.retriever.mentions_title(question):
            # Không có từ nào thuộc lĩnh vực và không nhắc tên món / bài nào: không truy xuất để tránh khớp ngẫu nhiên
            return c, [], []
        if c.goal is None and p is not None and p.goal and p.goal.value != "maintain" and re.search(MY_GOAL, norm(question)):
            c.goal = p.goal.value  # "món nào hợp với mục tiêu của mình" → dùng mục tiêu trong hồ sơ
        allowed = self.allowed_ids(c, p)
        if c.goal and c.kind != "exercise" and not self.svc.retriever.mentions_title(question):
            # Câu hỏi theo mục tiêu: code xếp hạng theo tiêu chí dinh dưỡng thay vì tìm theo từ
            hits = goal_hits(self.svc.retriever, self.svc.catalog, c.goal, c.kind, allowed, c.meal_types)
        elif c.goal and c.kind == "exercise":
            hits = goal_hits(self.svc.retriever, self.svc.catalog, c.goal, "exercise", allowed, set())
        else:
            hits = self.svc.retriever.search(question, k=self.top_k, kind=c.kind, allowed_ids=allowed)
        # Món người dùng hỏi đích danh nhưng hồ sơ đã loại: vẫn trả số liệu, kèm cảnh báo và gợi ý món khác
        blocked = self.blocked_by_profile(question, p)
        docs_by_id = {d.id: d for d in self.svc.retriever.docs}
        extra = [Hit(d.id, "dish", d.name, docs_by_id[d.id].text, 1.0, 0.0, None)
                 for d, _ in blocked if d.id in docs_by_id and d.id not in {h.id for h in hits}]
        return c, extra + hits, blocked

    def answer(self, question: str, p: UserProfile | None = None, t: NutritionTarget | None = None) -> QAResult:
        c, hits, blocked = self.retrieve(question, p)
        if not hits:
            return QAResult(reply=NO_INFO, found=False, constraints=c.describe())

        docs = "\n".join(f"[{h.id}] {h.text}" for h in hits)
        facts = [f"[{d.id}] {d.name}: KHÔNG hợp hồ sơ người dùng ({why}). Nếu được hỏi thì nêu số liệu, nhưng nói rõ "
                 f"lý do và khuyên chọn món khác trong tài liệu." for d, why in blocked]
        facts += (goal_facts(hits, self.svc.catalog, c.goal) if c.goal else []) + self.personal_facts(
            [h for h in hits if h.id not in {d.id for d, _ in blocked}], p, t)
        system, user = self.svc.prompts.render(
            "rag_answer", question=question, documents=docs, profile=self._profile_text(p, t),
            facts="\n".join(facts) if facts else "(chưa có hồ sơ: không có số liệu cá nhân, đừng đoán)")
        ctx = {"question": question, "facts": facts, "has_profile": p is not None,
               "hits": [{"id": h.id, "kind": h.kind, "title": h.title, "text": h.text} for h in hits]}
        out = self.svc.llm.structured("rag_answer", system, user, RagAnswerOut, context=ctx, temperature=0.2)
        followups = clean_followups(out.followups)
        if not out.found:
            # Câu "không có thông tin" dùng văn bản cố định của hệ thống: không để lọt số liệu chưa kiểm tra
            return QAResult(reply=NO_INFO, hits=hits, found=False, constraints=c.describe(), followups=followups,
                            facts=facts)

        # 1) nguồn trích dẫn phải nằm trong tài liệu vừa truy xuất
        hit_ids = {h.id for h in hits}
        cited = [i for i in dict.fromkeys(CITE.findall(out.answer) + out.sources) if i in hit_ids]
        text = CITE.sub(lambda m: m.group(0) if m.group(1) in hit_ids else "", out.answer)
        grounded = len(cited) > 0 and len(cited) == len(set(CITE.findall(out.answer) + out.sources))

        # 2) mọi con số kèm đơn vị phải có trong tài liệu (hoặc trong câu hỏi / mục tiêu của người dùng)
        allowed_nums = collect_numbers([h.text for h in hits]) | collect_numbers(question) | collect_numbers(facts)
        if t:
            allowed_nums |= collect_numbers(t.model_dump())
        bad = self.grounding.check(text, allowed_nums)
        bad += [m.group(0) for m in DOSE.finditer(text)
                if any(float(n) not in allowed_nums for n in re.findall(r"\d+", m.group(1)))]
        if bad:
            grounded = False
            text = self.grounding.strip_sentences(text, bad)
            if not text:
                text = "Theo dữ liệu của hệ thống:\n" + "\n".join(f"• {h.text.split('. ')[0]} [{h.id}]" for h in hits[:3])
                cited = [h.id for h in hits[:3]]
        if not cited:
            cited = [h.id for h in hits[:3]]
        return QAResult(reply=re.sub(r"[ \t]+", " ", text).strip(), hits=hits, sources=cited, found=True,
                        grounded=grounded, constraints=c.describe(), followups=followups, facts=facts)
