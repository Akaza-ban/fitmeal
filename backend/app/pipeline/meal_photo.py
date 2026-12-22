"""MealPhotoPipeline: chụp ảnh bữa ăn → nhận món → tính kcal → lời khuyên theo mục tiêu.

  1. LLM thị giác (GPT-4o-mini) liệt kê món + ước lượng khẩu phần   — LLM chỉ NHẬN DIỆN, không tính kcal
  2. Ánh xạ tên món → mã món trong CSDL: khớp đúng tên, nếu không thì truy xuất RAG (top-1 món ăn)
  3. CODE tính kcal / đạm = số liệu món × khẩu phần, so với ngân sách bữa và mục tiêu ngày,
     cảnh báo dị ứng theo hồ sơ, tìm món thay thế nhẹ hơn / nhiều đạm hơn
  4. LLM viết lời khuyên CHỈ từ kết quả bước 3; mọi con số được đối chiếu lại (GroundingChecker)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from app.agent.grounding import GroundingChecker, collect_numbers
from app.core.dish_filter import DishFilter
from app.core.text import norm
from app.models.enums import MealType, expand_allergens
from app.models.schemas import Dish, NutritionTarget, UserProfile
from app.rag.documents import ALLERGEN_VI, MEAL_VI
from app.rag.qa import CITE, clean_followups, meal_budget, pct
from app.rag.retriever import STOPWORDS

MIN_PORTION, MAX_PORTION = 0.25, 3.0
MIN_CONFIDENCE = 0.35
LOW, HIGH = 80, 115  # % ngân sách bữa: dưới LOW là thiếu, trên HIGH là dư


class PhotoItem(BaseModel):
    name: str
    portion: float = 1.0
    confidence: float = 0.7


class PhotoOut(BaseModel):
    is_food: bool = True
    items: list[PhotoItem] = []
    note: str = ""


class AdviceOut(BaseModel):
    advice: str
    followups: list[str] = []


class MealItem(BaseModel):
    detected: str  # tên LLM nhìn thấy
    dish_id: str | None = None  # None: món chưa có trong dữ liệu → không tính kcal
    dish_name: str | None = None
    match: str = "none"  # exact | rag | none
    portion: float = 1.0
    confidence: float = 0.0
    kcal: float = 0
    protein_g: float = 0
    carb_g: float = 0
    fat_g: float = 0
    allergens: list[str] = []


class MealAnalysis(BaseModel):
    is_food: bool = True
    note: str = ""
    meal_type: str
    items: list[MealItem] = []
    total: dict[str, float] = Field(default_factory=dict)
    budget_kcal: float | None = None
    budget_protein_g: float | None = None
    pct_budget: int | None = None
    pct_day: int | None = None
    pct_protein_budget: int | None = None
    verdict: str | None = None  # low | ok | high
    warnings: list[str] = []
    alternatives: list[dict] = []
    unmatched: list[str] = []


@dataclass
class PhotoResult:
    analysis: MealAnalysis
    advice: str
    followups: list[str] = field(default_factory=list)
    grounded: bool = True


def guess_meal(hour: int) -> MealType:
    if 4 <= hour < 10:
        return MealType.breakfast
    if 10 <= hour < 14:
        return MealType.lunch
    if 17 <= hour < 22:
        return MealType.dinner
    return MealType.snack


def _words(name: str) -> set[str]:
    return set(_bare(name).split()) - STOPWORDS


def close_enough(detected: str, dish_name: str) -> bool:
    """Kết quả RAG chỉ được nhận khi tên trùng thật sự: chung ≥ 2 từ, hoặc mọi từ của tên nhận được nằm trong tên món.
    Tránh 'nước ngọt' → 'canh rau ngót', 'rau sống' → 'rau cải luộc' (chỉ chung một từ)."""
    a, b = _words(detected), _words(dish_name)
    return bool(a) and (len(a & b) >= 2 or a <= b)


def _bare(name: str) -> str:
    """Tên món bỏ phần khẩu phần trong ngoặc: 'Trứng gà luộc (2 quả)' → 'trung ga luoc'."""
    return norm(re.sub(r"\(.*?\)", "", name)).strip()


class MealPhotoPipeline:
    def __init__(self, svc):
        self.svc = svc
        self.grounding = GroundingChecker()

    # ------------------------------------------------------------ bước 1: nhận diện
    def detect(self, image_url: str, note: str) -> PhotoOut:
        menu = "\n".join(f"- {d.name} — {d.serving_g} g" for d in self.svc.catalog.all_dishes())
        system, user = self.svc.prompts.render("meal_photo", note=note or "(không có)", menu=menu)
        return self.svc.llm.structured("meal_photo", system, user, PhotoOut, context={"note": note},
                                       temperature=0.1, image_url=image_url)

    # ------------------------------------------------------------ bước 2: ánh xạ tên → mã món
    def match(self, name: str) -> tuple[Dish | None, str]:
        key = _bare(name)
        for d in self.svc.catalog.all_dishes():
            if _bare(d.name) == key:
                return d, "exact"
        for h in self.svc.retriever.search(name, k=3, kind="dish"):
            d = self.svc.catalog.dish(h.id)
            if d is not None and close_enough(name, d.name):
                return d, "rag"
        return None, "none"

    # ------------------------------------------------------------ bước 3: code tính
    def analyze(self, photo: PhotoOut, meal: MealType, p: UserProfile | None,
                t: NutritionTarget | None) -> MealAnalysis:
        a = MealAnalysis(is_food=photo.is_food and bool(photo.items), note=photo.note.strip()[:200],
                         meal_type=meal.value)
        if not a.is_food:
            return a
        merged: dict[str, MealItem] = {}
        for it in photo.items[:8]:
            portion = min(max(float(it.portion or 1.0), MIN_PORTION), MAX_PORTION)
            d, how = self.match(it.name) if it.confidence >= MIN_CONFIDENCE else (None, "none")
            if d is None:
                a.unmatched.append(it.name.strip()[:60])
                a.items.append(MealItem(detected=it.name.strip()[:60], portion=portion, confidence=it.confidence))
                continue
            if d.id in merged:  # cùng một món nhận 2 lần → cộng khẩu phần
                portion += merged[d.id].portion
            merged[d.id] = MealItem(
                detected=it.name.strip()[:60], dish_id=d.id, dish_name=d.name, match=how,
                portion=round(portion, 2), confidence=it.confidence,
                kcal=round(d.kcal * portion), protein_g=round(d.protein_g * portion, 1),
                carb_g=round(d.carb_g * portion, 1), fat_g=round(d.fat_g * portion, 1),
                allergens=[x.value for x in d.allergens])
        a.items = list(merged.values()) + [x for x in a.items if x.dish_id is None]
        known = [x for x in a.items if x.dish_id]
        a.total = {k: round(sum(getattr(x, k) for x in known), 1) for k in ("kcal", "protein_g", "carb_g", "fat_g")}
        a.total["kcal"] = round(a.total["kcal"])

        if p is not None:
            mine = {x.value for x in expand_allergens(p.allergens)}
            for x in known:
                bad = [ALLERGEN_VI.get(al, al) for al in x.allergens if al in mine]
                if bad:
                    a.warnings.append(f"{x.dish_name} có {', '.join(bad)} — bạn đã khai báo dị ứng / không ăn được.")
        if p is not None and t is not None and known:
            kb, pb = meal_budget(p, t, meal)
            a.budget_kcal, a.budget_protein_g = round(kb), round(pb)
            a.pct_budget = pct(a.total["kcal"], kb)
            a.pct_day = pct(a.total["kcal"], t.kcal)
            a.pct_protein_budget = pct(a.total["protein_g"], pb)
            a.verdict = "low" if a.pct_budget < LOW else ("high" if a.pct_budget > HIGH else "ok")
            a.alternatives = self.alternatives(a, meal, p, kb)
        return a

    def alternatives(self, a: MealAnalysis, meal: MealType, p: UserProfile, budget: float) -> list[dict]:
        """Dư kcal → món cùng bữa nhẹ hơn, nhiều đạm; thiếu đạm → món bổ sung đạm vừa phần ngân sách còn lại."""
        eaten = {x.dish_id for x in a.items}
        pool = [d for d in DishFilter(self.svc.catalog).filter(p) if meal in d.meal_types and d.id not in eaten]
        if a.verdict == "high":
            pool = [d for d in pool if d.kcal <= budget]
            reason = "nhẹ hơn, vừa ngân sách bữa"
        elif (a.pct_protein_budget or 100) < LOW:
            room = max(budget - a.total["kcal"], 150)
            pool = [d for d in pool if d.kcal <= room and d.protein_g * 4 / max(d.kcal, 1) >= 0.25]
            reason = "bổ sung đạm"
        else:
            return []
        pool.sort(key=lambda d: (-d.protein_g / max(d.kcal, 1), d.kcal))
        return [{"id": d.id, "name": d.name, "kcal": round(d.kcal), "protein_g": round(d.protein_g), "reason": reason}
                for d in pool[:3]]

    # ------------------------------------------------------------ bước 4: lời khuyên có kiểm tra số
    @staticmethod
    def facts_text(a: MealAnalysis, p: UserProfile | None, t: NutritionTarget | None) -> str:
        lines = [f"Bữa: {MEAL_VI[a.meal_type]}. Mô tả ảnh: {a.note or 'không có'}"]
        for x in a.items:
            if x.dish_id:
                lines.append(f"- [{x.dish_id}] {x.dish_name} × {x.portion:g} suất: {round(x.kcal)} kcal, "
                             f"{x.protein_g:g} g đạm, {x.carb_g:g} g tinh bột, {x.fat_g:g} g chất béo")
            else:
                lines.append(f"- {x.detected}: chưa có trong dữ liệu, không tính được kcal")
        lines.append(f"Tổng (các món đã tính): {round(a.total.get('kcal', 0))} kcal, {a.total.get('protein_g', 0):g} g đạm")
        if a.budget_kcal is not None and t is not None:
            v = {"low": "thấp hơn ngân sách", "ok": "vừa ngân sách", "high": "vượt ngân sách"}[a.verdict or "ok"]
            lines.append(f"Ngân sách {MEAL_VI[a.meal_type]} của người dùng: {round(a.budget_kcal)} kcal, "
                         f"{round(a.budget_protein_g or 0)} g đạm. Bữa này = {a.pct_budget}% ngân sách kcal ({v}), "
                         f"{a.pct_protein_budget}% ngân sách đạm, {a.pct_day}% mục tiêu ngày "
                         f"({round(t.kcal)} kcal/ngày).")
        elif p is None:
            lines.append("Người dùng chưa có hồ sơ: chưa so được với mục tiêu riêng.")
        for w in a.warnings:
            lines.append(f"CẢNH BÁO: {w}")
        for alt in a.alternatives:
            lines.append(f"MÓN THAY THẾ ({alt['reason']}): [{alt['id']}] {alt['name']} — {alt['kcal']} kcal, "
                         f"{alt['protein_g']} g đạm")
        return "\n".join(lines)

    def advise(self, a: MealAnalysis, p: UserProfile | None, t: NutritionTarget | None) -> tuple[str, list[str], bool]:
        facts = self.facts_text(a, p, t)
        system, user = self.svc.prompts.render("meal_advice", analysis=facts)
        out = self.svc.llm.structured("meal_advice", system, user, AdviceOut, context={"analysis": facts},
                                      temperature=0.3)
        allowed_ids = {x.dish_id for x in a.items if x.dish_id} | {x["id"] for x in a.alternatives}
        text = CITE.sub(lambda m: m.group(0) if m.group(1) in allowed_ids else "", out.advice)
        allowed = collect_numbers(facts) | collect_numbers(a.model_dump())
        bad = self.grounding.check(text, allowed)
        grounded = not bad
        if bad:
            text = self.grounding.strip_sentences(text, bad)
        if not text.strip():
            text = self.fallback(a)
        return re.sub(r"[ \t]+", " ", text).strip(), clean_followups(out.followups), grounded

    @staticmethod
    def fallback(a: MealAnalysis) -> str:
        """Lời nhận xét do code soạn, dùng khi câu của LLM bị loại hết vì số liệu không khớp."""
        if a.pct_budget is None:
            return f"Bữa này khoảng {round(a.total.get('kcal', 0))} kcal theo dữ liệu của hệ thống."
        v = {"low": "còn thấp hơn", "ok": "vừa với", "high": "vượt"}[a.verdict or "ok"]
        return f"Bữa này khoảng {round(a.total['kcal'])} kcal, {v} ngân sách bữa của bạn ({a.pct_budget}%)."

    def run(self, image_url: str, note: str, meal: MealType, p: UserProfile | None,
            t: NutritionTarget | None) -> PhotoResult:
        photo = self.detect(image_url, note)
        a = self.analyze(photo, meal, p, t)
        if not a.is_food:
            return PhotoResult(a, "Mình chưa nhận ra món ăn nào trong ảnh. Bạn thử chụp gần hơn, đủ sáng và thấy rõ "
                                  "cả bát / đĩa nhé.", grounded=True)
        if not any(x.dish_id for x in a.items):
            names = ", ".join(a.unmatched)
            return PhotoResult(a, f"Mình thấy: {names}. Tiếc là các món này chưa có trong dữ liệu dinh dưỡng của hệ "
                                  "thống nên mình không ước tính kcal để tránh nói sai.", grounded=True)
        advice, followups, grounded = self.advise(a, p, t)
        return PhotoResult(a, advice, followups, grounded)
