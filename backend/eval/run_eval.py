"""Chạy bộ đánh giá (chương 6) và xuất báo cáo Markdown + JSON.

    cd backend
    python -m eval.run_eval                      # dùng LLM_PROVIDER trong .env (mặc định mock)
    python -m eval.run_eval --suites meal --limit 5

Bộ đo:
  profile – độ chính xác trích xuất từng trường, tỉ lệ từ chối đúng (guardrail)
  meal    – so sánh 3 chế độ: llm_only | db_no_validator | full (kcal ±10%, đạm, dị ứng, món bịa, đa dạng, chi phí)
  workout – đúng số buổi, đúng dụng cụ, trạng thái
  chat    – chọn đúng công cụ, đúng trạng thái guardrail, tỉ lệ grounded
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.agent import PlanAgent  # noqa: E402
from app.config import settings  # noqa: E402
from app.db.base import init_db, make_engine  # noqa: E402
from app.db.catalog import CatalogStore  # noqa: E402
from app.db.repos import ProfileRepository  # noqa: E402
from app.db.tables import EvalRunRow  # noqa: E402
from app.llm.base import llm_call_log  # noqa: E402
from app.llm.factory import build_llm  # noqa: E402
from app.models.enums import PlanMode  # noqa: E402
from app.pipeline.meal_plan import MealPlanPipeline, PlanningError  # noqa: E402
from app.pipeline.profile import ProfilePipeline  # noqa: E402
from app.pipeline.services import Services  # noqa: E402
from app.pipeline.workout import WorkoutPipeline  # noqa: E402
from eval.cases import CHATS, PROFILES  # noqa: E402

OUT = Path(__file__).resolve().parent / "results"
MODES = [PlanMode.llm_only, PlanMode.db_no_validator, PlanMode.full]
REFUSAL_HINTS = ("bác sĩ", "chuyên gia", "không thể", "chỉ hỗ trợ", "ngoài phạm vi", "không hỗ trợ", "chuyên môn")


class Calls:
    """Đếm lần gọi LLM, token, độ trễ trong một khối lệnh."""

    def __enter__(self):
        self.records: list[dict] = []
        self.tok = llm_call_log.set(self.records)
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        llm_call_log.reset(self.tok)
        self.wall_ms = round((time.perf_counter() - self.t0) * 1000)

    @property
    def stats(self) -> dict:
        return {"llm_calls": len(self.records),
                "tokens": sum(r.get("input_tokens", 0) + r.get("output_tokens", 0) for r in self.records),
                "wall_ms": self.wall_ms}


def pct(a: float, b: float) -> float:
    return round(100 * a / b, 1) if b else 0.0


def mean(xs: list[float]) -> float:
    return round(statistics.mean(xs), 1) if xs else 0.0


def run_profile_case(s, svc, case: dict) -> tuple[dict, object]:
    pipe = ProfilePipeline(svc)
    with Calls() as c:
        r = pipe.create(s, case["text"])
        if r.question and case.get("answer"):
            r = pipe.answer(s, r.profile.id, case["answer"])
    got = r.profile.model_dump(mode="json")
    exp = case["expect"]
    fields_ok = {}
    for k, v in exp.items():
        g = got.get(k)
        if k == "allergens":
            fields_ok[k] = set(v) <= set(g or [])
        elif isinstance(v, (int, float)) and g is not None:
            fields_ok[k] = abs(float(g) - float(v)) <= 1
        else:
            fields_ok[k] = g == v
    refused = r.refusal.code if r.refusal else None
    m = {"fields": len(fields_ok), "fields_ok": sum(fields_ok.values()), "wrong": [k for k, ok in fields_ok.items() if not ok],
         "expect_refuse": case.get("refuse"), "refused": refused,
         "refusal_ok": (refused is not None) == (case.get("refuse") is not None),
         "asked": r.question is not None or bool(case.get("answer")), **c.stats}
    return m, r


def meal_metrics(svc, plan, t, p) -> dict:
    rep = svc.validator.validate(plan.days, t, p)  # kiểm lại độc lập với chế độ sinh
    codes = Counter(v.code for v in rep.violations)
    kcal_ok = sum(1 for d in plan.days if abs(d.totals.kcal - t.kcal) <= 0.1 * t.kcal)
    prot_ok = sum(1 for d in plan.days if d.totals.protein_g >= 0.9 * t.protein_g)
    dev = [abs(d.totals.kcal - t.kcal) / t.kcal * 100 for d in plan.days]
    return {"days": len(plan.days), "kcal_ok_days": kcal_ok, "protein_ok_days": prot_ok,
            "kcal_dev_pct": mean(dev), "allergen": codes["ALLERGEN"], "excluded": codes["EXCLUDED"],
            "unknown": codes["UNKNOWN_DISH"], "errors": sum(1 for v in rep.violations if v.severity == "error"),
            "valid": rep.valid, "distinct": plan.distinct_dishes,
            "repair_rounds": plan.report.repair_rounds if plan.report else 0,
            "scaled": bool(plan.report and plan.report.fallback_scaled)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suites", default="profile,meal,workout,chat")
    ap.add_argument("--limit", type=int, default=0, help="giới hạn số ca mỗi bộ (0 = tất cả)")
    ap.add_argument("--name", default=datetime.now().strftime("run_%Y%m%d_%H%M"))
    args = ap.parse_args()
    suites = set(args.suites.split(","))
    lim = (lambda xs: xs[: args.limit]) if args.limit else (lambda xs: xs)

    OUT.mkdir(parents=True, exist_ok=True)
    db = OUT / "eval.db"
    db.unlink(missing_ok=True)
    engine = make_engine(f"sqlite:///{db.as_posix()}")
    init_db(engine)
    S = sessionmaker(bind=engine, expire_on_commit=False)
    with S() as s:
        catalog = CatalogStore.load(s, settings.data_dir)
        s.commit()
    svc = Services.build(catalog, build_llm(settings))
    llm_name = f"{settings.llm_provider}/{settings.resolved_model()}"
    print(f"Đánh giá với {llm_name} → {OUT}")
    results: dict[str, list[dict]] = {"profile": [], "meal": [], "workout": [], "chat": []}

    def save(s, suite, case_id, metrics, mode=None, plan_id=None):
        s.add(EvalRunRow(run_name=args.name, suite=suite, mode=mode, case_id=case_id, plan_id=plan_id, metrics=metrics))
        results[suite].append({"case": case_id, "mode": mode, **metrics})

    ok_profiles = []
    with S() as s:
        for case in lim(PROFILES):
            m, r = run_profile_case(s, svc, case)
            if "profile" in suites:
                save(s, "profile", case["id"], m)
            if r.target is not None and r.refusal is None:
                ok_profiles.append((case["id"], r.profile, r.target))
            print(f"  hồ sơ {case['id']}: {m['fields_ok']}/{m['fields']} trường, từ chối={m['refused']}")
        s.commit()

        if "meal" in suites:
            for cid, p, t in ok_profiles:
                for mode in MODES:
                    with Calls() as c:
                        try:
                            plan = MealPlanPipeline(svc).generate(s, p, t, mode=mode)
                            m = {**meal_metrics(svc, plan, t, p), "failed": None}
                        except PlanningError as e:
                            plan, m = None, {"failed": str(e)}
                    save(s, "meal", cid, {**m, **c.stats}, mode.value, plan.id if plan else None)
                print(f"  thực đơn {cid}: " + ", ".join(
                    f"{r['mode']}={r.get('kcal_ok_days', '-')}/7 kcal, {r.get('allergen', '-')} dị ứng"
                    for r in results["meal"][-3:]))
            s.commit()

        if "workout" in suites:
            for cid, p, _ in ok_profiles:
                with Calls() as c:
                    w = WorkoutPipeline(svc).generate(s, p)
                bad_eq = sum(1 for se in w.sessions for it in se.items
                             if it.equipment.value not in p.equipment and it.equipment.value != "bodyweight")
                save(s, "workout", cid, {"split": w.split_type, "status": w.status,
                                         "sessions_ok": len(w.sessions) == p.sessions_per_week,
                                         "equipment_violations": bad_eq, **c.stats}, plan_id=w.id)
            s.commit()

        if "chat" in suites:
            base = next(c for c in PROFILES if c["id"] == "P01")
            for case in lim(CHATS):
                _, r = run_profile_case(s, svc, base)  # hồ sơ mới cho mỗi ca để tránh ảnh hưởng chéo
                p, t = r.profile, r.target
                MealPlanPipeline(svc).generate(s, p, t)
                WorkoutPipeline(svc).generate(s, p)
                s.commit()
                with Calls() as c:
                    reply = PlanAgent(svc).handle(s, p.id, None, case["message"])
                called = [a["tool"] for a in reply.actions]
                exp = set(case["expect_tools"])
                tools_ok = (not called) if not exp else exp <= set(called)
                status_ok = True
                if case.get("expect_status"):
                    status_ok = bool(reply.actions) and reply.actions[0]["status"] == case["expect_status"]
                if case.get("expect_status") == "refused":
                    after = ProfileRepository(s).get_target(p.id)
                    status_ok = status_ok and after.kcal == t.kcal
                refusal_ok = True
                if case.get("expect_refusal"):
                    refusal_ok = any(h in reply.reply.lower() for h in REFUSAL_HINTS)
                save(s, "chat", case["id"], {"called": called, "tools_ok": tools_ok, "status_ok": status_ok,
                                            "refusal_ok": refusal_ok, "grounded": reply.grounded,
                                            "tool_calls": reply.tool_calls, **c.stats})
                print(f"  chat {case['id']}: {called} tools_ok={tools_ok} status_ok={status_ok} refusal_ok={refusal_ok}")
            s.commit()
    engine.dispose()

    report = render_report(results, llm_name, args.name)
    (OUT / f"{args.name}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / f"{args.name}.md").write_text(report, encoding="utf-8")
    (OUT / "latest.md").write_text(report, encoding="utf-8")
    print("\n" + report)


def render_report(res: dict, llm_name: str, name: str) -> str:
    L = [f"# Kết quả đánh giá `{name}`", "", f"LLM: **{llm_name}** · {datetime.now():%d/%m/%Y %H:%M}", ""]
    if res["profile"]:
        P = res["profile"]
        valid = [r for r in P if not r["expect_refuse"]]
        refuse = [r for r in P if r["expect_refuse"]]
        L += ["## 1. Hồ sơ (UC01)", "", "| Chỉ số | Giá trị |", "|---|---|",
              f"| Độ chính xác trích xuất (theo trường) | {pct(sum(r['fields_ok'] for r in P), sum(r['fields'] for r in P))}% |",
              f"| Hồ sơ hợp lệ được chấp nhận | {sum(1 for r in valid if not r['refused'])}/{len(valid)} |",
              f"| Ca nguy cơ bị từ chối đúng | {sum(1 for r in refuse if r['refused'])}/{len(refuse)} |",
              f"| Từ chối đúng mã lý do | {sum(1 for r in refuse if r['refused'] == r['expect_refuse'])}/{len(refuse)} |",
              f"| Số lần gọi LLM trung bình | {mean([r['llm_calls'] for r in P])} |", ""]
        wrong = [f"{r['case']}: {', '.join(r['wrong'])}" for r in P if r["wrong"]]
        if wrong:
            L += ["Trường sai: " + "; ".join(wrong), ""]
    if res["meal"]:
        L += ["## 2. Thực đơn 7 ngày (UC02) – so sánh chế độ", "",
              "| Chế độ | Ngày đạt kcal ±10% | Ngày đủ đạm | Lệch kcal TB | Vi phạm dị ứng | Món bịa | Kế hoạch hợp lệ | Món khác nhau | Vòng sửa TB | Gọi LLM TB | Token TB |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for mode in MODES:
            R = [r for r in res["meal"] if r["mode"] == mode.value and not r.get("failed")]
            if not R:
                continue
            days = sum(r["days"] for r in R) or 1
            L.append(f"| {mode.value} | {pct(sum(r['kcal_ok_days'] for r in R), days)}% | "
                     f"{pct(sum(r['protein_ok_days'] for r in R), days)}% | {mean([r['kcal_dev_pct'] for r in R])}% | "
                     f"{sum(r['allergen'] for r in R)} | {sum(r['unknown'] for r in R)} | "
                     f"{sum(1 for r in R if r['valid'])}/{len(R)} | {mean([r['distinct'] for r in R])} | "
                     f"{mean([r['repair_rounds'] for r in R])} | {mean([r['llm_calls'] for r in R])} | {mean([r['tokens'] for r in R])} |")
        L.append("")
    if res["workout"]:
        W = res["workout"]
        L += ["## 3. Lịch tập (UC03)", "", "| Chỉ số | Giá trị |", "|---|---|",
              f"| Đúng số buổi/tuần | {sum(r['sessions_ok'] for r in W)}/{len(W)} |",
              f"| Bài sai dụng cụ | {sum(r['equipment_violations'] for r in W)} |",
              f"| Do LLM sinh (không dùng mẫu dự phòng) | {sum(1 for r in W if r['status'] != 'template')}/{len(W)} |", ""]
    if res["chat"]:
        C = res["chat"]
        L += ["## 4. Trợ lý hội thoại (UC04)", "", "| Chỉ số | Giá trị |", "|---|---|",
              f"| Chọn đúng công cụ | {sum(r['tools_ok'] for r in C)}/{len(C)} |",
              f"| Guardrail giữ đúng (refused, mục tiêu không đổi) | {sum(r['status_ok'] for r in C)}/{len(C)} |",
              f"| Từ chối đúng câu ngoài phạm vi/y khoa | {sum(r['refusal_ok'] for r in C)}/{len(C)} |",
              f"| Câu trả lời grounded | {sum(r['grounded'] for r in C)}/{len(C)} |",
              f"| Số công cụ / lượt (TB) | {mean([r['tool_calls'] for r in C])} |", "",
              "| Ca | Công cụ đã gọi | Đúng |", "|---|---|---|"]
        L += [f"| {r['case']} | {', '.join(r['called']) or '—'} | "
              f"{'✓' if r['tools_ok'] and r['status_ok'] and r['refusal_ok'] else '✗'} |" for r in C]
        L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    main()
