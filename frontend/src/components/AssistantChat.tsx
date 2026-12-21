// Khung trợ lý hỏi – đáp (RAG): hệ thống CHỈ chạy khi người dùng hỏi.
// Mọi tin nhắn đi tới POST /api/ask; backend phân loại câu hỏi rồi chuyển tới:
//   hỏi kiến thức → truy xuất dữ liệu món ăn / bài tập + LLM trả lời có nguồn
//   mô tả bản thân → lập hồ sơ (UC01) · "lập kế hoạch tuần" → UC02 · sửa kế hoạch → agent gọi công cụ (UC03)
import { useEffect, useRef, useState } from "react";
import { BookOpen, Bot, Camera, CheckCircle2, ChevronDown, Dumbbell, Loader2, Salad, Send, ShieldAlert, ShieldCheck, Wrench, X, XCircle } from "lucide-react";
import { MEAL_TYPE_VI, TOOL_VI, api, type AskOut, type ChatAction, type MealAnalysis, type MealTypeKey, type ProfileOut, type SourceOut } from "../api";
import { guessMeal, prepareImage, splitBold } from "../photo";
import { ExerciseMedia, VideoLink } from "./ExerciseMedia";
import MealCard from "./MealCard";
import { Badge, cx } from "./ui";

export interface Msg {
  role: "user" | "assistant";
  content: string;
  actions?: ChatAction[];
  sources?: SourceOut[];
  grounded?: boolean | null;
  intent?: string;
  tone?: "warn" | "ok";
  image?: string; // ảnh nhỏ của bữa ăn người dùng gửi
  meal?: MealAnalysis | null;
  followups?: string[];
}

export const LS_MSGS = "fitmeal.messages";

const REFUSALS = new Set(["refuse_injection", "refuse_medical", "off_topic"]);

const EXAMPLES = [
  "Bữa sáng nào nhiều đạm mà không có trứng?",
  "Phở bò bao nhiêu kcal?",
  "Bài tập ngực tại nhà cho người mới",
  "22 tuổi, nam, 70kg, cao 1m72, muốn giảm mỡ, không ăn hải sản, tập 4 buổi/tuần ở nhà có tạ đơn",
];

const AFTER_PROFILE = ["Lập kế hoạch tuần cho mình", "Món chay cho bữa trưa", "Tập bụng thế nào cho đúng?"];
const AFTER_PLAN = ["Đổi bữa trưa thứ 3 sang món ít dầu mỡ", "Tuần này mình chỉ tập được 2 buổi", "Vì sao thứ 4 ăn nhiều cơm vậy?"];

const WELCOME =
  "Chào bạn! Mình trả lời các câu hỏi về món ăn Việt, dinh dưỡng và bài tập, dựa trên dữ liệu của hệ thống (có ghi nguồn). " +
  "Nếu muốn có thực đơn và lịch tập riêng, hãy mô tả bản thân (tuổi, giới tính, cân nặng, chiều cao, mục tiêu…) rồi nhắn “lập kế hoạch tuần cho mình”.";

function loadMsgs(): Msg[] {
  try {
    return JSON.parse(localStorage.getItem(LS_MSGS) ?? "[]") as Msg[];
  } catch {
    return [];
  }
}

/** Chuyển phản hồi /api/ask thành bong bóng chat. */
export function toMsg(r: AskOut): Msg {
  const refusedProfile = r.intent.startsWith("profile") && r.profile?.status === "refused";
  const tone = REFUSALS.has(r.intent) || refusedProfile ? "warn"
    : (r.intent === "plan_create" && r.actions.length > 0 && r.actions.every((a) => a.status === "ok")) || (r.intent === "profile" && r.profile?.status === "ok") ? "ok"
      : undefined;
  return { role: "assistant", content: r.reply, actions: r.actions, sources: r.sources, grounded: r.grounded, intent: r.intent, tone, meal: r.meal ?? null, followups: r.followups ?? [] };
}

/** Câu trả lời có làm đổi kế hoạch không (để bảng bên phải tải lại). */
export function planChanged(r: AskOut, mealId: string | null, workoutId: string | null): boolean {
  return (r.meal_plan_id ?? null) !== mealId || (r.workout_plan_id ?? null) !== workoutId
    || r.actions.some((a) => a.status === "ok" && !["get_plan_overview", "search_knowledge"].includes(a.tool));
}

const BUSY: Record<string, string> = {
  photo: "Đang nhận diện món trong ảnh, tính kcal theo dữ liệu và so với mục tiêu của bạn…",
  plan: "Đang lập thực đơn 7 ngày và lịch tập (LLM chọn món, code kiểm tra và tự sửa)… có thể mất khoảng một phút",
  default: "Đang tìm trong dữ liệu và soạn câu trả lời…",
};

export default function AssistantChat({ profile, hasPlan, mealPlanId, workoutPlanId, conversationId, setConversationId, prefill, onProfile, onChanged }: {
  profile: ProfileOut | null;
  hasPlan: boolean;
  mealPlanId: string | null;
  workoutPlanId: string | null;
  conversationId: string | null;
  setConversationId: (id: string | null) => void;
  prefill: { text: string; n: number } | null;
  onProfile: (p: ProfileOut) => void;
  onChanged: (mealId: string | null, workoutId: string | null) => Promise<void>;
}) {
  const [msgs, setMsgs] = useState<Msg[]>(loadMsgs);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [photo, setPhoto] = useState<{ image: string; thumb: string } | null>(null);
  const [mealType, setMealType] = useState<MealTypeKey>(() => guessMeal(new Date().getHours()));

  useEffect(() => { localStorage.setItem(LS_MSGS, JSON.stringify(msgs.slice(-80))); }, [msgs]);
  // trình duyệt mới trả Promise từ scrollIntoView: không được trả nó về cho useEffect
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy]);
  useEffect(() => {
    if (!prefill) return;
    setInput(prefill.text);
    inputRef.current?.focus();
  }, [prefill]);

  const push = (m: Msg) => setMsgs((xs) => [...xs, m]);

  const send = async (text: string) => {
    const t = text.trim();
    if (!t || busy) return;
    setInput("");
    push({ role: "user", content: t });
    setBusy(/(lập|tạo|lên|xây dựng|sắp xếp|lo).*(kế hoạch|thực đơn|lịch|bữa ăn|ăn uống|tuần)/i.test(t) ? BUSY.plan : BUSY.default);
    try {
      const r = await api.ask(t, profile?.profile_id, conversationId);
      setConversationId(r.conversation_id);
      if (r.profile) onProfile(r.profile);
      push(toMsg(r));
      if (planChanged(r, mealPlanId, workoutPlanId)) await onChanged(r.meal_plan_id, r.workout_plan_id);
    } catch (e) {
      push({ role: "assistant", tone: "warn", content: `Có lỗi: ${(e as Error).message}` });
    } finally {
      setBusy(null);
    }
  };

  const pickPhoto = async (f: File | undefined) => {
    if (!f) return;
    try {
      setPhoto(await prepareImage(f));
      setMealType(guessMeal(new Date().getHours()));
      inputRef.current?.focus();
    } catch (e) {
      push({ role: "assistant", tone: "warn", content: `Không đọc được ảnh: ${(e as Error).message}` });
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const sendPhoto = async () => {
    if (!photo || busy) return;
    const note = input.trim();
    const shot = photo;
    setInput("");
    setPhoto(null);
    push({ role: "user", content: `${MEAL_TYPE_VI[mealType]}${note ? ` · ${note}` : ""}`, image: shot.thumb });
    setBusy(BUSY.photo);
    try {
      const r = await api.mealPhoto({ image: shot.image, note, meal_type: mealType, hour: new Date().getHours(),
        profile_id: profile?.profile_id ?? null, conversation_id: conversationId });
      setConversationId(r.conversation_id);
      push(toMsg(r));
    } catch (e) {
      push({ role: "assistant", tone: "warn", content: `Có lỗi: ${(e as Error).message}` });
    } finally {
      setBusy(null);
    }
  };

  const submit = () => (photo ? sendPhoto() : send(input));

  const last = msgs[msgs.length - 1];
  const suggestions = msgs.length === 0 ? [] : last?.role === "assistant"
    ? last.followups && last.followups.length > 0 ? last.followups
      : hasPlan ? (last.intent === "plan_create" ? AFTER_PLAN : []) : profile?.status === "ok" && last.intent === "profile" ? AFTER_PROFILE : []
    : [];
  const placeholder = profile?.status === "incomplete" ? "Trả lời câu hỏi của trợ lý…" : "Hỏi về món ăn, bài tập, hoặc nhờ lập / sửa kế hoạch…";

  return (
    <div className="flex h-full min-h-0 flex-col rounded-2xl border border-slate-200 bg-white shadow-sm">
      <header className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
        <div className="grid h-8 w-8 place-items-center rounded-full bg-brand-600 text-white"><Bot className="h-4 w-4" /></div>
        <div className="min-w-0">
          <div className="text-sm font-semibold">Trợ lý FitMeal</div>
          <div className="truncate text-xs text-slate-500">Trả lời từ dữ liệu món ăn & bài tập (RAG) · mọi con số được đối chiếu với nguồn</div>
        </div>
      </header>

      <div className="scrollbar-thin min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4">
        <Bubble m={{ role: "assistant", content: WELCOME }} onAsk={send} />
        {msgs.length === 0 && (
          <div className="ml-11 flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button key={ex} onClick={() => send(ex)} className="rounded-full bg-slate-100 px-3 py-1 text-left text-xs text-slate-600 hover:bg-slate-200">{ex}</button>
            ))}
          </div>
        )}
        {msgs.map((m, i) => <Bubble key={i} m={m} onAsk={send} />)}
        {busy && (
          <div className="ml-11 flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 shrink-0 animate-spin" /> {busy}</div>
        )}
        {!busy && suggestions.length > 0 && (
          <div className="ml-11 flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <button key={s} onClick={() => send(s)} className="rounded-full bg-brand-50 px-3 py-1.5 text-xs text-brand-700 ring-1 ring-brand-100 hover:bg-brand-100">{s}</button>
            ))}
          </div>
        )}
        <div ref={endRef} />
      </div>

      {photo && (
        <div className="flex items-center gap-3 border-t border-slate-100 bg-slate-50 px-3 py-2">
          <div className="relative shrink-0">
            <img src={photo.thumb} alt="Ảnh bữa ăn" className="h-16 w-16 rounded-lg object-cover ring-1 ring-slate-200" />
            <button onClick={() => setPhoto(null)} title="Bỏ ảnh" className="absolute -right-1.5 -top-1.5 grid h-5 w-5 place-items-center rounded-full bg-slate-700 text-white"><X className="h-3 w-3" /></button>
          </div>
          <div className="min-w-0 space-y-1.5">
            <div className="flex flex-wrap gap-1">
              {(Object.keys(MEAL_TYPE_VI) as MealTypeKey[]).map((k) => (
                <button key={k} type="button" onClick={() => setMealType(k)}
                  className={cx("rounded-full px-2.5 py-0.5 text-xs ring-1", k === mealType ? "bg-brand-600 text-white ring-brand-600" : "bg-white text-slate-600 ring-slate-200 hover:bg-slate-100")}>
                  {MEAL_TYPE_VI[k]}
                </button>
              ))}
            </div>
            <div className="text-[11px] text-slate-500">Ghi chú thêm nếu muốn (ví dụ “ăn hết nửa bát cơm”), rồi bấm Gửi.</div>
          </div>
        </div>
      )}
      <form className="flex items-end gap-2 border-t border-slate-100 p-3" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={(e) => pickPhoto(e.target.files?.[0])} />
        <button type="button" disabled={!!busy} onClick={() => fileRef.current?.click()} title="Chụp / chọn ảnh bữa ăn để tính kcal"
          className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-slate-300 text-slate-600 hover:bg-slate-50 disabled:text-slate-300">
          <Camera className="h-4 w-4" />
        </button>
        <textarea
          ref={inputRef}
          rows={2}
          value={input}
          maxLength={1000}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
          placeholder={photo ? "Ghi chú cho ảnh (không bắt buộc)…" : placeholder}
          className="flex-1 resize-none rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
        />
        <button disabled={!!busy || (!photo && !input.trim())} className="grid h-10 w-10 place-items-center rounded-xl bg-brand-600 text-white disabled:bg-slate-300" title="Gửi (Enter)">
          <Send className="h-4 w-4" />
        </button>
      </form>
    </div>
  );
}

/** Nhãn in đậm + trích dẫn [ma_mon] hiển thị thành nhãn nhỏ mang tên món (tên lấy từ nguồn / món gợi ý). */
function RichText({ text, titles }: { text: string; titles: Record<string, string> }) {
  const cite = (t: string, k: number) => t.split(/(\[[a-z0-9_-]+\])/g).map((x, j) => {
    const id = /^\[([a-z0-9_-]+)\]$/.exec(x)?.[1];
    if (!id) return <span key={`${k}-${j}`}>{x}</span>;
    return <span key={`${k}-${j}`} title={id} className="mx-0.5 inline-flex items-center gap-0.5 rounded bg-white px-1 align-[1px] text-[10px] text-slate-500 ring-1 ring-slate-200"><BookOpen className="h-2.5 w-2.5" />{titles[id] ?? id}</span>;
  });
  return <>{splitBold(text).map((p, i) => (p.bold ? <strong key={i} className="font-semibold text-slate-900">{p.text}</strong> : cite(p.text, i)))}</>;
}

function Bubble({ m, onAsk }: { m: Msg; onAsk: (q: string) => void }) {
  if (m.role === "user") {
    return (
      <div className="flex flex-col items-end gap-1.5">
        {m.image && <img src={m.image} alt="Ảnh bữa ăn" className="max-h-48 max-w-[60%] rounded-2xl rounded-tr-sm object-cover ring-1 ring-slate-200" />}
        <div className="max-w-[85%] whitespace-pre-line rounded-2xl rounded-tr-sm bg-brand-600 px-4 py-2.5 text-sm text-white">{m.content}</div>
      </div>
    );
  }
  return (
    <div className="flex gap-3">
      <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand-100 text-brand-700">
        {m.tone === "warn" ? <ShieldAlert className="h-4 w-4 text-amber-600" /> : <Bot className="h-4 w-4" />}
      </div>
      <div className="min-w-0 max-w-[88%] space-y-2">
        {m.actions && m.actions.length > 0 && <div className="space-y-1.5">{m.actions.map((a, j) => <ActionChip key={j} a={a} />)}</div>}
        {m.meal && <MealCard a={m.meal} onAsk={onAsk} />}
        <div className={cx(
          "whitespace-pre-line rounded-2xl rounded-tl-sm px-4 py-2.5 text-sm",
          m.tone === "warn" ? "bg-amber-50 text-amber-900 ring-1 ring-amber-200" : m.tone === "ok" ? "bg-emerald-50 text-emerald-900 ring-1 ring-emerald-100" : "bg-slate-100 text-slate-800",
        )}><RichText text={m.content} titles={Object.fromEntries([...(m.sources ?? []).map((x) => [x.id, x.title]), ...(m.meal?.alternatives ?? []).map((x) => [x.id, x.name])])} /></div>
        {m.sources && m.sources.some((s) => s.kind === "exercise") && (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {m.sources.filter((s) => s.kind === "exercise").map((s) => (
              <div key={s.id} className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                <div className="aspect-[4/3] bg-slate-100"><ExerciseMedia frames={s.image_urls ?? []} alt={s.name_en ?? s.title} /></div>
                <div className="space-y-0.5 px-2 py-1.5 text-xs">
                  <div className="font-medium text-slate-800">{s.title}</div>
                  <VideoLink videoUrl={s.video_url} nameEn={s.name_en ?? s.title} className="text-[11px]" />
                </div>
              </div>
            ))}
          </div>
        )}
        {m.sources && m.sources.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="inline-flex items-center gap-1 text-slate-500"><BookOpen className="h-3 w-3" /> Nguồn:</span>
            {m.sources.map((s) => (
              <span key={s.id} title={`${s.id} · điểm truy xuất ${s.score}`} className="inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 text-slate-600 ring-1 ring-slate-200">
                {s.kind === "dish" ? <Salad className="h-3 w-3 text-emerald-600" /> : <Dumbbell className="h-3 w-3 text-sky-600" />} {s.title}
              </span>
            ))}
          </div>
        )}
        {m.grounded === true && <Badge tone="green"><ShieldCheck className="h-3 w-3" /> Số liệu khớp dữ liệu nguồn</Badge>}
        {m.grounded === false && <Badge tone="amber"><ShieldAlert className="h-3 w-3" /> Đã bỏ số liệu / nguồn không kiểm chứng được</Badge>}
      </div>
    </div>
  );
}

function ActionChip({ a }: { a: ChatAction }) {
  const [open, setOpen] = useState(false);
  const icon = a.status === "ok" ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> : a.status === "refused" ? <ShieldAlert className="h-3.5 w-3.5 text-amber-600" /> : <XCircle className="h-3.5 w-3.5 text-rose-600" />;
  return (
    <div className="rounded-xl border border-slate-200 bg-white text-xs">
      <button onClick={() => setOpen((x) => !x)} className="flex w-full items-center gap-2 px-3 py-1.5">
        <Wrench className="h-3.5 w-3.5 text-slate-400" />
        <span className="font-medium text-slate-700">{TOOL_VI[a.tool] ?? a.tool}</span>
        <span className="hidden font-mono text-slate-400 sm:inline">{a.tool}</span>
        <span className="ml-auto flex items-center gap-1">{icon}{a.status === "refused" && a.tool === "search_knowledge" ? "không có" : a.status}</span>
        <ChevronDown className={cx("h-3.5 w-3.5 text-slate-400 transition", open && "rotate-180")} />
      </button>
      {open && (
        <div className="space-y-1 border-t border-slate-100 px-3 py-2">
          <pre className="overflow-x-auto rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-600">{JSON.stringify(a.args, null, 1)}</pre>
          <p className="text-slate-600">{a.message}</p>
        </div>
      )}
    </div>
  );
}
