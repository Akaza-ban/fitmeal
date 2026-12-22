import type { ReactNode, ButtonHTMLAttributes } from "react";
import { Loader2 } from "lucide-react";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

export function Card({ children, className, title, action }: { children: ReactNode; className?: string; title?: ReactNode; action?: ReactNode }) {
  return (
    <section className={cx("rounded-2xl border border-slate-200 bg-white shadow-sm", className)}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3">
          <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
          {action}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger";
export function Button({ variant = "primary", loading, className, children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  const styles: Record<Variant, string> = {
    primary: "bg-brand-600 text-white hover:bg-brand-700 disabled:bg-slate-300",
    secondary: "bg-white text-slate-700 border border-slate-300 hover:bg-slate-50 disabled:text-slate-400",
    ghost: "text-slate-600 hover:bg-slate-100",
    danger: "bg-rose-600 text-white hover:bg-rose-700",
  };
  return (
    <button
      {...rest}
      disabled={rest.disabled || loading}
      className={cx("inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition disabled:cursor-not-allowed", styles[variant], className)}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </button>
  );
}

type Tone = "green" | "amber" | "red" | "slate" | "blue" | "violet";
export function Badge({ tone = "slate", children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  const t: Record<Tone, string> = {
    green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    amber: "bg-amber-50 text-amber-800 ring-amber-200",
    red: "bg-rose-50 text-rose-700 ring-rose-200",
    slate: "bg-slate-100 text-slate-700 ring-slate-200",
    blue: "bg-sky-50 text-sky-700 ring-sky-200",
    violet: "bg-violet-50 text-violet-700 ring-violet-200",
  };
  return <span className={cx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset", t[tone], className)}>{children}</span>;
}

export function ErrorBox({ message }: { message: string | null }) {
  if (!message) return null;
  return <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{message}</div>;
}

export function Empty({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-16 text-center">
      <div className="mb-3 text-slate-400">{icon}</div>
      <p className="font-medium text-slate-700">{title}</p>
      {children && <div className="mt-2 text-sm text-slate-500">{children}</div>}
    </div>
  );
}

/** Thanh tiến độ so với mục tiêu: tô vùng hợp lệ [band[0], band[1]] (mặc định ±10%), vạch đậm tại mục tiêu. */
export function TargetBar({ value, target, band, unit = "" }: { value: number; target: number; band?: [number, number]; unit?: string }) {
  const [bLo, bHi] = band ?? [target * 0.9, target * 1.1];
  const max = Math.max(target * 1.3, bHi * 1.1);
  const pct = Math.min(100, (value / max) * 100);
  const lo = (bLo / max) * 100;
  const hi = (bHi / max) * 100;
  const tgt = (target / max) * 100;
  const ok = value >= bLo && value <= bHi;
  const n = (x: number) => Math.round(x).toLocaleString("vi-VN");
  return (
    <div className="relative h-2 w-full rounded-full bg-slate-100" role="img"
      aria-label={`${n(value)}${unit} trên mục tiêu ${n(target)}${unit}, vùng hợp lệ ${n(bLo)}–${n(bHi)}${unit}`}
      title={`Mục tiêu ${n(target)}${unit} · vùng hợp lệ ${n(bLo)}–${n(bHi)}${unit}`}>
      <div className="absolute inset-y-0 rounded-full bg-emerald-200" style={{ left: `${lo}%`, width: `${hi - lo}%` }} />
      <div className={cx("absolute inset-y-0 left-0 rounded-full", ok ? "bg-emerald-500" : "bg-amber-500")} style={{ width: `${pct}%` }} />
      <div className="absolute -inset-y-1 w-0.5 -translate-x-1/2 rounded-full bg-slate-700 ring-1 ring-white" style={{ left: `${tgt}%` }} />
    </div>
  );
}

export function Stat({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="rounded-xl bg-slate-50 px-4 py-3">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-0.5 text-lg font-semibold text-slate-900">{value}</div>
      {sub && <div className="text-xs text-slate-500">{sub}</div>}
    </div>
  );
}
