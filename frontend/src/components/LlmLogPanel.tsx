import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api, type LlmCallsOut } from "../api";
import { Badge, cx } from "./ui";

const STEP_VI: Record<string, string> = {
  extract_profile: "Trích xuất hồ sơ",
  followup_question: "Hỏi lại thông tin",
  draft_meal_plan: "Chọn món 7 ngày",
  repair_days: "Sửa ngày lỗi",
  swap_meal: "Đổi món",
  workout_plan: "Chọn bài tập",
  replace_exercise: "Đổi bài tập",
  agent: "Agent (function calling)",
  rewrite_answer: "Viết lại câu trả lời",
};

export default function LlmLogPanel({ open, onClose, tick }: { open: boolean; onClose: () => void; tick: number }) {
  const [data, setData] = useState<LlmCallsOut | null>(null);
  useEffect(() => {
    if (open) api.llmCalls(40).then(setData).catch(() => setData(null));
  }, [open, tick]);

  return (
    <aside className={cx("fixed inset-y-0 right-0 z-30 w-full max-w-md transform border-l border-slate-200 bg-white shadow-xl transition", open ? "translate-x-0" : "translate-x-full")}>
      <header className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
        <div>
          <div className="font-semibold">Nhật ký gọi LLM</div>
          <div className="text-xs text-slate-500">Bảng llm_calls: mỗi bước pipeline / agent</div>
        </div>
        <button onClick={onClose} className="rounded-lg p-1.5 hover:bg-slate-100"><X className="h-4 w-4" /></button>
      </header>
      {data && (
        <div className="space-y-4 overflow-y-auto p-5" style={{ maxHeight: "calc(100vh - 64px)" }}>
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-xl bg-slate-50 p-3"><div className="text-lg font-semibold">{data.total_calls}</div><div className="text-xs text-slate-500">lần gọi</div></div>
            <div className="rounded-xl bg-slate-50 p-3"><div className="text-lg font-semibold">{data.input_tokens.toLocaleString("vi-VN")}</div><div className="text-xs text-slate-500">token vào</div></div>
            <div className="rounded-xl bg-slate-50 p-3"><div className="text-lg font-semibold">{data.output_tokens.toLocaleString("vi-VN")}</div><div className="text-xs text-slate-500">token ra</div></div>
          </div>
          <ul className="space-y-2 text-xs">
            {data.recent.map((r) => (
              <li key={r.id} className="rounded-lg border border-slate-100 px-3 py-2">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-slate-800">{STEP_VI[r.step] ?? r.step}</span>
                  {r.cache_hit && <Badge tone="blue">cache</Badge>}
                  {!r.success && <Badge tone="red">lỗi</Badge>}
                  <span className="ml-auto text-slate-400">{r.latency_ms} ms</span>
                </div>
                <div className="mt-0.5 text-slate-400">{r.provider} · {r.model} · {r.input_tokens}/{r.output_tokens} token</div>
                {r.error && <div className="mt-1 text-rose-600">{r.error}</div>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </aside>
  );
}
