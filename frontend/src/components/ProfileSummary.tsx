// Hồ sơ LLM hiểu được + mục tiêu dinh dưỡng (UC01), dạng gọn cho cột kế hoạch.
import { useState } from "react";
import { ChevronDown, ShieldCheck, UserRound } from "lucide-react";
import { ALLERGEN_VI, EQUIP_VI, FIELD_VI, GOAL_VI, LEVEL_VI, TAG_VI, fmt, type ProfileOut } from "../api";
import { Badge, cx } from "./ui";

export default function ProfileSummary({ profile }: { profile: ProfileOut }) {
  const [open, setOpen] = useState(false);
  const p = profile.profile;
  const t = profile.target;
  const status = profile.status === "ok"
    ? <Badge tone="green">Hồ sơ đầy đủ</Badge>
    : profile.status === "incomplete" ? <Badge tone="amber">Còn thiếu {profile.missing_fields.map((f) => FIELD_VI[f]?.toLowerCase() ?? f).join(", ")}</Badge>
      : <Badge tone="red">Bị từ chối</Badge>;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white shadow-sm">
      <button onClick={() => setOpen((x) => !x)} className="flex w-full flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3 text-left">
        <span className="flex items-center gap-2 text-sm font-semibold text-slate-800"><UserRound className="h-4 w-4 text-brand-600" /> Hồ sơ</span>
        {status}
        <span className="text-sm text-slate-600">
          {[p.age && `${p.age} tuổi`, p.sex && (p.sex === "male" ? "nam" : "nữ"), p.weight_kg && `${p.weight_kg} kg`, p.height_cm && `${p.height_cm} cm`,
            p.goal && GOAL_VI[p.goal]?.toLowerCase(), `${p.sessions_per_week} buổi/tuần`].filter(Boolean).join(" · ")}
        </span>
        {t && (
          <span className="ml-auto flex items-center gap-3 text-sm">
            <span><b className="text-brand-700">{fmt(t.kcal)}</b> kcal/ngày</span>
            <span className="hidden text-slate-500 sm:inline">Đ {fmt(t.protein_g)} · TB {fmt(t.carb_g)} · B {fmt(t.fat_g)} g</span>
          </span>
        )}
        <ChevronDown className={cx("h-4 w-4 text-slate-400 transition", !t && "ml-auto", open && "rotate-180")} />
      </button>
      {open && (
        <div className="grid gap-5 border-t border-slate-100 px-5 py-4 md:grid-cols-2">
          <div>
            <div className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-400">LLM trích xuất từ câu mô tả</div>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              <Row label="Trình độ" v={LEVEL_VI[p.level]} />
              <Row label="Số bữa/ngày" v={p.meals_per_day} />
              <div className="col-span-2">
                <dt className="text-xs text-slate-500">Dụng cụ</dt>
                <dd className="mt-1 flex flex-wrap gap-1">{p.equipment.map((e) => <Badge key={e} tone="blue">{EQUIP_VI[e] ?? e}</Badge>)}</dd>
              </div>
              <div className="col-span-2">
                <dt className="text-xs text-slate-500">Dị ứng / không ăn</dt>
                <dd className="mt-1 flex flex-wrap gap-1">
                  {p.allergens.length + p.excluded_tags.length === 0 && <span className="text-slate-400">Không</span>}
                  {p.allergens.map((a) => <Badge key={a} tone="red">{ALLERGEN_VI[a] ?? a}</Badge>)}
                  {p.excluded_tags.map((a) => <Badge key={a} tone="amber">{TAG_VI[a] ?? a}</Badge>)}
                </dd>
              </div>
            </dl>
          </div>
          {t && (
            <div>
              <div className="mb-2 flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-slate-400">
                Mục tiêu do code tính {t.clamped ? <Badge tone="amber">đã kẹp sàn an toàn</Badge> : <Badge tone="green"><ShieldCheck className="h-3 w-3" /> công thức</Badge>}
              </div>
              <div className="mb-3 grid grid-cols-3 gap-2 text-center text-sm">
                <Mini label="BMR" v={fmt(t.bmr)} />
                <Mini label="TDEE" v={fmt(t.tdee)} />
                <Mini label="Mục tiêu" v={fmt(t.kcal)} strong />
              </div>
              <MacroBars p={t.protein_g} c={t.carb_g} f={t.fat_g} />
              {t.notes.length > 0 && <ul className="mt-3 space-y-1 text-xs text-slate-500">{t.notes.map((n) => <li key={n}>• {n}</li>)}</ul>}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function Row({ label, v }: { label: string; v: string | number }) {
  return <div><dt className="text-xs text-slate-500">{label}</dt><dd className="font-medium text-slate-900">{v}</dd></div>;
}

function Mini({ label, v, strong }: { label: string; v: string; strong?: boolean }) {
  return (
    <div className={cx("rounded-xl px-2 py-2", strong ? "bg-brand-50 text-brand-700" : "bg-slate-50")}>
      <div className="text-[11px] text-slate-500">{label}</div>
      <div className="font-semibold">{v}</div>
    </div>
  );
}

export function MacroBars({ p, c, f }: { p: number; c: number; f: number }) {
  const total = p * 4 + c * 4 + f * 9 || 1;
  const rows = [
    { name: "Đạm", g: p, kcal: p * 4, color: "bg-rose-400" },
    { name: "Tinh bột", g: c, kcal: c * 4, color: "bg-amber-400" },
    { name: "Chất béo", g: f, kcal: f * 9, color: "bg-sky-400" },
  ];
  return (
    <div className="space-y-2">
      <div className="flex h-3 overflow-hidden rounded-full">
        {rows.map((r) => <div key={r.name} className={r.color} style={{ width: `${(r.kcal / total) * 100}%` }} />)}
      </div>
      <div className="grid grid-cols-3 gap-2 text-xs">
        {rows.map((r) => (
          <div key={r.name} className="flex items-center gap-1.5">
            <span className={cx("h-2 w-2 rounded-full", r.color)} />
            <span className="text-slate-600">{r.name}</span>
            <span className="ml-auto font-semibold">{fmt(r.g)} g</span>
          </div>
        ))}
      </div>
    </div>
  );
}
