// Bước 1 (bắt buộc): form hồ sơ → hệ thống tính mục tiêu và lộ trình.
// Bước 2: khung trợ lý hỏi – đáp (RAG) bên trái, lộ trình + hồ sơ + kế hoạch bên phải.
// Hệ thống chỉ chạy khi người dùng hỏi; kế hoạch tuần chỉ được lập khi người dùng yêu cầu.
import { useCallback, useEffect, useState } from "react";
import { RotateCcw } from "lucide-react";
import { api, type MealPlan, type ProfileOut, type WorkoutPlan } from "./api";
import AssistantChat, { LS_MSGS } from "./components/AssistantChat";
import PlanPanel from "./components/PlanPanel";
import LlmLogPanel from "./components/LlmLogPanel";
import OnboardingForm from "./components/OnboardingForm";

const LS_PROFILE = "fitmeal.profile_id";
const LS_CONV = "fitmeal.conversation_id";

export default function App() {
  const [profile, setProfile] = useState<ProfileOut | null>(null);
  const [mealPlan, setMealPlan] = useState<MealPlan | null>(null);
  const [workout, setWorkout] = useState<WorkoutPlan | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(localStorage.getItem(LS_CONV));
  const [prefill, setPrefill] = useState<{ text: string; n: number } | null>(null);
  const [session, setSession] = useState(0); // đổi key để khung chat khởi động lại khi bắt đầu hồ sơ mới
  const [loaded, setLoaded] = useState(false);
  const [llm, setLlm] = useState<{ provider: string; model: string } | null>(null);
  const [logOpen, setLogOpen] = useState(false);
  const [logTick, setLogTick] = useState(0);
  const bumpLog = useCallback(() => setLogTick((x) => x + 1), []);

  useEffect(() => {
    api.health().then((h) => setLlm(h.llm)).catch(() => setLlm(null));
    const id = Number(localStorage.getItem(LS_PROFILE));
    if (!id) {
      localStorage.removeItem(LS_MSGS);
      setLoaded(true);
      return;
    }
    api.getProfile(id).then(async (p) => {
      setProfile(p);
      if (p.meal_plan_id) setMealPlan(await api.getMealPlan(p.meal_plan_id));
      if (p.workout_plan_id) setWorkout(await api.getWorkoutPlan(p.workout_plan_id));
    }).catch(() => {
      // hồ sơ không còn trong CSDL (ví dụ vừa xóa app.db): bắt đầu lại sạch
      [LS_PROFILE, LS_CONV, LS_MSGS].forEach((k) => localStorage.removeItem(k));
      setConversationId(null);
    }).finally(() => setLoaded(true));
  }, []);

  const onProfile = (p: ProfileOut) => {
    setProfile(p);
    localStorage.setItem(LS_PROFILE, String(p.profile_id));
    bumpLog();
  };

  const refreshPlans = useCallback(async (mealId?: string | null, workoutId?: string | null) => {
    const m = mealId ?? null;
    const w = workoutId ?? null;
    if (m && m !== mealPlan?.id) setMealPlan(await api.getMealPlan(m));
    if (w && w !== workout?.id) setWorkout(await api.getWorkoutPlan(w));
    bumpLog();
  }, [mealPlan?.id, workout?.id, bumpLog]);

  // Hồ sơ đầy đủ là điều kiện để bắt đầu hỏi đáp
  const ready = profile?.status === "ok";

  const onOnboarded = (p: ProfileOut) => {
    [LS_CONV, LS_MSGS].forEach((k) => localStorage.removeItem(k));
    setConversationId(null);
    setMealPlan(null);
    setWorkout(null);
    onProfile(p);
    setSession((x) => x + 1);
  };

  const reset = () => {
    if (!confirm("Bắt đầu lại với hồ sơ mới? Kế hoạch hiện tại vẫn được lưu trong cơ sở dữ liệu.")) return;
    [LS_PROFILE, LS_CONV, LS_MSGS].forEach((k) => localStorage.removeItem(k));
    setProfile(null);
    setMealPlan(null);
    setWorkout(null);
    setConversationId(null);
    setSession((x) => x + 1);
  };

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-[1400px] items-center gap-3 px-4 py-2.5">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-brand-600 text-lg text-white">🥗</div>
          <div className="font-semibold leading-tight">FitMeal VN</div>
          <div className="ml-auto flex items-center gap-2">
            <button onClick={() => setLogOpen((x) => !x)} className="rounded-lg px-2 py-1 text-xs text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50" title="Nhật ký gọi LLM">
              LLM: {llm ? `${llm.provider} · ${llm.model}` : "mất kết nối"}
            </button>
            {profile && (
              <button onClick={reset} className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-slate-600 hover:bg-slate-100" title="Bắt đầu với hồ sơ mới">
                <RotateCcw className="h-3.5 w-3.5" /> Hồ sơ mới
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Chưa có hồ sơ đầy đủ: chỉ form hồ sơ. Có hồ sơ: chat trái, lộ trình + kế hoạch phải. */}
      {loaded && !ready ? (
        <main className="flex w-full flex-1 px-4 py-8">
          <OnboardingForm refused={profile?.status === "refused" ? profile : null} onDone={onOnboarded} />
        </main>
      ) : (
      <main className={profile
        ? "mx-auto grid w-full max-w-[1400px] flex-1 gap-5 px-4 py-5 lg:grid-cols-[minmax(360px,5fr)_7fr]"
        : "mx-auto flex w-full max-w-3xl flex-1 flex-col px-4 py-5"}>
        <div className={profile ? "h-[75vh] lg:sticky lg:top-[4.5rem] lg:h-[calc(100vh-6rem)]" : "h-[calc(100vh-8.5rem)] min-h-[480px]"}>
          {loaded && (
            <AssistantChat
              key={session}
              profile={profile}
              hasPlan={!!mealPlan || !!workout}
              mealPlanId={mealPlan?.id ?? null}
              workoutPlanId={workout?.id ?? null}
              conversationId={conversationId}
              setConversationId={(id) => { setConversationId(id); if (id) localStorage.setItem(LS_CONV, id); else localStorage.removeItem(LS_CONV); }}
              prefill={prefill}
              onProfile={(p) => { if (p.profile_id !== profile?.profile_id) { setMealPlan(null); setWorkout(null); } onProfile(p); }}
              onChanged={refreshPlans}
            />
          )}
        </div>
        {profile ? (
        <div className="min-w-0">
          <PlanPanel
            profile={profile}
            mealPlan={mealPlan}
            workout={workout}
            onMeal={(m) => { setMealPlan(m); bumpLog(); }}
            onWorkout={(w) => { setWorkout(w); bumpLog(); }}
            onAskAssistant={(text) => setPrefill((p) => ({ text, n: (p?.n ?? 0) + 1 }))}
          />
          <Disclaimer />
        </div>
        ) : <Disclaimer />}
      </main>
      )}

      <LlmLogPanel open={logOpen} onClose={() => setLogOpen(false)} tick={logTick} />
    </div>
  );
}

function Disclaimer() {
  return (
    <p className="mt-4 text-center text-xs text-slate-400">
      Không phải tư vấn y tế. Hệ thống dành cho người trưởng thành khỏe mạnh; số liệu dinh dưỡng là ước tính.
    </p>
  );
}
