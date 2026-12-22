import { useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, MessageSquareText, RefreshCw, Salad, ShieldCheck, Wrench } from "lucide-react";
import { DAY_SHORT, DAY_VI, MEAL_VI, api, bandLabel, fmt, kcalBand, proteinBand, type MealPlan, type ProfileOut } from "../api";
import { Badge, Button, Card, Empty, ErrorBox, Stat, TargetBar, cx } from "./ui";
import { MacroBars } from "./ProfileSummary";

export default function MealPlanView({ profile, plan, onPlan, onAskAssistant }: {
  profile: ProfileOut; plan: MealPlan | null; onPlan: (m: MealPlan) => void; onAskAssistant: (text: string) => void;
}) {
  const [day, setDay] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const target = plan?.target ?? profile.target;

  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      onPlan(await api.createMealPlan(profile.profile_id, note || undefined));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const errorsByDay = useMemo(() => {
    const m = new Map<number, number>();
    plan?.report?.violations.forEach((v) => v.severity === "error" && v.day && m.set(v.day, (m.get(v.day) ?? 0) + 1));
    return m;
  }, [plan]);

  if (!plan || !target) {
    return (
      <div className="space-y-4">
        <ErrorBox message={error} />
        <Empty icon={<Salad className="h-10 w-10" />} title="Chưa có thực đơn">
          <Button className="mt-3" onClick={generate} loading={busy}>Lập thực đơn 7 ngày</Button>
        </Empty>
      </div>
    );
  }

  const d = plan.days.find((x) => x.day === day) ?? plan.days[0];
  const dayViolations = plan.report?.violations.filter((v) => v.day === d.day) ?? [];
  const weekWarnings = plan.report?.violations.filter((v) => v.day === null) ?? [];
  const avg = plan.days.reduce((s, x) => s + x.totals.kcal, 0) / plan.days.length;
  const band = kcalBand(target);
  const inRange = plan.days.filter((x) => x.totals.kcal >= band[0] && x.totals.kcal <= band[1]).length;

  const askSwap = (meal: string) => {
    onAskAssistant(`Đổi ${MEAL_VI[meal as keyof typeof MEAL_VI].toLowerCase()} ${DAY_VI[d.day]} sang món khác nhẹ bụng hơn`);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-xl font-semibold">Thực đơn 7 ngày</h2>
        <PlanStatus plan={plan} />
        <span className="text-xs text-slate-400">phiên bản {plan.version}{plan.parent_plan_id ? " · đã chỉnh qua trợ lý" : ""}</span>
        <div className="ml-auto flex items-center gap-2">
          <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} placeholder="Ghi chú (tùy chọn): ít đồ chiên…"
            className="w-56 rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-brand-500" />
          <Button variant="secondary" onClick={generate} loading={busy}><RefreshCw className="h-4 w-4" /> Lập lại</Button>
        </div>
      </div>
      <ErrorBox message={error} />

      <div className="grid gap-3 sm:grid-cols-4">
        <Stat label={`Ngày đạt biên kcal (${bandLabel(target)})`} value={`${inRange}/7`} sub={`mục tiêu ${fmt(target.kcal)} kcal`} />
        <Stat label="Trung bình / ngày" value={`${fmt(avg)} kcal`} />
        <Stat label="Số món khác nhau" value={plan.distinct_dishes} sub="mục tiêu ≥ 15" />
        <Stat label="Vòng LLM tự sửa" value={plan.report?.repair_rounds ?? 0} sub={plan.report?.fallback_scaled ? "có chỉnh khẩu phần bằng code" : "không cần chỉnh khẩu phần"} />
      </div>

      <Card title={`Tổng kcal từng ngày (vùng xanh = ${bandLabel(target)} mục tiêu)`}>
        <WeekChart days={plan.days.map((x) => ({ day: x.day, kcal: x.totals.kcal, errors: errorsByDay.get(x.day) ?? 0 }))} target={target.kcal} band={band} selected={d.day} onSelect={setDay} />
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <div className="flex gap-1 overflow-x-auto">
            {plan.days.map((x) => (
              <button key={x.day} onClick={() => setDay(x.day)}
                className={cx("flex min-w-16 flex-col items-center rounded-xl px-3 py-2 text-sm", x.day === d.day ? "bg-brand-600 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50")}>
                <span className="font-medium">{DAY_SHORT[x.day]}</span>
                <span className={cx("text-xs", x.day === d.day ? "text-brand-100" : "text-slate-400")}>{fmt(x.totals.kcal)}</span>
              </button>
            ))}
          </div>
          {d.meals.map((m) => (
            <Card key={m.meal} title={<span>{MEAL_VI[m.meal]} <span className="ml-2 font-normal text-slate-400">{fmt(m.totals.kcal)} kcal</span></span>}
              action={<button onClick={() => askSwap(m.meal)} className="inline-flex items-center gap-1 text-xs text-brand-700 hover:underline"><MessageSquareText className="h-3.5 w-3.5" /> Nhờ trợ lý đổi bữa này</button>}>
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-slate-400">
                    <th className="pb-2 font-normal">Món</th>
                    <th className="pb-2 text-right font-normal">Khẩu phần</th>
                    <th className="pb-2 text-right font-normal">kcal</th>
                    <th className="pb-2 text-right font-normal">Đạm</th>
                    <th className="hidden pb-2 text-right font-normal sm:table-cell">Tinh bột</th>
                    <th className="hidden pb-2 text-right font-normal sm:table-cell">Béo</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {m.items.map((i, idx) => (
                    <tr key={idx}>
                      <td className="py-2">{i.name}</td>
                      <td className="py-2 text-right text-slate-600">×{i.servings}</td>
                      <td className="py-2 text-right font-medium">{fmt(i.kcal)}</td>
                      <td className="py-2 text-right text-slate-600">{fmt(i.protein_g)} g</td>
                      <td className="hidden py-2 text-right text-slate-600 sm:table-cell">{fmt(i.carb_g)} g</td>
                      <td className="hidden py-2 text-right text-slate-600 sm:table-cell">{fmt(i.fat_g)} g</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          ))}
        </div>

        <div className="space-y-4">
          <Card title={`Tổng ${DAY_VI[d.day]}`}>
            <div className="space-y-3 text-sm">
              <Row label="Năng lượng" value={`${fmt(d.totals.kcal)} / ${fmt(target.kcal)} kcal`}><TargetBar value={d.totals.kcal} target={target.kcal} band={band} unit=" kcal" /></Row>
              <Row label="Đạm" value={`${fmt(d.totals.protein_g)} / ${fmt(target.protein_g)} g`}><TargetBar value={d.totals.protein_g} target={target.protein_g} band={proteinBand(target)} unit=" g" /></Row>
              <MacroBars p={d.totals.protein_g} c={d.totals.carb_g} f={d.totals.fat_g} />
              {d.totals.price_vnd > 0 && <p className="text-xs text-slate-500">Chi phí ước tính: {fmt(d.totals.price_vnd)} đ</p>}
            </div>
          </Card>
          <Card title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-brand-600" /> Kết quả kiểm tra</span>}>
            {dayViolations.length + weekWarnings.length === 0 ? (
              <p className="flex items-center gap-2 text-sm text-emerald-700"><CheckCircle2 className="h-4 w-4" /> Ngày này đạt mọi ràng buộc.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {[...dayViolations, ...weekWarnings].map((v, i) => (
                  <li key={i} className={cx("flex gap-2 rounded-lg px-3 py-2", v.severity === "error" ? "bg-rose-50 text-rose-800" : "bg-amber-50 text-amber-800")}>
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /><span><b className="font-mono text-xs">{v.code}</b> {v.message}</span>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-3 text-xs text-slate-400">LLM chỉ chọn mã món và số khẩu phần; mọi con số do hệ thống tính từ cơ sở dữ liệu.</p>
          </Card>
        </div>
      </div>
    </div>
  );
}

function Row({ label, value, children }: { label: string; value: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs"><span className="text-slate-500">{label}</span><span className="font-medium">{value}</span></div>
      {children}
    </div>
  );
}

export function PlanStatus({ plan }: { plan: MealPlan }) {
  if (plan.status === "valid") return <Badge tone="green"><CheckCircle2 className="h-3 w-3" /> Đạt kiểm tra</Badge>;
  if (plan.status === "scaled") return <Badge tone="blue"><Wrench className="h-3 w-3" /> Đạt sau khi chỉnh khẩu phần</Badge>;
  return <Badge tone="red"><AlertTriangle className="h-3 w-3" /> Còn lỗi</Badge>;
}

function WeekChart({ days, target, band, selected, onSelect }: { days: { day: number; kcal: number; errors: number }[]; target: number; band: [number, number]; selected: number; onSelect: (d: number) => void }) {
  const max = Math.max(target * 1.3, ...days.map((d) => d.kcal));
  const H = 140;
  const y = (v: number) => H - (v / max) * H;
  return (
    <div className="relative" style={{ height: H + 24 }}>
      <div className="absolute inset-x-0 rounded bg-emerald-50" style={{ top: y(band[1]), height: y(band[0]) - y(band[1]) }} />
      <div className="absolute inset-x-0 border-t border-dashed border-emerald-400" style={{ top: y(target) }}>
        <span className="absolute -top-4 right-0 text-[10px] text-emerald-700">{fmt(target)} kcal</span>
      </div>
      <div className="absolute inset-x-0 bottom-6 top-0 flex items-end justify-around gap-3 px-2">
        {days.map((d) => {
          const ok = d.kcal >= band[0] && d.kcal <= band[1];
          return (
            <button key={d.day} onClick={() => onSelect(d.day)} className="group relative flex h-full w-full max-w-12 flex-col justify-end">
              <span className="mb-1 text-center text-[10px] text-slate-500">{fmt(d.kcal)}</span>
              <div className={cx("w-full rounded-t-md transition", ok ? "bg-emerald-500" : "bg-amber-500", selected === d.day ? "opacity-100 ring-2 ring-brand-700" : "opacity-70 group-hover:opacity-100")}
                style={{ height: `${(d.kcal / max) * 100}%` }} />
            </button>
          );
        })}
      </div>
      <div className="absolute inset-x-0 bottom-0 flex justify-around px-2 text-xs text-slate-500">
        {days.map((d) => <span key={d.day} className="w-full max-w-12 text-center">{DAY_SHORT[d.day]}</span>)}
      </div>
    </div>
  );
}
