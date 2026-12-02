"use client";
import clsx from "clsx";
import { ChevronDown, Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";

export const cx = clsx;

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4 fade-up">
      <div>
        <h1 className="text-[26px] leading-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-1.5 max-w-2xl text-[14.5px] text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2.5">{actions}</div>}
    </div>
  );
}

export function Card({ children, className, pad = true }: { children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={cx("rounded-2xl border border-line bg-surface shadow-card", pad && "p-6", className)}>{children}</section>
  );
}

export function CardHeader({ title, hint, right }: { title: string; hint?: string; right?: ReactNode }) {
  return (
    <div className="mb-4 flex items-start justify-between gap-3">
      <div>
        <h2 className="text-[15.5px] text-ink">{title}</h2>
        {hint && <p className="mt-1 text-[13px] text-muted">{hint}</p>}
      </div>
      {right}
    </div>
  );
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "soft" | "ghost";
  size?: "md" | "sm";
  busy?: boolean;
  icon?: ReactNode;
};
export function Button({ variant = "primary", size = "md", busy, icon, className, children, disabled, ...p }: BtnProps) {
  return (
    <button
      {...p}
      disabled={disabled || busy}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-xl font-normal transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500 disabled:cursor-not-allowed disabled:opacity-55",
        size === "md" ? "h-10 px-4 text-[14px]" : "h-8 px-3 text-[13px]",
        variant === "primary" && "bg-brand-600 text-white hover:bg-brand-700",
        variant === "soft" && "bg-brand-50 text-brand-800 ring-1 ring-inset ring-brand-200 hover:bg-brand-100",
        variant === "ghost" && "text-muted hover:bg-brand-50 hover:text-ink",
        className,
      )}
    >
      {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : icon}
      {children}
    </button>
  );
}

const TONES = {
  green: "bg-brand-100 text-brand-800",
  amber: "bg-amber-soft text-amber-ink",
  red: "bg-rose-soft text-rose-ink",
  gray: "bg-[#eef2ef] text-muted",
  outline: "bg-surface text-muted ring-1 ring-inset ring-line",
};
export function Badge({ tone = "gray", children, className }: { tone?: keyof typeof TONES; children: ReactNode; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-[3px] text-[12px] font-normal", TONES[tone], className)}>
      {children}
    </span>
  );
}

export function statusTone(s: string): keyof typeof TONES {
  if (s === "completed" || s === "done") return "green";
  if (s === "running" || s === "queued") return "amber";
  if (s === "failed") return "red";
  return "gray";
}

export function Stat({ label, value, hint, icon }: { label: string; value: ReactNode; hint?: string; icon?: ReactNode }) {
  return (
    <Card className="!p-5">
      <div className="flex items-center justify-between text-[13px] text-muted">
        <span>{label}</span>
        {icon && <span className="text-brand-500">{icon}</span>}
      </div>
      <div className="mt-2 text-[28px] leading-none text-ink font-light">{value}</div>
      {hint && <div className="mt-2 text-[12.5px] text-muted">{hint}</div>}
    </Card>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] text-ink font-normal">{label}</span>
      {children}
      {hint && <span className="mt-1.5 block text-[12.5px] text-muted">{hint}</span>}
    </label>
  );
}

const inputCls =
  "w-full rounded-xl border border-line bg-white px-3.5 text-[14px] text-ink placeholder:text-[#9db0a4] transition focus:border-brand-400 focus:outline-none focus:ring-4 focus:ring-brand-100";
export function Input(p: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...p} className={cx(inputCls, "h-10", p.className)} />;
}
export function Select(p: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <div className="relative">
      <select {...p} className={cx(inputCls, "h-10 appearance-none pr-9", p.className)} />
      <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
    </div>
  );
}
export function Textarea(p: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...p} className={cx(inputCls, "py-3 leading-relaxed", p.className)} />;
}

export function Segmented<T extends string>({
  value, onChange, options,
}: { value: T; onChange: (v: T) => void; options: { value: T; label: string; hint?: string }[] }) {
  return (
    <div className="grid gap-2" style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
      {options.map((o) => (
        <button
          type="button"
          key={o.value}
          onClick={() => onChange(o.value)}
          className={cx(
            "rounded-xl border px-3 py-2.5 text-left transition",
            value === o.value ? "border-brand-400 bg-brand-50 ring-4 ring-brand-100" : "border-line bg-white hover:border-brand-200",
          )}
        >
          <div className="text-[13.5px] text-ink font-normal">{o.label}</div>
          {o.hint && <div className="mt-0.5 text-[12px] leading-snug text-muted">{o.hint}</div>}
        </button>
      ))}
    </div>
  );
}

export function Toggle({ checked, onChange, label, hint }: { checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string }) {
  return (
    <button type="button" onClick={() => onChange(!checked)} className="flex w-full items-start gap-3 text-left">
      <span className={cx("mt-0.5 inline-flex h-5 w-9 shrink-0 items-center rounded-full p-0.5 transition", checked ? "bg-brand-500" : "bg-[#d8e3dc]")}>
        <span className={cx("h-4 w-4 rounded-full bg-white shadow transition", checked && "translate-x-4")} />
      </span>
      <span>
        <span className="block text-[13.5px] text-ink font-normal">{label}</span>
        {hint && <span className="block text-[12.5px] text-muted">{hint}</span>}
      </span>
    </button>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2.5 text-[13.5px] text-muted">
      <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
      {label}
    </div>
  );
}

export function ProgressBar({ value, className }: { value: number; className?: string }) {
  return (
    <div className={cx("h-2 overflow-hidden rounded-full bg-brand-100", className)}>
      <div className="h-full rounded-full bg-brand-500 transition-all duration-500" style={{ width: `${Math.max(2, Math.min(100, value * 100))}%` }} />
    </div>
  );
}

export function Empty({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center rounded-2xl border border-dashed border-brand-200 bg-brand-50/50 px-6 py-12 text-center">
      <div className="text-[15px] text-ink">{title}</div>
      {hint && <div className="mt-1.5 max-w-md text-[13.5px] text-muted">{hint}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorNote({ message }: { message: string }) {
  return <div className="rounded-xl border border-[#f0d4d0] bg-rose-soft px-4 py-3 text-[13.5px] text-rose-ink">{message}</div>;
}

export function Tabs<T extends string>({ value, onChange, tabs }: { value: T; onChange: (v: T) => void; tabs: { value: T; label: string }[] }) {
  return (
    <div className="flex gap-1 rounded-xl bg-brand-50 p-1">
      {tabs.map((t) => (
        <button
          key={t.value}
          type="button"
          onClick={() => onChange(t.value)}
          className={cx("rounded-lg px-3 py-1.5 text-[13px] transition", value === t.value ? "bg-white text-ink shadow-sm" : "text-muted hover:text-ink")}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Th({ children, className }: { children?: ReactNode; className?: string }) {
  return <th className={cx("px-4 py-2.5 text-left text-[12.5px] font-normal text-muted", className)}>{children}</th>;
}
export function Td({ children, className }: { children?: ReactNode; className?: string }) {
  return <td className={cx("px-4 py-3 text-[13.5px] text-ink", className)}>{children}</td>;
}
