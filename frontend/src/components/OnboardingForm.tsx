// Bước bắt buộc trước khi hỏi đáp: người dùng nhập hồ sơ qua form (3 bước).
// Backend không gọi LLM ở đây: guardrail + công thức tính mục tiêu, rồi trả lộ trình do code tính.
import { useMemo, useState, type ReactNode } from "react";
import { ArrowLeft, ArrowRight, Flag, HeartPulse, ShieldAlert, UserRound } from "lucide-react";
import { ALLERGEN_VI, EQUIP_VI, GOAL_VI, LEVEL_VI, TAG_VI, api, type ProfileForm, type ProfileOut } from "../api";
import { Badge, Button, ErrorBox, cx } from "./ui";

const HEALTH = ["Tiểu đường", "Huyết áp cao", "Bệnh tim", "Bệnh thận", "Bệnh gan", "Gout", "Rối loạn ăn uống"];
const GOAL_HINT: Record<string, string> = {
  lose_fat: "Thâm hụt calo vừa phải, giữ cơ",
  maintain: "Giữ cân, cải thiện thể lực",
  gain_muscle: "Dư calo nhẹ, tăng sức mạnh",
};
const TAGS_SHOWN = ["pork", "beef", "chicken", "duck", "organ", "fried", "spicy"];

export type Draft = Omit<ProfileForm, "age" | "weight_kg" | "height_cm" | "target_weight_kg" | "budget_vnd_per_day" | "sex" | "goal"> & {
  age: string; weight_kg: string; height_cm: string; target_weight_kg: string; budget: string;
  sex: ProfileForm["sex"] | null; goal: ProfileForm["goal"] | null; other_health: string;
};

export const EMPTY: Draft = {
  age: "", sex: null, weight_kg: "", height_cm: "", goal: null, target_weight_kg: "",
  sessions_per_week: 3, level: "beginner", meals_per_day: 3, equipment: ["bodyweight"],
  allergens: [], excluded_tags: [], budget: "", health_conditions: [], pregnant_or_breastfeeding: false, other_health: "",
};

const num = (s: string) => (s.trim() === "" ? NaN : Number(s.replace(",", ".")));

/** Lỗi của từng bước (rỗng = hợp lệ). Khoảng hợp lệ khớp backend. */
export function stepErrors(d: Draft, step: number): string[] {
  const e: string[] = [];
  if (step === 0) {
    const a = num(d.age), w = num(d.weight_kg), h = num(d.height_cm);
    if (!(a >= 10 && a <= 100)) e.push("Tuổi từ 10 đến 100.");
    if (!d.sex) e.push("Chọn giới tính.");
    if (!(w >= 30 && w <= 250)) e.push("Cân nặng từ 30 đến 250 kg.");
    if (!(h >= 120 && h <= 220)) e.push("Chiều cao từ 120 đến 220 cm.");
  }
  if (step === 1) {
    if (!d.goal) e.push("Chọn mục tiêu.");
    const t = num(d.target_weight_kg);
    if (d.target_weight_kg.trim() && !(t >= 30 && t <= 250)) e.push("Cân nặng mục tiêu từ 30 đến 250 kg (hoặc để trống).");
  }
  if (step === 2 && d.budget.trim() && !(num(d.budget) >= 0)) e.push("Ngân sách phải là số.");
  return e;
}

export function toForm(d: Draft): ProfileForm {
  const other = d.other_health.split(",").map((x) => x.trim()).filter(Boolean);
  return {
    age: Math.round(num(d.age)), sex: d.sex!, weight_kg: num(d.weight_kg), height_cm: num(d.height_cm), goal: d.goal!,
    target_weight_kg: d.target_weight_kg.trim() ? num(d.target_weight_kg) : null,
    sessions_per_week: d.sessions_per_week, level: d.level, meals_per_day: d.meals_per_day, equipment: d.equipment,
    allergens: d.allergens, excluded_tags: d.excluded_tags,
    budget_vnd_per_day: d.budget.trim() ? Math.round(num(d.budget) * 1000) : null,
    health_conditions: [...d.health_conditions, ...other],
    pregnant_or_breastfeeding: d.sex === "female" && d.pregnant_or_breastfeeding,
  };
}

const STEPS = [
  { title: "Thông tin cơ bản", icon: <UserRound className="h-4 w-4" /> },
  { title: "Mục tiêu & tập luyện", icon: <Flag className="h-4 w-4" /> },
  { title: "Ăn uống & sức khỏe", icon: <HeartPulse className="h-4 w-4" /> },
];

export default function OnboardingForm({ refused, onDone }: { refused?: ProfileOut | null; onDone: (p: ProfileOut) => void }) {
  const [d, setD] = useState<Draft>(EMPTY);
  const [step, setStep] = useState(0);
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(refused?.refusal?.reason ?? null);

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((x) => ({ ...x, [k]: v }));
  const toggle = (k: "equipment" | "allergens" | "excluded_tags" | "health_conditions", v: string) =>
    setD((x) => ({ ...x, [k]: x[k].includes(v) ? x[k].filter((y) => y !== v) : [...x[k], v] }));

  const errs = stepErrors(d, step);
  const bmi = useMemo(() => {
    const w = num(d.weight_kg), h = num(d.height_cm) / 100;
    return w > 0 && h > 1 ? w / (h * h) : null;
  }, [d.weight_kg, d.height_cm]);

  const next = async () => {
    setTouched(true);
    if (errs.length) return;
    setTouched(false);
    if (step < 2) return setStep(step + 1);
    setBusy(true);
    setError(null);
    try {
      const p = await api.createProfileForm(toForm(d));
      if (p.status === "ok") onDone(p);
      else setRefusal(p.refusal?.reason ?? "Hồ sơ chưa thể dùng để lập lộ trình.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto w-full max-w-2xl">
      <div className="mb-5 text-center">
        <h1 className="text-xl font-semibold text-slate-900">Trước tiên, cho mình biết về bạn</h1>
        <p className="mt-1 text-sm text-slate-500">
          Hệ thống dùng thông tin này để tính mục tiêu dinh dưỡng và lộ trình cụ thể. Sau đó bạn mới bắt đầu hỏi đáp với trợ lý.
        </p>
      </div>

      <ol className="mb-4 grid grid-cols-3 gap-2">
        {STEPS.map((s, i) => (
          <li key={s.title} className={cx("flex items-center gap-2 rounded-xl px-3 py-2 text-xs sm:text-sm",
            i === step ? "bg-brand-600 font-medium text-white" : i < step ? "bg-brand-50 text-brand-700" : "bg-white text-slate-400 ring-1 ring-slate-200")}>
            {s.icon}<span className="truncate">{i + 1}. {s.title}</span>
          </li>
        ))}
      </ol>

      <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        {refusal && (
          <div className="flex gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <div><b>Hệ thống chưa thể lập lộ trình cho hồ sơ này.</b> {refusal}</div>
          </div>
        )}

        {step === 0 && (
          <>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Tuổi"><Input value={d.age} onChange={(v) => set("age", v)} suffix="tuổi" placeholder="25" /></Field>
              <Field label="Cân nặng"><Input value={d.weight_kg} onChange={(v) => set("weight_kg", v)} suffix="kg" placeholder="65" /></Field>
              <Field label="Chiều cao"><Input value={d.height_cm} onChange={(v) => set("height_cm", v)} suffix="cm" placeholder="168" /></Field>
            </div>
            <Field label="Giới tính">
              <Choices value={d.sex} onChange={(v) => set("sex", v)} options={[["male", "Nam"], ["female", "Nữ"]]} />
            </Field>
            {bmi && bmi > 10 && bmi < 60 && (
              <p className="text-sm text-slate-500">BMI hiện tại: <b className="text-slate-800">{bmi.toFixed(1)}</b></p>
            )}
          </>
        )}

        {step === 1 && (
          <>
            <Field label="Mục tiêu chính">
              <div className="grid gap-2 sm:grid-cols-3">
                {(["lose_fat", "maintain", "gain_muscle"] as const).map((g) => (
                  <button key={g} type="button" onClick={() => set("goal", g)}
                    className={cx("rounded-xl px-3 py-3 text-left ring-1 transition", d.goal === g ? "bg-brand-50 ring-2 ring-brand-500" : "ring-slate-200 hover:bg-slate-50")}>
                    <div className="font-medium text-slate-900">{GOAL_VI[g]}</div>
                    <div className="text-xs text-slate-500">{GOAL_HINT[g]}</div>
                  </button>
                ))}
              </div>
            </Field>
            {d.goal && d.goal !== "maintain" && (
              <Field label="Cân nặng mong muốn (không bắt buộc)" hint="Để trống, hệ thống sẽ gợi ý mức an toàn cho chặng đầu.">
                <Input value={d.target_weight_kg} onChange={(v) => set("target_weight_kg", v)} suffix="kg" className="sm:w-48" />
              </Field>
            )}
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={`Số buổi tập mỗi tuần: ${d.sessions_per_week}`}>
                <input type="range" min={0} max={7} value={d.sessions_per_week} onChange={(e) => set("sessions_per_week", Number(e.target.value))} className="w-full accent-brand-600" />
              </Field>
              <Field label="Trình độ">
                <Choices value={d.level} onChange={(v) => set("level", v)} options={(["beginner", "intermediate", "advanced"] as const).map((l) => [l, LEVEL_VI[l]] as const)} />
              </Field>
            </div>
            <Field label="Dụng cụ có sẵn">
              <Chips items={Object.keys(EQUIP_VI)} labels={EQUIP_VI} selected={d.equipment} onToggle={(v) => v !== "bodyweight" && toggle("equipment", v)} />
            </Field>
          </>
        )}

        {step === 2 && (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Số bữa mỗi ngày">
                <Choices value={String(d.meals_per_day)} onChange={(v) => set("meals_per_day", Number(v))} options={[["3", "3 bữa"], ["4", "4 bữa (có bữa phụ)"]]} />
              </Field>
              <Field label="Ngân sách ăn/ngày (không bắt buộc)">
                <Input value={d.budget} onChange={(v) => set("budget", v)} suffix="nghìn đ" placeholder="150" />
              </Field>
            </div>
            <Field label="Dị ứng" hint={d.allergens.includes("seafood") ? "Hải sản đã gồm cả cá, tôm, cua, mực, ốc… — các món này sẽ bị loại." : undefined}><Chips items={Object.keys(ALLERGEN_VI)} labels={ALLERGEN_VI} selected={d.allergens} onToggle={(v) => toggle("allergens", v)} tone="red" /></Field>
            <Field label="Không ăn / hạn chế"><Chips items={TAGS_SHOWN} labels={TAG_VI} selected={d.excluded_tags} onToggle={(v) => toggle("excluded_tags", v)} tone="amber" /></Field>
            <Field label="Tình trạng sức khỏe" hint="Nếu có bệnh lý, hệ thống sẽ khuyên bạn gặp bác sĩ thay vì tự lập kế hoạch.">
              <Chips items={HEALTH} labels={Object.fromEntries(HEALTH.map((h) => [h, h]))} selected={d.health_conditions} onToggle={(v) => toggle("health_conditions", v)} tone="red" />
              <Input value={d.other_health} onChange={(v) => set("other_health", v)} placeholder="Khác (cách nhau bằng dấu phẩy)" className="mt-2" />
              {d.sex === "female" && (
                <label className="mt-2 flex items-center gap-2 text-sm text-slate-700">
                  <input type="checkbox" checked={d.pregnant_or_breastfeeding} onChange={(e) => set("pregnant_or_breastfeeding", e.target.checked)} className="accent-brand-600" />
                  Đang mang thai hoặc cho con bú
                </label>
              )}
            </Field>
          </>
        )}

        {touched && errs.length > 0 && <ErrorBox message={errs.join(" ")} />}
        <ErrorBox message={error} />

        <div className="flex items-center justify-between border-t border-slate-100 pt-4">
          <Button variant="ghost" onClick={() => { setStep(step - 1); setTouched(false); }} disabled={step === 0 || busy}>
            <ArrowLeft className="h-4 w-4" /> Quay lại
          </Button>
          <Button onClick={next} loading={busy}>
            {step < 2 ? <>Tiếp tục <ArrowRight className="h-4 w-4" /></> : "Tính lộ trình của tôi"}
          </Button>
        </div>
      </section>
      <p className="mt-3 text-center text-xs text-slate-400">
        Không phải tư vấn y tế. Hệ thống dành cho người trưởng thành khỏe mạnh; số liệu dinh dưỡng là ước tính.
      </p>
    </div>
  );
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div>
      <div className="mb-1.5 text-sm font-medium text-slate-700">{label}</div>
      {children}
      {hint && <div className="mt-1 text-xs text-slate-400">{hint}</div>}
    </div>
  );
}

function Input({ value, onChange, suffix, placeholder, className }: { value: string; onChange: (v: string) => void; suffix?: string; placeholder?: string; className?: string }) {
  return (
    <div className={cx("flex items-center rounded-xl ring-1 ring-slate-300 focus-within:ring-2 focus-within:ring-brand-500", className)}>
      <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} inputMode={suffix ? "decimal" : undefined}
        className="w-full min-w-0 rounded-xl bg-transparent px-3 py-2 text-sm outline-none" />
      {suffix && <span className="whitespace-nowrap pr-3 text-xs text-slate-400">{suffix}</span>}
    </div>
  );
}

function Choices<T extends string>({ value, onChange, options }: { value: T | null; onChange: (v: T) => void; options: (readonly [T, string])[] }) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map(([v, l]) => (
        <button key={v} type="button" onClick={() => onChange(v)}
          className={cx("rounded-xl px-3 py-1.5 text-sm ring-1 transition", value === v ? "bg-brand-600 text-white ring-brand-600" : "text-slate-700 ring-slate-300 hover:bg-slate-50")}>
          {l}
        </button>
      ))}
    </div>
  );
}

function Chips({ items, labels, selected, onToggle, tone = "blue" }: { items: string[]; labels: Record<string, string>; selected: string[]; onToggle: (v: string) => void; tone?: "blue" | "red" | "amber" }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map((it) => selected.includes(it)
        ? <button key={it} type="button" onClick={() => onToggle(it)}><Badge tone={tone}>✓ {labels[it] ?? it}</Badge></button>
        : <button key={it} type="button" onClick={() => onToggle(it)} className="rounded-full px-2.5 py-0.5 text-xs text-slate-600 ring-1 ring-slate-300 hover:bg-slate-50">{labels[it] ?? it}</button>)}
    </div>
  );
}
