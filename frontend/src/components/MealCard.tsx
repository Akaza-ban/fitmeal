// Thẻ kết quả phân tích ảnh bữa ăn: món nhận được → khớp dữ liệu → kcal (code tính) → so với ngân sách bữa.
import { AlertTriangle, Camera, HelpCircle, Sparkles } from "lucide-react";
import { MEAL_TYPE_VI, fmt, type MealAnalysis } from "../api";
import { cx } from "./ui";

const VERDICT = {
  low: { label: "Thấp hơn ngân sách", bar: "bg-sky-500", text: "text-sky-700" },
  ok: { label: "Vừa ngân sách", bar: "bg-emerald-500", text: "text-emerald-700" },
  high: { label: "Vượt ngân sách", bar: "bg-rose-500", text: "text-rose-700" },
} as const;

export default function MealCard({ a, onAsk }: { a: MealAnalysis; onAsk?: (q: string) => void }) {
  if (!a.is_food) return null;
  const v = a.verdict ? VERDICT[a.verdict] : null;
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white text-sm">
      <div className="flex items-center gap-2 border-b border-slate-100 bg-slate-50 px-3 py-2 text-xs text-slate-600">
        <Camera className="h-3.5 w-3.5" />
        <span className="font-medium text-slate-800">{MEAL_TYPE_VI[a.meal_type]}</span>
        {a.note && <span className="truncate">· {a.note}</span>}
      </div>

      <table className="w-full text-xs">
        <thead className="text-slate-500">
          <tr className="border-b border-slate-100">
            <th className="px-3 py-1.5 text-left font-normal">Món nhận ra</th>
            <th className="px-2 py-1.5 text-right font-normal">Suất</th>
            <th className="px-2 py-1.5 text-right font-normal">kcal</th>
            <th className="px-3 py-1.5 text-right font-normal">Đạm</th>
          </tr>
        </thead>
        <tbody>
          {a.items.map((x, i) => (
            <tr key={i} className="border-b border-slate-50 last:border-0">
              <td className="px-3 py-1.5">
                {x.dish_id ? (
                  <>
                    <div className="font-medium text-slate-800">{x.dish_name}</div>
                    {x.match === "rag" && <div className="text-[11px] text-slate-400">ảnh: “{x.detected}” → khớp gần nhất trong dữ liệu</div>}
                  </>
                ) : (
                  <div className="flex items-center gap-1 text-slate-500"><HelpCircle className="h-3 w-3" /> {x.detected} <span className="text-[11px]">(chưa có trong dữ liệu)</span></div>
                )}
              </td>
              <td className="px-2 py-1.5 text-right tabular-nums">{x.portion.toLocaleString("vi-VN")}</td>
              <td className="px-2 py-1.5 text-right tabular-nums">{x.dish_id ? fmt(x.kcal) : "—"}</td>
              <td className="px-3 py-1.5 text-right tabular-nums">{x.dish_id ? `${fmt(x.protein_g)} g` : "—"}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="bg-slate-50 font-semibold text-slate-800">
            <td className="px-3 py-1.5" colSpan={2}>Tổng</td>
            <td className="px-2 py-1.5 text-right tabular-nums">{fmt(a.total.kcal ?? 0)}</td>
            <td className="px-3 py-1.5 text-right tabular-nums">{fmt(a.total.protein_g ?? 0)} g</td>
          </tr>
        </tfoot>
      </table>

      {v && a.budget_kcal != null && a.pct_budget != null && (
        <div className="space-y-1.5 border-t border-slate-100 px-3 py-2.5">
          <div className="flex items-baseline justify-between text-xs">
            <span className={cx("font-semibold", v.text)}>{v.label}</span>
            <span className="text-slate-500">{a.pct_budget}% của {fmt(a.budget_kcal)} kcal · {a.pct_day}% mục tiêu ngày</span>
          </div>
          <div className="relative h-2 overflow-hidden rounded-full bg-slate-100">
            <div className={cx("h-full rounded-full", v.bar)} style={{ width: `${Math.min(a.pct_budget, 100) / 1.5}%` }} />
            {/* vạch 100% ngân sách ở 2/3 thanh, để phần vượt vẫn nhìn thấy */}
            <div className="absolute inset-y-0 left-2/3 w-0.5 bg-slate-400" />
            {a.pct_budget > 100 && <div className="absolute inset-y-0 left-2/3 bg-rose-300" style={{ width: `${Math.min(a.pct_budget - 100, 50) / 1.5}%` }} />}
          </div>
          {a.pct_protein_budget != null && <div className="text-[11px] text-slate-500">Đạm: {a.pct_protein_budget}% ngân sách đạm của bữa ({fmt(a.budget_protein_g ?? 0)} g)</div>}
        </div>
      )}

      {a.warnings.length > 0 && (
        <div className="space-y-1 border-t border-amber-100 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          {a.warnings.map((w) => <div key={w} className="flex gap-1.5"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {w}</div>)}
        </div>
      )}

      {a.alternatives.length > 0 && (
        <div className="border-t border-slate-100 px-3 py-2">
          <div className="mb-1.5 flex items-center gap-1 text-[11px] text-slate-500"><Sparkles className="h-3 w-3 text-brand-600" /> Gợi ý {a.alternatives[0].reason}:</div>
          <div className="flex flex-wrap gap-1.5">
            {a.alternatives.map((x) => (
              <button key={x.id} onClick={() => onAsk?.(`${x.name} có hợp với mục tiêu của mình không?`)}
                className="rounded-full bg-brand-50 px-2.5 py-1 text-[11px] text-brand-700 ring-1 ring-brand-100 hover:bg-brand-100">
                {x.name} · {fmt(x.kcal)} kcal · {fmt(x.protein_g)} g đạm
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="border-t border-slate-100 px-3 py-1.5 text-[10px] text-slate-400">LLM chỉ nhận diện món và khẩu phần; kcal, đạm và % do hệ thống tính từ dữ liệu.</div>
    </div>
  );
}
