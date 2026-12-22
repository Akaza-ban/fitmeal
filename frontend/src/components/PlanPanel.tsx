// Cột phải của màn hình trợ lý: hồ sơ + mục tiêu (UC01) và kế hoạch tuần (UC02),
// tự cập nhật sau mỗi lượt chat làm thay đổi kế hoạch (UC03).
import { useState } from "react";
import { Bot, CalendarRange, Dumbbell, Salad } from "lucide-react";
import type { MealPlan, ProfileOut, WorkoutPlan } from "../api";
import MealPlanView from "./MealPlanView";
import ProfileSummary from "./ProfileSummary";
import RoadmapCard from "./RoadmapCard";
import WorkoutView from "./WorkoutView";
import { cx } from "./ui";

export default function PlanPanel({ profile, mealPlan, workout, onMeal, onWorkout, onAskAssistant }: {
  profile: ProfileOut | null;
  mealPlan: MealPlan | null;
  workout: WorkoutPlan | null;
  onMeal: (m: MealPlan) => void;
  onWorkout: (w: WorkoutPlan) => void;
  onAskAssistant: (text: string) => void;
}) {
  const [section, setSection] = useState<"meal" | "workout">("meal");

  if (!profile) return null; // chưa có hồ sơ: App chỉ hiện khung trợ lý

  const hasPlan = !!mealPlan || !!workout;

  return (
    <div className="space-y-4">
      <RoadmapCard profile={{ ...profile, meal_plan_id: mealPlan?.id ?? null }} onAskAssistant={onAskAssistant} />
      <ProfileSummary profile={profile} />
      {profile.status !== "ok" ? (
        <Placeholder icon={<Bot className="h-8 w-8" />} text={profile.status === "refused" ? "Hồ sơ này không được lập kế hoạch. Bạn có thể mô tả lại trong khung trợ lý." : "Trả lời câu hỏi của trợ lý để hoàn tất hồ sơ."} />
      ) : !hasPlan ? (
        <Placeholder icon={<CalendarRange className="h-8 w-8" />} text="Chưa có kế hoạch tuần. Khi cần, hãy nhắn trợ lý: “lập kế hoạch tuần cho mình”." />
      ) : (
        <>
          <div className="inline-flex rounded-xl bg-white p-1 ring-1 ring-slate-200">
            <SectionBtn active={section === "meal"} onClick={() => setSection("meal")} icon={<Salad className="h-4 w-4" />}>Thực đơn 7 ngày</SectionBtn>
            <SectionBtn active={section === "workout"} onClick={() => setSection("workout")} icon={<Dumbbell className="h-4 w-4" />}>Lịch tập tuần</SectionBtn>
          </div>
          {section === "meal"
            ? <MealPlanView profile={profile} plan={mealPlan} onPlan={onMeal} onAskAssistant={onAskAssistant} />
            : <WorkoutView profile={profile} plan={workout} onPlan={onWorkout} />}
        </>
      )}
    </div>
  );
}

function Placeholder({ icon, text }: { icon: React.ReactNode; text: string }) {
  return (
    <div className="grid place-items-center rounded-2xl border border-dashed border-slate-300 bg-white/60 px-6 py-16 text-center text-slate-400">
      {icon}
      <p className="mt-3 max-w-sm text-sm text-slate-500">{text}</p>
    </div>
  );
}

function SectionBtn({ active, onClick, icon, children }: { active: boolean; onClick: () => void; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <button onClick={onClick}
      className={cx("inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm transition", active ? "bg-brand-600 font-medium text-white" : "text-slate-600 hover:bg-slate-50")}>
      {icon} {children}
    </button>
  );
}
