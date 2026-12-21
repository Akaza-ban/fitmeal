"""Phần code của lịch tập: chọn kiểu chia buổi, lọc bài, kiểm tra, lịch mẫu dự phòng."""
from __future__ import annotations

from app.db.catalog import CatalogStore
from app.models.enums import LEVEL_RANK, Equipment
from app.models.schemas import Exercise, UserProfile, WorkoutPlanDraft

GROUPS: dict[str, set[str]] = {
    "legs": {"quadriceps", "glutes", "hamstrings", "calves"},
    "push": {"chest", "shoulders", "triceps"},
    "pull": {"lats", "middle back", "biceps"},
    "core": {"abdominals", "lower back"},
}

# kiểu chia -> danh sách (tiêu đề buổi, các nhóm cần phủ)
SPLITS: dict[str, list[tuple[str, list[str]]]] = {
    "full_body": [("Toàn thân", ["legs", "push", "pull", "core"])],
    "upper_lower": [("Thân trên", ["push", "pull"]), ("Thân dưới", ["legs", "core"])],
    "ppl": [("Đẩy (ngực, vai, tay sau)", ["push"]), ("Kéo (lưng, tay trước)", ["pull"]),
            ("Chân và bụng", ["legs", "core"])],
}

# Ngày tập trong tuần theo số buổi (cách nhau để có ngày nghỉ)
TRAINING_DAYS = {1: [1], 2: [1, 4], 3: [1, 3, 5], 4: [1, 2, 4, 5], 5: [1, 2, 3, 5, 6], 6: [1, 2, 3, 4, 5, 6], 7: [1, 2, 3, 4, 5, 6, 7]}


def groups_of(ex: Exercise) -> set[str]:
    return {g for g, muscles in GROUPS.items() if set(ex.primary_muscles) & muscles}


class SplitSelector:
    @staticmethod
    def select(sessions_per_week: int) -> str:
        if sessions_per_week <= 3:
            return "full_body"
        if sessions_per_week == 4:
            return "upper_lower"
        return "ppl"

    @staticmethod
    def schedule(sessions_per_week: int) -> list[tuple[int, str, list[str]]]:
        """Trả về [(ngày, tiêu đề, nhóm cơ)] cho cả tuần."""
        n = max(0, min(7, sessions_per_week))
        if n == 0:
            return []
        split = SPLITS[SplitSelector.select(n)]
        return [(day, split[i % len(split)][0], split[i % len(split)][1]) for i, day in enumerate(TRAINING_DAYS[n])]


class ExerciseFilter:
    def __init__(self, catalog: CatalogStore):
        self.catalog = catalog

    def filter(self, p: UserProfile) -> list[Exercise]:
        eq = set(p.equipment) | {Equipment.bodyweight}
        rank = LEVEL_RANK[p.level]
        return [e for e in self.catalog.all_exercises() if e.equipment in eq and LEVEL_RANK[e.level] <= rank]

    def substitutes(self, current: Exercise, p: UserProfile) -> list[Exercise]:
        cur_groups = set(current.primary_muscles)
        out = []
        for e in self.filter(p):
            if e.id == current.id:
                continue
            if not (set(e.primary_muscles) & cur_groups):
                continue
            if LEVEL_RANK[e.level] > LEVEL_RANK[current.level]:
                continue
            out.append(e)
        # ưu tiên bài trùng nhiều nhóm cơ hơn
        out.sort(key=lambda e: -len(set(e.primary_muscles) & cur_groups))
        return out


class WorkoutValidator:
    def __init__(self, catalog: CatalogStore):
        self.catalog = catalog

    def validate(self, draft: WorkoutPlanDraft, p: UserProfile, allowed: list[Exercise]) -> list[str]:
        issues: list[str] = []
        sched = SplitSelector.schedule(p.sessions_per_week)
        allowed_ids = {e.id for e in allowed}
        if len(draft.sessions) != len(sched):
            issues.append(f"Cần đúng {len(sched)} buổi tập, đang có {len(draft.sessions)}.")
        want_days = {d for d, _, _ in sched}
        got_days = {s.session_day for s in draft.sessions}
        if want_days != got_days:
            issues.append(f"Ngày tập phải là {sorted(want_days)}, đang là {sorted(got_days)}.")
        need = {d: groups for d, _, groups in sched}
        for s in draft.sessions:
            if not 4 <= len(s.exercises) <= 7:
                issues.append(f"Buổi ngày {s.session_day}: cần 4–7 bài, đang có {len(s.exercises)}.")
            covered: set[str] = set()
            for e in s.exercises:
                ex = self.catalog.exercise(e.exercise_id)
                if ex is None or e.exercise_id not in allowed_ids:
                    issues.append(f"Buổi ngày {s.session_day}: mã bài “{e.exercise_id}” không có trong danh sách cho phép.")
                    continue
                covered |= groups_of(ex)
                if not 2 <= e.sets <= 5:
                    issues.append(f"{ex.name_vi}: số hiệp {e.sets} ngoài khoảng 2–5.")
                if e.duration_s is None and (e.reps is None or not 5 <= e.reps <= 20):
                    issues.append(f"{ex.name_vi}: số lần {e.reps} ngoài khoảng 5–20.")
                if e.duration_s is not None and not 10 <= e.duration_s <= 120:
                    issues.append(f"{ex.name_vi}: thời gian {e.duration_s}s ngoài khoảng 10–120.")
            missing = set(need.get(s.session_day, [])) - covered
            if missing:
                issues.append(f"Buổi ngày {s.session_day}: chưa có bài cho nhóm {', '.join(sorted(missing))}.")
        return issues

    @staticmethod
    def template(p: UserProfile, allowed: list[Exercise]) -> WorkoutPlanDraft:
        """Lịch mẫu dựng bằng code khi LLM lỗi."""
        from app.models.schemas import WorkoutExerciseDraft, WorkoutSessionDraft

        sessions = []
        used_count: dict[str, int] = {}
        for day, focus, groups in SplitSelector.schedule(p.sessions_per_week):
            picks: list[Exercise] = []
            per_group = max(1, 5 // len(groups))
            for g in groups:
                pool = [e for e in allowed if g in groups_of(e) and e.category == "strength" and e not in picks]
                pool.sort(key=lambda e: (used_count.get(e.id, 0), e.equipment == "bodyweight", e.id))
                picks.extend(pool[:per_group])
            picks = picks[:6]
            while len(picks) < 4:
                extra = [e for e in allowed if e not in picks]
                if not extra:
                    break
                picks.append(extra[0])
            for e in picks:
                used_count[e.id] = used_count.get(e.id, 0) + 1
            sessions.append(WorkoutSessionDraft(session_day=day, focus=focus, exercises=[
                WorkoutExerciseDraft(exercise_id=e.id, sets=3,
                                     reps=None if e.id in ("Plank", "Side_Plank", "Wall_Sit") else 10,
                                     duration_s=30 if e.id in ("Plank", "Side_Plank", "Wall_Sit") else None,
                                     rest_s=60)
                for e in picks
            ]))
        return WorkoutPlanDraft(sessions=sessions)
