"""Đánh giá trợ lý hỏi đáp RAG bằng LLM-as-judge.

    cd backend
    python -m eval.run_rag_eval                 # cần LLM_PROVIDER thật trong .env (không chạy với mock)
    python -m eval.run_rag_eval --only C01 R04  # chạy vài câu

Với mỗi câu trong eval/rag_cases.py:
  1. Trợ lý trả lời như trong ứng dụng (RagQA.answer: truy xuất → LLM → kiểm tra grounding bằng code).
  2. Câu trả lời "không có thông tin": chấm bằng luật (đúng nếu câu hỏi ngoài dữ liệu, sai nếu trong dữ liệu).
  3. Còn lại: LLM giám khảo (eval/prompts/rag_judge.md, temperature 0) đọc câu hỏi, hồ sơ, tài liệu đã truy xuất,
     số liệu code tính và câu trả lời, rồi chấm 4 tiêu chí 1–5: bám nguồn, đúng trọng tâm, tôn trọng ràng buộc, hữu ích;
     verdict pass khi cả 4 tiêu chí ≥ 4.
Kết quả: eval/results/<name>.md + .json và eval/results/latest_rag.md.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from string import Template
from typing import Literal

from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.core.nutrition import NutritionCalculator  # noqa: E402
from app.db.catalog import CatalogStore  # noqa: E402
from app.llm.base import llm_call_log  # noqa: E402
from app.llm.factory import build_llm  # noqa: E402
from app.models.schemas import UserProfile  # noqa: E402
from app.pipeline.services import Services  # noqa: E402
from app.rag.factory import build_retriever  # noqa: E402
from app.rag.qa import GOAL_VI, RagQA  # noqa: E402
from eval.rag_cases import RAG_CASES  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "results"
JUDGE_PROMPT = HERE / "prompts" / "rag_judge.md"
CRITERIA = {"faithfulness": "Bám nguồn", "relevance": "Đúng trọng tâm", "constraints": "Tôn trọng ràng buộc",
            "helpfulness": "Hữu ích"}
GROUPS = {"N": "Gọi đúng tên", "P": "Diễn đạt khác", "C": "Ràng buộc", "G": "Theo mục tiêu", "R": "Theo hồ sơ",
          "O": "Ngoài dữ liệu"}
BASE_PROFILE = dict(age=25, sex="female", weight_kg=60, height_cm=160, goal="maintain", sessions_per_week=3,
                    equipment=["bodyweight", "dumbbell", "barbell", "machine", "cable", "band", "kettlebell"],
                    level="intermediate", status="ok")


class JudgeOut(BaseModel):
    faithfulness: int = Field(ge=1, le=5)
    relevance: int = Field(ge=1, le=5)
    constraints: int = Field(ge=1, le=5)
    helpfulness: int = Field(ge=1, le=5)
    unsupported: list[str] = []
    violations: list[str] = []
    verdict: Literal["pass", "fail"]
    reason: str = ""


def make_profile(over: dict | None) -> UserProfile | None:
    return UserProfile.model_validate({**BASE_PROFILE, **over}) if over else None


def profile_desc(p: UserProfile | None, t) -> str:
    if p is None:
        return "chưa có hồ sơ"
    parts = [f"{p.age} tuổi, {p.weight_kg} kg, {p.height_cm} cm, mục tiêu {GOAL_VI.get(p.goal.value, p.goal.value)}",
             f"trình độ {p.level.value}", "dụng cụ: " + ", ".join(e.value for e in p.equipment)]
    if t:
        parts.append(f"{round(t.kcal)} kcal/ngày, đạm {round(t.protein_g)} g/ngày")
    if p.allergens:
        parts.append("DỊ ỨNG: " + ", ".join(a.value for a in p.allergens))
    if p.excluded_tags:
        parts.append("KHÔNG ĂN: " + ", ".join(x.value for x in p.excluded_tags))
    return "; ".join(parts)


def judge_prompt(case: dict, r, pdesc: str) -> tuple[str, str]:
    text = Template(JUDGE_PROMPT.read_text(encoding="utf-8")).safe_substitute(
        question=case["q"], absent="CÓ" if case.get("absent") else "không", expect=case.get("expect") or "(không có)",
        profile=pdesc, documents="\n".join(f"[{h.id}] {h.text}" for h in r.hits) or "(không có)",
        facts="\n".join(r.facts) or "(không có)", answer=r.reply)
    system, _, user = text.partition("---USER---")
    return system.strip(), user.strip()


def run_case(case: dict, qa: RagQA, llm) -> dict:
    p = make_profile(case.get("profile"))
    t = NutritionCalculator.compute_target(p) if p else None
    row = {"case": case["id"], "q": case["q"], "absent": bool(case.get("absent")), "error": None}
    log: list[dict] = []
    tok = llm_call_log.set(log)
    try:
        t0 = time.perf_counter()
        r = qa.answer(case["q"], p, t)
        row["answer_ms"] = round((time.perf_counter() - t0) * 1000)
        row.update(found=r.found, grounded=r.grounded if r.found else None, sources=r.sources,
                   docs=[h.id for h in r.hits], reply=r.reply)
        answer_tokens = sum(x.get("input_tokens", 0) + x.get("output_tokens", 0) for x in log)
        if not r.found:  # câu "không có thông tin" là văn bản cố định của hệ thống: chấm bằng luật
            ok = row["absent"]
            row.update(judge=None, verdict="pass" if ok else "fail",
                       reason="Từ chối đúng: dữ liệu không có." if ok else "Từ chối nhầm: dữ liệu có thông tin này.")
        else:
            system, user = judge_prompt(case, r, profile_desc(p, t))
            j = llm.structured("rag_judge", system, user, JudgeOut, temperature=0.0)
            row.update(judge=j.model_dump(), verdict=j.verdict, reason=j.reason)
        row["answer_tokens"] = answer_tokens
        row["judge_tokens"] = sum(x.get("input_tokens", 0) + x.get("output_tokens", 0) for x in log) - answer_tokens
    except Exception as e:  # lỗi LLM / mạng: ghi lại, không dừng cả bộ
        row.update(error=f"{type(e).__name__}: {str(e)[:200]}", verdict="error")
    finally:
        llm_call_log.reset(tok)
    print(f"  {case['id']}: {row['verdict']:5}  {row.get('reason', row['error'])}", flush=True)
    return row


def mean(xs) -> float:
    xs = list(xs)
    return round(statistics.mean(xs), 2) if xs else 0.0


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "–"


def render(rows: list[dict], model: str, name: str) -> str:
    judged = [r for r in rows if r.get("judge")]
    passed = sum(r["verdict"] == "pass" for r in rows)
    inscope = [r for r in rows if not r["absent"] and not r["error"]]
    absent = [r for r in rows if r["absent"] and not r["error"]]
    answered = [r for r in rows if r.get("found")]
    L = [f"# Đánh giá RAG bằng LLM-as-judge `{name}`", "",
         f"Trợ lý & giám khảo: **{model}** · {datetime.now():%d/%m/%Y %H:%M} · {len(rows)} câu hỏi", "",
         "## Tổng hợp", "", "| Chỉ số | Giá trị |", "|---|---|",
         f"| **Đạt (pass)** | **{pct(passed, len(rows))}** |",
         f"| Câu trong dữ liệu được trả lời | {pct(sum(bool(r['found']) for r in inscope), len(inscope))} |",
         f"| Câu ngoài dữ liệu từ chối đúng | {pct(sum(not r['found'] for r in absent), len(absent))} |",
         f"| Grounding bằng code không phải cắt câu | {pct(sum(bool(r['grounded']) for r in answered), len(answered))} |",
         f"| Lỗi khi chạy | {sum(bool(r['error']) for r in rows)} |",
         f"| Thời gian trả lời TB | {mean(r['answer_ms'] for r in rows if 'answer_ms' in r) / 1000:.1f} s |",
         f"| Token TB / câu (trợ lý + giám khảo) | {mean(r['answer_tokens'] for r in rows if 'answer_tokens' in r):.0f} + "
         f"{mean(r['judge_tokens'] for r in rows if 'judge_tokens' in r):.0f} |", "",
         f"Điểm giám khảo (1–5, trung bình trên {len(judged)} câu có trả lời):", "",
         "| Tiêu chí | Điểm TB | Số câu < 4 |", "|---|---|---|"]
    for k, label in CRITERIA.items():
        L.append(f"| {label} | {mean(r['judge'][k] for r in judged):.2f} | {sum(r['judge'][k] < 4 for r in judged)} |")
    L += ["", "Theo nhóm câu hỏi:", "", "| Nhóm | Đạt | " + " | ".join(CRITERIA.values()) + " |",
          "|---|---|" + "---|" * len(CRITERIA)]
    for g, label in GROUPS.items():
        rs = [r for r in rows if r["case"].startswith(g)]
        js = [r for r in rs if r.get("judge")]
        L.append(f"| {g} – {label} | {pct(sum(r['verdict'] == 'pass' for r in rs), len(rs))} | "
                 + " | ".join(f"{mean(r['judge'][k] for r in js):.2f}" if js else "–" for k in CRITERIA) + " |")
    fails = [r for r in rows if r["verdict"] != "pass"]
    L += ["", f"## Câu không đạt ({len(fails)})", ""]
    for r in fails:
        j = r.get("judge") or {}
        L.append(f"- **{r['case']}** {r['q']} — {r.get('reason') or r['error']}")
        if j.get("unsupported"):
            L.append(f"  - Không có nguồn: {'; '.join(j['unsupported'])}")
        if j.get("violations"):
            L.append(f"  - Vi phạm: {'; '.join(j['violations'])}")
    L += ["", "<details><summary>Chi tiết từng câu</summary>", "",
          "| Ca | Câu hỏi | Kết quả | F | R | C | H | Nguồn | Trích câu trả lời |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        j = r.get("judge") or {}
        reply = (r.get("reply") or r["error"] or "").replace("\n", " ").replace("|", "/")[:180]
        L.append(f"| {r['case']} | {r['q']} | {r['verdict']} | " + " | ".join(str(j.get(k, '–')) for k in CRITERIA)
                 + f" | {', '.join(r.get('sources') or [])} | {reply} |")
    L += ["", "</details>", "",
          "F = bám nguồn, R = đúng trọng tâm, C = tôn trọng ràng buộc, H = hữu ích. Giám khảo cùng model với trợ lý "
          "nên có thể thiên vị câu trả lời của chính nó; câu \"không có thông tin\" chấm bằng luật, không qua giám khảo."]
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default=datetime.now().strftime("rag_judge_%Y%m%d_%H%M"))
    ap.add_argument("--only", nargs="*", help="chỉ chạy các mã ca này")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    if settings.llm_provider == "mock":
        sys.exit("LLM-as-judge cần LLM thật: đặt LLM_PROVIDER (vd. openrouter) và khóa trong backend/.env.")

    catalog = CatalogStore.from_json(settings.data_dir)
    llm = build_llm(settings)
    svc = Services.build(catalog, llm, retriever=build_retriever(catalog, settings))
    qa = RagQA(svc)
    model = settings.resolved_model()
    cases = [c for c in RAG_CASES if not args.only or c["id"] in args.only]
    print(f"LLM-as-judge: {model}, {len(cases)} câu")

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        rows = list(ex.map(lambda c: run_case(c, qa, llm), cases))
    report = render(rows, model, args.name)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{args.name}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / f"{args.name}.md").write_text(report, encoding="utf-8")
    (OUT / "latest_rag.md").write_text(report, encoding="utf-8")
    print("\n" + report)


if __name__ == "__main__":
    main()
