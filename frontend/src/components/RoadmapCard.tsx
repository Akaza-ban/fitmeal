// Lộ trình đạt mục tiêu (code tính từ hồ sơ, không LLM): mục tiêu, thời gian, các giai đoạn, cân nặng dự kiến.
import { useState } from "react";
import { CalendarCheck, ChevronDown, Droplets, Dumbbell, Flame, Route, Target, TrendingDown, TrendingUp } from "lucide-react";
import { GOAL_VI, fmt, type ProfileOut, type Roadmap } from "../api";
import { Badge, cx } from "./ui";

const BMI_TONE: Record<string, "green" | "amber" | "red" | "blue"> = { "Bình thường": "green", "Thừa cân": "amber", "Béo phì": "red", "Thiếu cân": "blue" };

/** Vùng cân nặng khỏe mạnh có lọt vào khung biểu đồ không (cùng cách tính trục y với WeightChart). */
function yRange(r: Roadmap): [number, number] {
  const ws = r.checkpoints.map((p) => p.weight_kg);
  let lo = Math.min(...ws, r.target_weight_kg) - 1.5;
  let hi = Math.max(...ws, r.target_weight_kg) + 1.5;
  if (hi - lo < 4) { const m = (hi + lo) / 2; lo = m - 2; hi = m + 2; }
  return [lo, hi];
}
const bandVisible = (r: Roadmap) => { const [lo, hi] = yRange(r); return r.healthy_weight_max_kg > lo && r.healthy_weight_min_kg < hi; };

export const fmtDate = (iso: string) => {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
};

export default function RoadmapCard({ profile, onAskAssistant }: { profile: ProfileOut; onAskAssistant?: (text: string) => void }) {
  const r = profile.roadmap;
  const [open, setOpen] = useState(true);
  if (!r || !profile.profile.goal) return null;
  const goal = profile.profile.goal;
  const delta = r.target_weight_kg - r.start_weight_kg;
  const kg = (x: number) => x.toLocaleString("vi-VN", { maximumFractionDigits: 1 });

  return (
    <section className="rounded-2xl border border-brand-100 bg-white shadow-sm">
      <button onClick={() => setOpen((x) => !x)} className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3 text-left">
        <span className="flex items-center gap-2 text-sm font-semibold text-slate-800"><Route className="h-4 w-4 text-brand-600" /> Lộ trình của bạn</span>
        <span className="text-sm text-slate-600">
          {GOAL_VI[goal]}: <b>{kg(r.start_weight_kg)} → {kg(r.target_weight_kg)} kg</b> trong <b>{r.weeks} tuần</b> (đến {fmtDate(r.target_date)})
        </span>
        <ChevronDown className={cx("ml-auto h-4 w-4 text-slate-400 transition", open && "rotate-180")} />
      </button>

      {open && (
        <div className="space-y-5 border-t border-slate-100 px-5 py-4">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Tile icon={<Target className="h-4 w-4" />} label="Cân nặng mục tiêu" value={`${kg(r.target_weight_kg)} kg`}
              sub={r.target_from_user ? "do bạn đặt" : "hệ thống gợi ý"} />
            <Tile icon={delta < 0 ? <TrendingDown className="h-4 w-4" /> : <TrendingUp className="h-4 w-4" />} label="Tốc độ"
              value={r.rate_kg_per_week === 0 ? "giữ ổn định" : `${r.rate_kg_per_week > 0 ? "+" : "−"}${Math.abs(r.rate_kg_per_week).toLocaleString("vi-VN", { maximumFractionDigits: 2 })} kg/tuần`}
              sub={delta === 0 ? "±1 kg" : `${delta > 0 ? "+" : "−"}${kg(Math.abs(delta))} kg tổng`} />
            <Tile icon={<CalendarCheck className="h-4 w-4" />} label="Dự kiến hoàn thành" value={fmtDate(r.target_date)} sub={`${r.weeks} tuần`} />
            <Tile icon={null} label="BMI hiện tại" value={r.bmi.toLocaleString("vi-VN")}
              sub={<Badge tone={BMI_TONE[r.bmi_category] ?? "slate"}>{r.bmi_category}</Badge>} />
          </div>

          <div>
            <div className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-400">Cân nặng dự kiến theo tuần</div>
            <WeightChart r={r} />
            <p className="mt-1 text-xs text-slate-400">
              {bandVisible(r) ? "Vùng xanh nhạt: cân nặng" : "Cân nặng"} khỏe mạnh theo chiều cao của bạn ({kg(r.healthy_weight_min_kg)}–{kg(r.healthy_weight_max_kg)} kg, BMI 18,5–22,9).
            </p>
          </div>

          <div>
            <div className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-400">Mỗi ngày cần làm</div>
            <div className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
              <Daily icon={<Flame className="h-4 w-4 text-orange-500" />} v={`${fmt(r.daily_kcal)} kcal`} />
              <Daily icon={<span className="text-xs font-bold text-rose-500">Đ</span>} v={`${fmt(r.daily_protein_g)} g đạm`} />
              <Daily icon={<Dumbbell className="h-4 w-4 text-sky-600" />} v={`${r.sessions_per_week} buổi tập/tuần`} />
              <Daily icon={<Droplets className="h-4 w-4 text-cyan-500" />} v={`${r.water_l.toLocaleString("vi-VN")} lít nước`} />
            </div>
          </div>

          <ol className="relative space-y-3 border-l-2 border-brand-100 pl-5">
            {r.phases.map((ph, i) => (
              <li key={ph.name} className="relative">
                <span className={cx("absolute -left-[27px] top-1 grid h-4 w-4 place-items-center rounded-full ring-4 ring-white", i === 0 ? "bg-brand-600" : "bg-brand-100")} />
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="font-medium text-slate-900">{ph.name}</span>
                  <span className="text-xs text-slate-500">
                    tuần {ph.week_from}{ph.week_to > ph.week_from ? `–${ph.week_to}` : ""} · cuối giai đoạn ≈ {kg(ph.weight_end_kg)} kg
                  </span>
                </div>
                <ul className="mt-1 space-y-0.5 text-sm text-slate-600">
                  <li>🥗 {ph.focus_nutrition}</li>
                  <li>🏋️ {ph.focus_training}</li>
                </ul>
              </li>
            ))}
          </ol>

          {r.notes.length > 0 && <ul className="space-y-1 text-xs text-slate-500">{r.notes.map((n) => <li key={n}>• {n}</li>)}</ul>}

          {onAskAssistant && !profile.meal_plan_id && (
            <button onClick={() => onAskAssistant("Lập kế hoạch tuần cho mình")}
              className="w-full rounded-xl bg-brand-50 px-4 py-2.5 text-sm font-medium text-brand-700 hover:bg-brand-100">
              Bắt đầu tuần 1: nhờ trợ lý lập thực đơn và lịch tập
            </button>
          )}
        </div>
      )}
    </section>
  );
}

function Tile({ icon, label, value, sub }: { icon: React.ReactNode; label: string; value: string; sub?: React.ReactNode }) {
  return (
    <div className="rounded-xl bg-slate-50 px-3 py-2.5">
      <div className="flex items-center gap-1.5 text-xs text-slate-500">{icon}{label}</div>
      <div className="mt-0.5 font-semibold text-slate-900">{value}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
    </div>
  );
}

function Daily({ icon, v }: { icon: React.ReactNode; v: string }) {
  return <div className="flex items-center gap-2 rounded-xl px-3 py-2 ring-1 ring-slate-200">{icon}<span className="font-medium text-slate-800">{v}</span></div>;
}

/** Đường cân nặng dự kiến (một chuỗi): vùng cân nặng khỏe mạnh làm nền, di chuột để xem từng mốc. */
function WeightChart({ r }: { r: Roadmap }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 560, H = 160, L = 36, R = 16, T = 12, B = 24;
  const pts = r.checkpoints;
  const [lo, hi] = yRange(r);
  const maxWeek = Math.max(r.weeks, 1);
  const x = (wk: number) => L + (wk / maxWeek) * (W - L - R);
  const y = (kg: number) => T + ((hi - kg) / (hi - lo)) * (H - T - B);
  const clampY = (kg: number) => y(Math.min(hi, Math.max(lo, kg)));
  const bandTop = clampY(r.healthy_weight_max_kg), bandBot = clampY(r.healthy_weight_min_kg);
  const path = pts.map((p, i) => `${i ? "L" : "M"}${x(p.week).toFixed(1)},${y(p.weight_kg).toFixed(1)}`).join(" ");
  const ticks = [lo + 1.5, (lo + hi) / 2, hi - 1.5].map((v) => Math.round(v));
  const h = hover != null ? pts[hover] : null;
  const last = pts[pts.length - 1];

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
        aria-label={`Cân nặng dự kiến từ ${r.start_weight_kg} kg xuống/lên ${r.target_weight_kg} kg trong ${r.weeks} tuần`}
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          const wk = (((e.clientX - box.left) / box.width) * W - L) / (W - L - R) * maxWeek;
          let best = 0;
          pts.forEach((p, i) => { if (Math.abs(p.week - wk) < Math.abs(pts[best].week - wk)) best = i; });
          setHover(best);
        }}>
        {bandBot > bandTop && <rect x={L} y={bandTop} width={W - L - R} height={bandBot - bandTop} fill="#ecfdf5" />}
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="#e2e8f0" strokeWidth={1} />
            <text x={L - 6} y={y(t) + 3} textAnchor="end" fontSize={10} fill="#64748b">{t}</text>
          </g>
        ))}
        {pts.map((p) => (
          <text key={p.week} x={x(p.week)} y={H - 6} textAnchor="middle" fontSize={10} fill="#64748b">{p.week === 0 ? "Nay" : `T${p.week}`}</text>
        ))}
        <path d={path} fill="none" stroke="#059669" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {h && <line x1={x(h.week)} x2={x(h.week)} y1={T} y2={H - B} stroke="#94a3b8" strokeWidth={1} strokeDasharray="3 3" />}
        {pts.map((p, i) => (
          <circle key={p.week} cx={x(p.week)} cy={y(p.weight_kg)} r={hover === i ? 5 : 4} fill="#059669" stroke="#fff" strokeWidth={2} />
        ))}
        <text x={x(last.week) - 6} y={y(last.weight_kg) - 9} textAnchor="end" fontSize={11} fontWeight={600} fill="#0f172a">
          {last.weight_kg.toLocaleString("vi-VN")} kg
        </text>
      </svg>
      {h && (
        <div className="pointer-events-none absolute top-0 rounded-lg bg-slate-900 px-2 py-1 text-xs text-white shadow"
          style={{ left: `${(x(h.week) / W) * 100}%`, transform: "translateX(-50%)" }}>
          {h.week === 0 ? "Hiện tại" : `Tuần ${h.week}`}: <b>{h.weight_kg.toLocaleString("vi-VN")} kg</b>
        </div>
      )}
      <table className="sr-only">
        <caption>Cân nặng dự kiến theo tuần</caption>
        <tbody>{pts.map((p) => <tr key={p.week}><th>Tuần {p.week}</th><td>{p.weight_kg} kg</td></tr>)}</tbody>
      </table>
    </div>
  );
}
