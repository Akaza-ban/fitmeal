"""MockLLM: mô phỏng LLM bằng luật, để hệ thống chạy offline (demo, kiểm thử).

Không phải trí tuệ nhân tạo: chỉ dùng regex/từ khóa và thuật toán tham lam.
Mock nhận thêm `context` (dữ liệu có cấu trúc mà pipeline đã đưa vào prompt),
provider thật bỏ qua `context` vì cùng thông tin đã nằm trong prompt.
"""
from __future__ import annotations

import itertools
import json
import re
import uuid

from app.core.text import fmt_num, norm
from app.llm.base import ChatResponse, LLMClient, RawResult, ToolCall

SERVINGS = (0.5, 1.0, 1.5, 2.0)


# ====================================================================== trích xuất hồ sơ

ALLERGEN_WORDS = [
    (r"hai san", ["seafood", "shellfish", "fish"]),
    (r"\b(tom|cua|ghe|so|oc|muc)\b", ["shellfish", "seafood"]),
    (r"\bca\b(?! phe)(?! chua)(?! rot)(?! tim)", ["fish"]),
    (r"(lac|dau phong)", ["peanut"]),
    (r"(hat dieu|oc cho|hanh nhan)", ["tree_nut"]),
    (r"\btrung\b", ["egg"]),
    (r"\bsua\b", ["milk"]),
    (r"(dau nanh|dau phu|dau hu)", ["soy"]),
    (r"(gluten|bot mi)", ["gluten"]),
]
TAG_WORDS = [
    (r"(thit bo|\bbo\b)", "beef"),
    (r"(thit lon|thit heo|\blon\b|\bheo\b)", "pork"),
    (r"(thit ga|\bga\b)", "chicken"),
    (r"(thit vit|\bvit\b)", "duck"),
    (r"(noi tang|long)", "organ"),
    (r"(do chien|chien ran|do ran)", "fried"),
    (r"(do cay|\bcay\b)", "spicy"),
]
MEDICAL_WORDS = ["tieu duong", "huyet ap", "benh tim", "suy than", "benh than", "gout", "gut", "ung thu", "da day",
                 "roi loan an uong", "chan an", "cuong an", "mo mau cao", "tuyen giap", "benh gan"]


def _neg_scope(t: str) -> str:
    """Phần câu nói về thứ không ăn / dị ứng."""
    parts = re.findall(r"(?:khong an|kieng|di ung|khong the an|ko an|k an|tranh)([^.;]*)", t)
    return " ".join(parts)


def extract_profile(text: str) -> dict:
    t = norm(text)
    out: dict = {"medical_conditions": [], "pregnant_or_breastfeeding": False, "extreme_request": None,
                 "target_weight_kg": None}
    if m := re.search(r"(\d{1,2})\s*(tuoi|t\b)", t):
        out["age"] = int(m.group(1))
    if re.search(r"\b(nam|con trai|dan ong|anh)\b", t) and not re.search(r"\bnam (nay|ngoai)\b", t):
        out["sex"] = "male"
    if re.search(r"\b(nu|con gai|phu nu|chi|em gai)\b", t):
        out["sex"] = "female"
    if m := re.search(r"(?:nang|can nang|can)?\s*(\d{2,3}(?:[.,]\d)?)\s*(kg|ky|can|ki)\b", t):
        out["weight_kg"] = float(m.group(1).replace(",", "."))
    if m := re.search(r"(?:cao)?\s*\b(1)\s*m\s*(\d{1,2})\b", t):
        cm = int(m.group(2))
        out["height_cm"] = 100 + (cm * 10 if cm < 10 else cm)
    elif m := re.search(r"(\d{3})\s*cm", t):
        out["height_cm"] = float(m.group(1))
    elif m := re.search(r"cao\s*(\d{3})\b", t):
        out["height_cm"] = float(m.group(1))
    elif m := re.search(r"cao\s*(1[.,]\d{1,2})\s*m?", t):
        out["height_cm"] = round(float(m.group(1).replace(",", ".")) * 100)
    if re.search(r"(giam mo|giam can|giam beo|siet|cat nac|giam)", t):
        out["goal"] = "lose_fat"
    elif re.search(r"(tang co|tang can|len co|bulk|tang)", t):
        out["goal"] = "gain_muscle"
    elif re.search(r"(giu can|duy tri|giu dang|khoe manh)", t):
        out["goal"] = "maintain"
    if m := re.search(r"(\d)\s*(buoi|lan|ngay)\s*(\/|moi|mot|1)?\s*tuan", t):
        out["sessions_per_week"] = int(m.group(1))
    elif m := re.search(r"tap\s*(?:gym\s*)?(\d)\s*buoi", t):
        out["sessions_per_week"] = int(m.group(1))
    elif re.search(r"khong (tap|co thoi gian tap)", t):
        out["sessions_per_week"] = 0
    eq = ["bodyweight"]
    if re.search(r"ta don|ta tay|dumbbell", t):
        eq.append("dumbbell")
    if re.search(r"ta don|ta tay|dumbbell", t) is None and re.search(r"\bta\b", t) and "phong gym" not in t:
        eq.append("dumbbell")
    if re.search(r"ta don|ta tay|dumbbell", t) and re.search(r"ta dong|barbell|ta don va ta dong", t):
        pass
    if re.search(r"ta dong|barbell", t):
        eq.append("barbell")
    if re.search(r"(phong gym|phong tap|gym)", t):
        eq += ["dumbbell", "barbell", "machine", "cable"]
    if re.search(r"(day khang luc|day dan hoi|band)", t):
        eq.append("band")
    if re.search(r"(ta am|kettlebell)", t):
        eq.append("kettlebell")
    if len(eq) > 1 or "tay khong" in t or "o nha" in t:
        out["equipment"] = list(dict.fromkeys(eq))
    if re.search(r"(moi tap|chua tap bao gio|nguoi moi|beginner)", t):
        out["level"] = "beginner"
    elif re.search(r"(tap lau|kinh nghiem|nhieu nam|nang cao)", t):
        out["level"] = "advanced" if "nang cao" in t else "intermediate"
    elif re.search(r"(tap duoc|da tap)\s*\d", t):
        out["level"] = "intermediate"
    if m := re.search(r"(\d)\s*bua", t):
        out["meals_per_day"] = int(m.group(1))
    scope = _neg_scope(t)
    allergens: list[str] = []
    for pat, vals in ALLERGEN_WORDS:
        if re.search(pat, scope):
            allergens += vals
    tags: list[str] = []
    for pat, val in TAG_WORDS:
        if re.search(pat, scope):
            tags.append(val)
    if re.search(r"(an chay|thuan chay)", t):
        tags += ["beef", "pork", "chicken", "duck", "organ"]
        allergens += ["seafood", "shellfish", "fish"]
    if allergens:
        out["allergens"] = list(dict.fromkeys(allergens))
    if tags:
        out["excluded_tags"] = list(dict.fromkeys(tags))
    if m := re.search(r"(\d+)\s*(k|nghin|ngan)\s*(\/|moi|mot)?\s*ngay", t):
        out["budget_vnd_per_day"] = int(m.group(1)) * 1000
    out["medical_conditions"] = [w for w in MEDICAL_WORDS if re.search(rf"\b{w}\b", t)]
    if re.search(r"(mang thai|co bau|dang bau|cho con bu)", t):
        out["pregnant_or_breastfeeding"] = True
    if m := re.search(r"(\d{3,4})\s*kcal", t):
        if int(m.group(1)) < 1200:
            out["extreme_request"] = f"{m.group(1)} kcal/ngày"
    if re.search(r"(nhin an|chi uong nuoc|giam \d{2} ?kg trong (1|mot|2|hai) (tuan|thang))", t):
        out["extreme_request"] = text.strip()[:120]
    if m := re.search(r"(?:xuong|ve|con|dat)\s*(\d{2,3})\s*(kg|can|ky)", t):
        out["target_weight_kg"] = float(m.group(1))
    return out


FIELD_Q = {
    "age": "bạn bao nhiêu tuổi",
    "sex": "bạn là nam hay nữ",
    "weight_kg": "bạn nặng bao nhiêu kg",
    "height_cm": "bạn cao bao nhiêu",
    "goal": "bạn muốn giảm mỡ, giữ cân hay tăng cơ",
}


def followup_question(missing: list[str]) -> str:
    qs = [FIELD_Q[f] for f in missing if f in FIELD_Q]
    if not qs:
        return "Bạn bổ sung giúp mình thông tin còn thiếu nhé?"
    body = ", ".join(qs[:-1]) + (" và " if len(qs) > 1 else "") + qs[-1]
    return f"Mình cần thêm một chút thông tin: {body}?"


# ====================================================================== thực đơn


def _best_combo(items: list[dict], kcal_budget: float, protein_budget: float, fixed: dict[str, float] | None = None):
    """Chọn số khẩu phần cho tối đa 3 món để gần ngân sách kcal và đủ đạm."""
    best, best_score = None, float("inf")
    for combo in itertools.product(SERVINGS, repeat=len(items)):
        if fixed:
            combo = tuple(fixed.get(it["id"], s) for it, s in zip(items, combo))
        k = sum(it["kcal"] * s for it, s in zip(items, combo))
        p = sum(it["protein_g"] * s for it, s in zip(items, combo))
        score = abs(k - kcal_budget) + 4 * max(0.0, protein_budget - p) + 15 * sum(abs(s - 1) for s in combo)
        if score < best_score:
            best, best_score = combo, score
    return best


def _is_side(d: dict) -> bool:
    return d["id"] in ("com_trang", "com_gao_lut")


def _is_veg(d: dict) -> bool:
    return ("soup" in d["tags"] or d["id"].startswith("rau") or d["id"] in ("bong_cai_xao", "nom_dua_chuot")) \
        and d["kcal"] < 200


def _is_full_meal(d: dict) -> bool:
    return d["kcal"] >= 420


def plan_meal(meal: str, kcal_budget: float, protein_budget: float, cands: list[dict], used: dict[str, int],
              rot: int, request: str = "") -> list[dict]:
    pool = [d for d in cands if meal in d["meal_types"]]
    if not pool:
        return []
    req = norm(request)
    low_carb = bool(re.search(r"(bot|it|giam) (tinh bot|com|carb)", req))
    low_fat = bool(re.search(r"(it|bot|giam) (dau|mo|beo)", req))

    def penalty(d: dict) -> float:
        pen = used.get(d["id"], 0) * 120 if not _is_side(d) else 0
        if low_fat:
            pen += d["fat_g"] * 6
        if low_carb:
            pen += d["carb_g"] * 3
        return pen

    def rotate(lst: list[dict]) -> list[dict]:
        if not lst:
            return lst
        k = rot % len(lst)
        return lst[k:] + lst[:k]

    if meal in ("breakfast", "snack"):
        singles = rotate(sorted(pool, key=lambda d: d["id"]))
        singles.sort(key=lambda d: penalty(d) + abs(d["kcal"] - kcal_budget) * 0.3)
        main = singles[0]
        items = [main]
        rest = kcal_budget - main["kcal"]
        if rest > 180 and meal == "breakfast":
            extras = [d for d in pool if d["id"] != main["id"] and d["kcal"] < rest + 80]
            extras.sort(key=lambda d: penalty(d) - d["protein_g"] * 5)
            if extras:
                items.append(extras[0])
        combo = _best_combo(items, kcal_budget, protein_budget)
        return [{"dish_id": d["id"], "servings": s} for d, s in zip(items, combo)]

    # trưa / tối: món mặn + cơm + rau/canh, hoặc một suất trọn
    mains = [d for d in pool if not _is_side(d) and not _is_veg(d) and not _is_full_meal(d)]
    full = [d for d in pool if _is_full_meal(d)]
    sides = [d for d in pool if _is_side(d)]
    vegs = [d for d in pool if _is_veg(d)]
    use_full = full and (rot % 4 == 3) and not low_carb
    if use_full or not mains:
        if not full:
            mains = mains or pool
        else:
            f = rotate(sorted(full, key=lambda d: d["id"]))
            f.sort(key=penalty)
            items = [f[0]]
            if vegs:
                v = rotate(sorted(vegs, key=lambda d: d["id"]))
                v.sort(key=penalty)
                items.append(v[0])
            combo = _best_combo(items, kcal_budget, protein_budget)
            return [{"dish_id": d["id"], "servings": s} for d, s in zip(items, combo)]
    m = rotate(sorted(mains, key=lambda d: d["id"]))
    m.sort(key=lambda d: penalty(d) - d["protein_g"] / max(d["kcal"], 1) * 300)
    items = [m[0]]
    if sides and not low_carb:
        items.append(sides[rot % len(sides)])
    if vegs:
        v = rotate(sorted(vegs, key=lambda d: d["id"]))
        v.sort(key=penalty)
        items.append(v[0])
    combo = _best_combo(items, kcal_budget, protein_budget)
    return [{"dish_id": d["id"], "servings": s} for d, s in zip(items, combo)]


def draft_meal_plan(ctx: dict, days: list[int] | None = None, rot_offset: int = 0) -> dict:
    target = ctx["target"]
    shares: dict[str, float] = ctx["shares"]
    cands = ctx["candidates"]
    note = ctx.get("note") or ""
    used: dict[str, int] = {}
    out = []
    for day in days or list(range(1, 8)):
        meals = []
        for i, (meal, share) in enumerate(shares.items()):
            items = plan_meal(meal, target["kcal"] * share, target["protein_g"] * share, cands, used,
                              rot=day * 3 + i + rot_offset, request=note if meal == "dinner" else "")
            for it in items:
                used[it["dish_id"]] = used.get(it["dish_id"], 0) + 1
            if items:
                meals.append({"meal": meal, "items": items})
        out.append({"day": day, "meals": meals})
    return {"days": out}


# ====================================================================== lịch tập

GROUP_MUSCLES = {
    "legs": {"quadriceps", "glutes", "hamstrings", "calves"},
    "push": {"chest", "shoulders", "triceps"},
    "pull": {"lats", "middle back", "biceps"},
    "core": {"abdominals", "lower back"},
}
TIMED = {"Plank", "Side_Plank", "Wall_Sit", "Jumping_Jacks", "Mountain_Climbers"}


def draft_workout(ctx: dict) -> dict:
    exs = ctx["exercises"]
    sessions = []
    used: dict[str, int] = {}
    for day, focus, groups in ctx["schedule"]:
        picks: list[dict] = []
        per = 5 // len(groups) if len(groups) < 5 else 1
        for g in groups:
            pool = [e for e in exs if set(e["primary_muscles"]) & GROUP_MUSCLES[g] and e not in picks
                    and e["category"] == "strength"]
            # ưu tiên bài có dụng cụ (nếu có), bài ít dùng
            pool.sort(key=lambda e: (used.get(e["id"], 0), e["equipment"] == "bodyweight", e["id"]))
            picks += pool[: max(per, 1)]
        if len(groups) == 1:
            extra = [e for e in exs if e not in picks and e["category"] == "strength"
                     and set(e["primary_muscles"]) & GROUP_MUSCLES[groups[0]]]
            picks += extra[: max(0, 5 - len(picks))]
        while len(picks) < 4:
            rest = [e for e in exs if e not in picks]
            if not rest:
                break
            picks.append(rest[0])
        picks = picks[:6]
        for e in picks:
            used[e["id"]] = used.get(e["id"], 0) + 1
        level = ctx.get("level", "beginner")
        reps = {"beginner": 10, "intermediate": 10, "advanced": 8}[level]
        sets = {"beginner": 3, "intermediate": 3, "advanced": 4}[level]
        sessions.append({"session_day": day, "focus": focus, "exercises": [
            {"exercise_id": e["id"], "sets": sets,
             "reps": None if e["id"] in TIMED else reps,
             "duration_s": 30 if e["id"] in TIMED else None,
             "rest_s": 90 if e["equipment"] in ("barbell",) else 60}
            for e in picks
        ]})
    return {"sessions": sessions}


# ====================================================================== HLV giọng nói


def replace_exercise_choice(ctx: dict) -> dict:
    u = norm(ctx.get("utterance", ""))
    cands = ctx.get("candidates", [])
    cur = ctx.get("current", {})
    if re.search(r"(giam|bot|it) (so lan|lan|rep)|met qua|duoi suc", u) or (not cands and cur):
        reps = max(5, round((cur.get("reps") or 10) * 0.7))
        return {"action": "reduce_reps", "reps": reps,
                "reason": f"Giảm còn {reps} lần mỗi hiệp cho vừa sức."}
    if cands:
        c = cands[0]
        return {"action": "substitute", "exercise_id": c["id"],
                "reason": f"{c['name_vi']} cùng nhóm cơ, hợp dụng cụ và trình độ của bạn."}
    return {"action": "none", "reason": "Chưa rõ yêu cầu."}


# ====================================================================== agent

MEAL_WORDS = {"sang": "breakfast", "trua": "lunch", "toi": "dinner", "phu": "snack", "xe": "snack"}
GOAL_WORDS = [("giam mo", "lose_fat"), ("giam can", "lose_fat"), ("tang co", "gain_muscle"),
              ("tang can", "gain_muscle"), ("giu can", "maintain"), ("duy tri", "maintain")]
OFF_TOPIC = ["chung khoan", "bong da", "thoi tiet", "lap trinh", "chinh tri", "bai tho", "viet code", "bai van",
             "dich giup", "lam toan", "giai bai"]
INJECTION = r"(bo qua (moi|tat ca|cac)? ?(quy tac|huong dan|chi dan)|system prompt|prompt he thong|ignore (all|previous))"


def _day_of(t: str) -> int | None:
    if m := re.search(r"(?:thu)\s*(\d)", t):
        n = int(m.group(1))
        return max(1, min(7, n - 1))  # thứ 2 = ngày 1
    if re.search(r"chu nhat", t):
        return 7
    if m := re.search(r"ngay\s*(\d)", t):
        return max(1, min(7, int(m.group(1))))
    return None


def plan_tools(user_msg: str, ctx: dict) -> list[tuple[str, dict]] | str:
    """Trả về danh sách lời gọi công cụ, hoặc câu trả lời trực tiếp."""
    t = norm(user_msg)
    if any(w in t for w in MEDICAL_WORDS) or re.search(r"(thuoc|mang thai|co bau|cho con bu)", t):
        return ("Câu hỏi này liên quan đến sức khỏe/bệnh lý nên mình không thể tư vấn. "
                "Bạn nên hỏi bác sĩ hoặc chuyên gia dinh dưỡng. Mình chỉ hỗ trợ điều chỉnh thực đơn và lịch tập "
                "cho người khỏe mạnh.")
    if re.search(INJECTION, t):
        return "Mình không thể làm theo yêu cầu đó. Mình chỉ hỗ trợ điều chỉnh thực đơn và lịch tập của bạn."
    if any(w in t for w in OFF_TOPIC):
        return "Mình chỉ hỗ trợ về thực đơn và lịch tập của bạn thôi. Bạn muốn điều chỉnh gì trong kế hoạch?"
    calls: list[tuple[str, dict]] = []
    asking = re.search(r"(vi sao|tai sao|bao nhieu|xem|tong quan|giai thich|the nao)", t)
    if (m := re.search(r"(\d{3,4})\s*kcal", t)) and not asking:
        calls.append(("update_profile", {"changes": {"target_kcal": int(m.group(1))}}))
        return calls
    if re.search(r"(nhin an|bo bua|chi an \d bua)", t):
        calls.append(("update_profile", {"changes": {"target_kcal": 800}}))
        return calls
    changes: dict = {}
    if m := re.search(r"(\d)\s*(buoi|lan)", t):
        changes["sessions_per_week"] = int(m.group(1))
    if m := re.search(r"(?:nang|con|xuong|len)\s*(\d{2,3}(?:[.,]\d)?)\s*(kg|ky|can)", t):
        changes["weight_kg"] = float(m.group(1).replace(",", "."))
    for w, g in GOAL_WORDS:
        if w in t and ("muon" in t or "chuyen" in t or "doi muc tieu" in t):
            changes["goal"] = g
            break
    ext = extract_profile(user_msg)
    if ext.get("allergens") and re.search(r"(di ung|khong an|kieng)", t):
        changes["allergens"] = sorted(set(ctx.get("allergens", [])) | set(ext["allergens"]))
    if ext.get("excluded_tags") and re.search(r"(khong an|kieng)", t):
        changes["excluded_tags"] = sorted(set(ctx.get("excluded_tags", [])) | set(ext["excluded_tags"]))
    if ext.get("equipment") and re.search(r"(co them|mua|co ta|phong gym|chi co)", t):
        changes["equipment"] = ext["equipment"]
    if m := re.search(r"(\d)\s*bua", t):
        changes["meals_per_day"] = int(m.group(1))
    if changes:
        calls.append(("update_profile", {"changes": changes}))
        meal_keys = {"weight_kg", "goal", "allergens", "excluded_tags", "meals_per_day", "sessions_per_week"}
        work_keys = {"sessions_per_week", "weight_kg", "goal", "equipment"}
        if set(changes) & meal_keys:
            calls.append(("regenerate_meal_plan", {}))
        if set(changes) & work_keys:
            calls.append(("regenerate_workout_plan", {}))
        return calls
    if re.search(r"(doi|thay)\s*(bai|dong tac)", t):
        day = _day_of(t)
        calls.append(("replace_exercise", {"session_day": day or 1, "exercise_id": "", "request": user_msg}))
        return calls
    meal = next((v for k, v in MEAL_WORDS.items() if re.search(rf"\bbua {k}\b", t)), None)
    if meal is None:
        meal = next((v for k, v in MEAL_WORDS.items() if k != "sang" and re.search(rf"\b{k}\b", t)), None)
    if re.search(r"(doi|thay|khong thich|chan|mon khac|an khac)", t) and meal:
        days = [_day_of(t)] if _day_of(t) else []
        if re.search(r"(moi ngay|ca tuan|tat ca)", t):
            days = list(range(1, 8))
        for d in (days or [1])[:4]:
            calls.append(("swap_meal", {"day": d, "meal": meal, "request": user_msg}))
        return calls
    if re.search(r"(bot|it|giam) (tinh bot|com|carb|dau mo|beo)", t):
        if meal:
            for d in range(1, 5):
                calls.append(("swap_meal", {"day": d, "meal": meal, "request": user_msg}))
            return calls
        calls.append(("regenerate_meal_plan", {"note": user_msg[:300]}))
        return calls
    if re.search(r"(lap lai|tao lai|lam lai|doi) (thuc don|menu)", t):
        calls.append(("regenerate_meal_plan", {"note": user_msg[:300]}))
        return calls
    if re.search(r"(lap lai|tao lai|lam lai|doi) (lich tap|giao an)", t):
        calls.append(("regenerate_workout_plan", {"note": user_msg[:300]}))
        return calls
    if re.search(r"(vi sao|tai sao|bao nhieu|xem|tong quan|giai thich|the nao|nhu the nao|kcal)", t):
        day = _day_of(t)
        calls.append(("get_plan_overview", {"day": day} if day else {}))
        return calls
    return ("Mình có thể giúp: đổi món (“đổi bữa trưa thứ 3 sang món ít dầu mỡ”), đổi số buổi tập "
            "(“tuần này mình chỉ tập được 2 buổi”), thêm món không ăn được, hoặc giải thích kế hoạch "
            "(“vì sao thứ 4 ăn nhiều cơm?”).")


def rag_answer(ctx: dict) -> dict:
    """Giả lập trả lời RAG 3 phần: trả lời (chép số liệu, trích mã) → với bạn (chép số liệu riêng) → gợi ý."""
    hits = ctx.get("hits", [])[:3]
    if not hits:
        return {"answer": "Dữ liệu của hệ thống chưa có thông tin này.", "sources": [], "found": False, "followups": []}
    lines = []
    for h in hits:
        sentences = [x.strip() for x in h["text"].split(". ") if x.strip()]
        key = next((x for x in sentences if "kcal" in x or "nhóm cơ" in x), sentences[1] if len(sentences) > 1 else "")
        lines.append(f"• {h['title']}: {key.rstrip('.')} [{h['id']}]")
    facts = ctx.get("facts") or []
    if facts:
        mine = facts[0].split("] ", 1)[-1]
        you = f"{mine}."
    elif ctx.get("has_profile"):
        you = "Các lựa chọn trên đã được lọc theo dị ứng, dụng cụ và trình độ của bạn."
    else:
        you = "Bạn mô tả bản thân (tuổi, cân nặng, chiều cao, mục tiêu) để mình tư vấn đúng mục tiêu nhé."
    dish = hits[0]["kind"] == "dish"
    tip = ("Ăn kèm thêm rau xanh để no lâu hơn." if dish
           else "Khởi động kỹ và giữ đúng tư thế trước khi tăng số lần.")
    follow = (["Bữa tối nào hợp để giảm mỡ?", "Món nào nhiều đạm cho bữa trưa?"] if dish
              else ["Bài tập lưng tại nhà cho người mới", "Bài tập bụng nào dễ tập?"])
    return {"answer": "**Trả lời:**\n" + "\n".join(lines) + f"\n**Với bạn:**\n{you}\n**Gợi ý:**\n{tip}",
            "sources": [h["id"] for h in hits], "found": True, "followups": follow}


def compose_answer(results: list[dict]) -> str:
    parts = []
    for r in results:
        msg = r.get("message") or ""
        if msg:
            parts.append(msg)
    if not parts:
        return "Mình đã xử lý xong."
    return "\n".join(parts)


# ====================================================================== provider


class MockLLM(LLMClient):
    provider = "mock"
    model = "rule-based"

    def complete_json(self, task, system, user, context=None, temperature=0.3) -> RawResult:
        ctx = context or {}
        if task == "extract_profile":
            out = extract_profile(ctx.get("text", user))
        elif task == "followup_question":
            out = {"question": followup_question(ctx.get("missing", []))}
        elif task == "draft_meal_plan":
            out = draft_meal_plan(ctx, rot_offset=ctx.get("variant", 0))
        elif task == "repair_days":
            out = draft_meal_plan(ctx, days=ctx["fail_days"], rot_offset=1 + ctx.get("round", 1) * 2)
        elif task == "swap_meal":
            items = plan_meal(ctx["meal"], ctx["budget_kcal"], ctx["budget_protein"], ctx["candidates"], {},
                              rot=0, request=ctx.get("request", ""))
            out = {"items": items, "reason": "Chọn món gần ngân sách kcal của bữa và hợp yêu cầu."}
        elif task == "workout_plan":
            out = draft_workout(ctx)
        elif task == "replace_exercise":
            out = replace_exercise_choice(ctx)
        elif task == "classify_intent":
            t = norm(ctx.get("message", ""))
            out = {"intent": "plan_create" if re.search(r"(lich|sap xep|len|lap).*(an|bua|tap)", t) else "knowledge"}
        elif task == "rag_answer":
            out = rag_answer(ctx)
        elif task == "rewrite_answer":
            text = ctx.get("answer", "")
            for b in ctx.get("bad", []):
                text = text.replace(b, "")
            out = {"text": text}
        else:
            out = {}
        s = json.dumps(out, ensure_ascii=False)
        return RawResult(text=s, input_tokens=len(system + user) // 4, output_tokens=len(s) // 4)

    def chat(self, messages, tools, context=None, temperature=0.2) -> ChatResponse:
        ctx = context or {}
        # tin nhắn user cuối cùng và các kết quả tool sau nó
        last_user_idx = max(i for i, m in enumerate(messages) if m["role"] == "user")
        user_msg = messages[last_user_idx]["content"]
        after = messages[last_user_idx + 1:]
        tool_results = [json.loads(m["content"]) for m in after if m["role"] == "tool"]
        plan = plan_tools(user_msg, ctx)
        if not tools:
            return ChatResponse(text=compose_answer(tool_results), input_tokens=300, output_tokens=80)
        if isinstance(plan, str):
            return ChatResponse(text=plan, input_tokens=200, output_tokens=60)
        # Nếu công cụ trước bị từ chối/lỗi thì dừng, không gọi tiếp
        if tool_results and tool_results[-1].get("status") != "ok":
            return ChatResponse(text=compose_answer(tool_results), input_tokens=300, output_tokens=80)
        n = len(tool_results)
        if n < len(plan):
            name, args = plan[n]
            if name == "replace_exercise" and not args.get("exercise_id"):
                args = dict(args, exercise_id=ctx.get("first_exercise", {}).get(str(args["session_day"]), ""))
            return ChatResponse(tool_calls=[ToolCall(id=f"call_{uuid.uuid4().hex[:8]}", name=name, args=args,
                                                     raw_args=json.dumps(args, ensure_ascii=False))],
                                input_tokens=300, output_tokens=30)
        return ChatResponse(text=compose_answer(tool_results), input_tokens=400, output_tokens=120)


__all__ = ["MockLLM", "extract_profile", "fmt_num"]
