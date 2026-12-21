"""WorkoutPipeline (UC03) và ExerciseSubstituter (UC05, công cụ replace_exercise)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.text import norm
from app.core.workout import SplitSelector, groups_of
from app.db.repos import PlanRepository
from app.models.schemas import (
    ExerciseAction,
    Exercise,
    UserProfile,
    WorkoutItem,
    WorkoutPlan,
    WorkoutPlanDraft,
    WorkoutSession,
)
from app.pipeline.services import Services


def exercise_table(exs: list[Exercise]) -> str:
    return "\n".join(
        f"{e.id} | {e.name_vi} | {', '.join(e.primary_muscles)} | {e.equipment.value} | {e.level.value}"
        for e in sorted(exs, key=lambda e: e.id)
    )


class WorkoutPipeline:
    def __init__(self, svc: Services):
        self.svc = svc

    def _build(self, draft: WorkoutPlanDraft, p: UserProfile, split: str, status: str, issues: list[str]) -> WorkoutPlan:
        sessions = []
        for sd in sorted(draft.sessions, key=lambda x: x.session_day):
            items = []
            for e in sd.exercises:
                ex = self.svc.catalog.exercise(e.exercise_id)
                if ex is None:
                    continue
                items.append(WorkoutItem(
                    exercise_id=ex.id, name_vi=ex.name_vi, name_en=ex.name_en, primary_muscles=ex.primary_muscles,
                    equipment=ex.equipment, instructions_vi=ex.instructions_vi, image_url=ex.image_url,
                    image_urls=ex.image_urls, video_url=ex.video_url, sets=e.sets, reps=e.reps if e.duration_s is None else None, duration_s=e.duration_s,
                    rest_s=e.rest_s,
                ))
            sessions.append(WorkoutSession(session_day=sd.session_day, focus=sd.focus, items=items))
        return WorkoutPlan(profile_id=p.id, split_type=split, status=status, sessions=sessions, issues=issues)

    def generate(self, s: Session, p: UserProfile, note: str | None = None) -> WorkoutPlan:
        svc = self.svc
        sched = SplitSelector.schedule(p.sessions_per_week)
        if not sched:
            plan = WorkoutPlan(profile_id=p.id, split_type="rest", status="valid", sessions=[], issues=[
                "Bạn chọn 0 buổi tập/tuần. Hãy đi bộ nhẹ 30 phút mỗi ngày; khi sẵn sàng, cho mình biết số buổi để lập lịch."])
            if p.id:
                PlanRepository(s, svc.catalog).save_workout_plan(plan)
            return plan
        split = SplitSelector.select(p.sessions_per_week)
        allowed = svc.exercise_filter.filter(p)
        note_block = f"\nGhi chú của người dùng (dữ liệu): <note>{note}</note>\n" if note else ""
        system, user = svc.prompts.render(
            "workout_plan", level=p.level.value, note_block=note_block,
            schedule="\n".join(f"{d} | {f} | {', '.join(g)}" for d, f, g in sched),
            table=exercise_table(allowed),
        )
        ctx = {"schedule": sched, "exercises": [e.model_dump(mode="json") for e in allowed], "level": p.level.value}
        status = "valid"
        issues: list[str] = []
        try:
            draft = svc.llm.structured("workout_plan", system, user, WorkoutPlanDraft, context=ctx, temperature=0.5)
            issues = svc.workout_validator.validate(draft, p, allowed)
            if issues:
                user2 = user + "\n\nLịch trước có lỗi, hãy sửa:\n" + "\n".join(f"- {i}" for i in issues)
                draft = svc.llm.structured("workout_plan", system, user2, WorkoutPlanDraft, context=ctx,
                                           temperature=0.3)
                issues = svc.workout_validator.validate(draft, p, allowed)
        except Exception as e:  # LLM lỗi -> dùng lịch mẫu
            issues = [f"LLM lỗi: {type(e).__name__}"]
            draft = None
        if issues or draft is None:
            draft = svc.workout_validator.template(p, allowed)
            status = "template"
            issues = ["Dùng lịch mẫu dựng sẵn vì lịch do LLM sinh chưa đạt yêu cầu."]
        plan = self._build(draft, p, split, status, issues)
        if p.id:
            PlanRepository(s, svc.catalog).save_workout_plan(plan)
        return plan


class ExerciseSubstituter:
    def __init__(self, svc: Services):
        self.svc = svc

    def decide(self, p: UserProfile, exercise_id: str, utterance: str, current_reps: int | None) -> tuple[ExerciseAction, str]:
        """Trả về (hành động đã kiểm tra, handled_by)."""
        svc = self.svc
        cur = svc.catalog.exercise(exercise_id)
        if cur is None:
            return ExerciseAction(action="none", reason="Không tìm thấy bài hiện tại."), "fallback"
        cands = svc.exercise_filter.substitutes(cur, p)[:12]
        cand_ids = {c.id for c in cands}
        reps = current_reps or 10
        system, user = svc.prompts.render(
            "replace_exercise", utterance=utterance, current_name=cur.name_vi, current_reps=reps,
            table=exercise_table(cands) or "(không có bài thay thế)",
        )
        ctx = {"utterance": utterance, "current": {"id": cur.id, "name_vi": cur.name_vi, "reps": reps},
               "candidates": [c.model_dump(mode="json") for c in cands]}
        try:
            act = svc.llm.structured("replace_exercise", system, user, ExerciseAction, context=ctx, temperature=0.3)
        except Exception:
            act = None
        if act is not None:
            if act.action == "substitute" and act.exercise_id in cand_ids:
                return act, "llm"
            if act.action == "reduce_reps" and act.reps:
                act.reps = max(5, min(reps, act.reps))
                return act, "llm"
            if act.action == "none":
                return act, "llm"
        # dự phòng bằng code
        if cands:
            c = cands[0]
            return ExerciseAction(action="substitute", exercise_id=c.id,
                               reason=f"Bài cùng nhóm cơ, hợp dụng cụ và trình độ: {c.name_vi}."), "fallback"
        new_reps = max(5, round(reps * 0.7))
        return ExerciseAction(action="reduce_reps", reps=new_reps, reason=f"Không có bài thay thế phù hợp nên giảm còn {new_reps} lần mỗi hiệp."), "fallback"

    def replace_in_plan(self, s: Session, p: UserProfile, plan_id: str, session_day: int, exercise_id: str,
                        request: str) -> tuple[WorkoutPlan | None, str]:
        repo = PlanRepository(s, self.svc.catalog)
        plan = repo.load_workout_plan(plan_id)
        if plan is None:
            return None, "Chưa có lịch tập."
        sess = next((x for x in plan.sessions if x.session_day == session_day), None)
        if sess is None:
            days = ", ".join(str(x.session_day) for x in plan.sessions)
            return None, f"Không có buổi tập ngày {session_day}. Các ngày tập: {days}."
        item = next((i for i in sess.items if i.exercise_id == exercise_id), None)
        if item is None:
            # cho phép tìm theo tên trong yêu cầu
            r = norm(request)
            item = next((i for i in sess.items if norm(i.name_vi) in r or norm(i.name_en) in r), None)
        if item is None:
            names = "; ".join(f"{i.exercise_id} ({i.name_vi})" for i in sess.items)
            return None, f"Không thấy bài “{exercise_id}” trong buổi ngày {session_day}. Các bài: {names}."
        act, _ = self.decide(p, item.exercise_id, request, item.reps)
        if act.action == "substitute" and act.exercise_id:
            ex = self.svc.catalog.exercise(act.exercise_id)
            if any(i.exercise_id == ex.id for i in sess.items):
                pass
            new_item = WorkoutItem(
                exercise_id=ex.id, name_vi=ex.name_vi, name_en=ex.name_en, primary_muscles=ex.primary_muscles,
                equipment=ex.equipment, instructions_vi=ex.instructions_vi, image_url=ex.image_url,
                image_urls=ex.image_urls, video_url=ex.video_url, sets=item.sets, reps=item.reps, duration_s=item.duration_s, rest_s=item.rest_s,
            )
            sess.items = [new_item if i is item else i for i in sess.items]
            msg = f"Đã thay “{item.name_vi}” bằng “{ex.name_vi}” trong buổi ngày {session_day}. {act.reason}".strip()
        elif act.action == "reduce_reps" and act.reps:
            item.reps = act.reps
            msg = f"Đã giảm “{item.name_vi}” còn {act.reps} lần mỗi hiệp."
        else:
            return None, "Không có thay đổi nào cho bài tập."
        plan.id = None
        new = repo.save_workout_plan(plan)
        return new, msg


__all__ = ["WorkoutPipeline", "ExerciseSubstituter", "groups_of"]
