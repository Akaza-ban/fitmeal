import { useState } from "react";
import { Clock, Dumbbell, RefreshCw, Repeat, Timer } from "lucide-react";
import { DAY_SHORT, DAY_VI, EQUIP_VI, MUSCLE_VI, SPLIT_VI, api, type ProfileOut, type WorkoutItem, type WorkoutPlan } from "../api";
import { Badge, Button, Card, Empty, ErrorBox, cx } from "./ui";
import { BETWEEN_EXERCISES_S, SECONDS_PER_REP, WARMUP_MIN, exerciseSeconds, fmtDuration, prescription, sessionMinutes, youtubeEmbed } from "../workout";
import { ExerciseMedia, VideoLink } from "./ExerciseMedia";

export default function WorkoutView({ profile, plan, onPlan }: {
  profile: ProfileOut; plan: WorkoutPlan | null; onPlan: (w: WorkoutPlan) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      onPlan(await api.createWorkoutPlan(profile.profile_id));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!plan) {
    return (
      <div className="space-y-4">
        <ErrorBox message={error} />
        <Empty icon={<Dumbbell className="h-10 w-10" />} title="Chưa có lịch tập">
          <Button className="mt-3" onClick={generate} loading={busy}>Lập lịch tập tuần</Button>
        </Empty>
      </div>
    );
  }

  const days = new Set(plan.sessions.map((s) => s.session_day));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-xl font-semibold">Lịch tập tuần</h2>
        <Badge tone="violet">{SPLIT_VI[plan.split_type] ?? plan.split_type}</Badge>
        {plan.status === "template" ? <Badge tone="amber">Lịch mẫu dự phòng</Badge> : <Badge tone="green">LLM chọn bài · đã kiểm tra</Badge>}
        <Button variant="secondary" className="ml-auto" onClick={generate} loading={busy}><RefreshCw className="h-4 w-4" /> Lập lại</Button>
      </div>
      <ErrorBox message={error} />
      {plan.issues.length > 0 && <p className="text-sm text-slate-500">{plan.issues.join(" ")}</p>}

      <div className="grid grid-cols-7 gap-2">
        {[1, 2, 3, 4, 5, 6, 7].map((d) => (
          <div key={d} className={cx("rounded-xl py-2 text-center text-sm", days.has(d) ? "bg-brand-600 text-white" : "bg-white text-slate-400 ring-1 ring-slate-200")}>
            <div className="font-medium">{DAY_SHORT[d]}</div>
            <div className="text-xs">{days.has(d) ? "Tập" : "Nghỉ"}</div>
          </div>
        ))}
      </div>

      <div className="space-y-5">
        {plan.sessions.map((s) => (
          <Card key={s.session_day}
            title={<span>{DAY_VI[s.session_day]} · <span className="font-normal text-slate-500">{s.focus}</span></span>}
            action={<span className="inline-flex items-center gap-1 text-xs text-slate-500"><Clock className="h-3.5 w-3.5" /> khoảng {sessionMinutes(s.items)} phút</span>}>
            <p className="mb-3 text-xs text-slate-500">
              Khởi động {WARMUP_MIN} phút trước khi tập · giữa hai bài nghỉ {fmtDuration(BETWEEN_EXERCISES_S)}.
            </p>
            <ol className="space-y-3">
              {s.items.map((it, i) => <ExerciseRow key={i} idx={i + 1} it={it} />)}
            </ol>
          </Card>
        ))}
      </div>
    </div>
  );
}

function ExerciseRow({ it, idx }: { it: WorkoutItem; idx: number }) {
  const [open, setOpen] = useState(false);
  const embed = youtubeEmbed(it.video_url);
  return (
    <li className="rounded-xl border border-slate-100 p-3">
      <div className="flex gap-3">
        <button onClick={() => setOpen((x) => !x)} className="relative h-24 w-24 shrink-0 overflow-hidden rounded-xl bg-slate-100" title="Xem chi tiết">
          <ExerciseMedia frames={framesOf(it)} alt={it.name_en} />
          <span className="absolute left-0 top-0 rounded-br-lg bg-slate-900/70 px-1.5 text-[11px] text-white">{idx}</span>
        </button>
        <div className="min-w-0 flex-1">
          <button onClick={() => setOpen((x) => !x)} className="text-left">
            <div className="font-medium text-slate-900">{it.name_vi}</div>
            <div className="text-xs text-slate-400">{it.name_en} · {EQUIP_VI[it.equipment] ?? it.equipment}</div>
          </button>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
            <span className="inline-flex items-center gap-1 rounded-lg bg-brand-50 px-2 py-1 font-semibold text-brand-700">
              <Repeat className="h-3.5 w-3.5" /> {prescription(it)}
            </span>
            <span className="inline-flex items-center gap-1 rounded-lg bg-amber-50 px-2 py-1 text-amber-800">
              <Timer className="h-3.5 w-3.5" /> nghỉ {fmtDuration(it.rest_s)} giữa các hiệp
            </span>
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-3 text-xs">
            <span className="text-slate-400">{it.primary_muscles.map((m) => MUSCLE_VI[m] ?? m).join(", ")}</span>
            <button onClick={() => setOpen((x) => !x)} className="text-brand-700 hover:underline">{open ? "Thu gọn" : "Cách tập"}</button>
            <VideoLink videoUrl={it.video_url} nameEn={it.name_en} />
          </div>
        </div>
      </div>
      {open && (
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          <div className="aspect-[4/3] overflow-hidden rounded-xl bg-slate-100">
            {embed
              ? <iframe src={embed} title={it.name_en} className="h-full w-full" allow="accelerometer; encrypted-media; picture-in-picture" allowFullScreen />
              : <ExerciseMedia frames={framesOf(it)} alt={it.name_en} big />}
          </div>
          <div className="text-sm">
            <div className="mb-1 font-medium text-slate-800">Cách tập</div>
            {it.instructions_vi.length > 0
              ? <ol className="list-decimal space-y-1 pl-5 text-slate-600">{it.instructions_vi.map((x) => <li key={x}>{x}</li>)}</ol>
              : <p className="text-slate-400">Chưa có hướng dẫn.</p>}
            <div className="mt-3 rounded-lg bg-slate-50 p-2 text-xs text-slate-600">
              Mỗi hiệp: {it.duration_s ? `giữ ${fmtDuration(it.duration_s)}` : `${it.reps ?? 10} lần, nhịp khoảng ${SECONDS_PER_REP} giây/lần`}.
              Làm {it.sets} hiệp, nghỉ {fmtDuration(it.rest_s)} sau mỗi hiệp (trừ hiệp cuối) · cả bài khoảng {fmtDuration(exerciseSeconds(it))}.
            </div>
          </div>
        </div>
      )}
    </li>
  );
}

function framesOf(it: WorkoutItem): string[] {
  return it.image_urls?.length ? it.image_urls : it.image_url ? [it.image_url] : [];
}
