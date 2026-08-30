"use client";

import { useEffect, useState } from "react";

/* ------------------------------------------------------------------ */
/* Button                                                              */
/* ------------------------------------------------------------------ */

export function Button({
  children,
  onClick,
  variant = "primary",
  size = "md",
  disabled,
  className = "",
  type = "button",
}: {
  children: React.ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
  disabled?: boolean;
  className?: string;
  type?: "button" | "submit";
}) {
  const base =
    "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-all duration-150 select-none disabled:opacity-50 disabled:pointer-events-none focus-visible:outline-2 focus-visible:outline-accent focus-visible:outline-offset-2";
  const sizes = {
    sm: "h-8 px-3 text-[13px]",
    md: "h-10 px-4 text-sm",
    lg: "h-12 px-6 text-[15px]",
  };
  const variants = {
    primary:
      "bg-accent text-white hover:bg-accent-hover shadow-[0_1px_0_0_rgba(255,255,255,0.12)_inset] active:translate-y-px",
    secondary:
      "bg-ink-700 text-ink-100 hover:bg-ink-600 ring-1 ring-inset ring-white/10 active:translate-y-px",
    ghost: "text-ink-200 hover:bg-ink-700/60 hover:text-ink-100",
    danger: "bg-red-500/15 text-red-300 ring-1 ring-inset ring-red-500/30 hover:bg-red-500/25",
  };
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`${base} ${sizes[size]} ${variants[variant]} ${className}`}
    >
      {children}
    </button>
  );
}

/* ------------------------------------------------------------------ */
/* Card                                                                */
/* ------------------------------------------------------------------ */

export function Card({
  children,
  className = "",
  hover = false,
}: {
  children: React.ReactNode;
  className?: string;
  hover?: boolean;
}) {
  return (
    <div
      className={`rounded-xl border border-ink-700/80 bg-ink-850/80 shadow-card ${
        hover ? "transition-colors hover:border-ink-500/60" : ""
      } ${className}`}
    >
      {children}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Badge                                                               */
/* ------------------------------------------------------------------ */

export function Badge({
  children,
  tone = "neutral",
  className = "",
}: {
  children: React.ReactNode;
  tone?: "neutral" | "accent" | "green" | "amber" | "red";
  className?: string;
}) {
  const tones = {
    neutral: "bg-ink-700/70 text-ink-200 ring-ink-500/40",
    accent: "bg-accent/15 text-[#B0A5FF] ring-accent/40",
    green: "bg-emerald-500/15 text-emerald-300 ring-emerald-400/30",
    amber: "bg-amber-500/15 text-amber-300 ring-amber-400/30",
    red: "bg-red-500/15 text-red-300 ring-red-400/30",
  };
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${tones[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* Spinner                                                             */
/* ------------------------------------------------------------------ */

export function Spinner({ size = 16, className = "" }: { size?: number; className?: string }) {
  return (
    <svg
      className={`animate-spin ${className}`}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
    >
      <circle cx="12" cy="12" r="10" stroke="currentColor" strokeOpacity="0.25" strokeWidth="3" />
      <path
        d="M12 2a10 10 0 0 1 10 10"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
      />
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* Checkbox                                                            */
/* ------------------------------------------------------------------ */

export function Checkbox({
  checked,
  onChange,
  label,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label?: string;
}) {
  return (
    <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-ink-200">
      <span
        onClick={(e) => {
          e.preventDefault();
          onChange(!checked);
        }}
        className={`flex h-4.5 w-4.5 h-[18px] w-[18px] items-center justify-center rounded border transition-colors ${
          checked
            ? "border-accent bg-accent text-white"
            : "border-ink-500 bg-ink-800 hover:border-ink-400"
        }`}
      >
        {checked && (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
            <path d="M1.5 5.5L4 8L8.5 2" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        )}
      </span>
      {label}
    </label>
  );
}

/* ------------------------------------------------------------------ */
/* Toast (module-level simple queue)                                   */
/* ------------------------------------------------------------------ */

type ToastItem = { id: number; kind: "ok" | "err"; text: string };
type ToastListener = (item: ToastItem, remove: boolean) => void;

let toastListeners: ToastListener[] = [];
let toastSeq = 0;

export function toast(kind: "ok" | "err", text: string) {
  const t: ToastItem = { id: ++toastSeq, kind, text };
  toastListeners.forEach((fn) => fn(t, false));
  window.setTimeout(() => {
    toastListeners.forEach((fn) => fn(t, true));
  }, 4200);
}

export function Toaster() {
  const [items, setItems] = useState<ToastItem[]>([]);
  useEffect(() => {
    const fn: ToastListener = (t, remove) => {
      setItems((prev) =>
        remove ? prev.filter((i) => i.id !== t.id) : [...prev, t],
      );
    };
    toastListeners.push(fn);
    return () => {
      toastListeners = toastListeners.filter((l) => l !== fn);
    };
  }, []);
  return (
    <div className="pointer-events-none fixed bottom-5 right-5 z-50 flex flex-col gap-2">
      {items.map((t) => (
        <div
          key={t.id}
          className={`animate-fade-up rounded-lg border px-4 py-3 text-sm shadow-card ${
            t.kind === "ok"
              ? "border-emerald-500/30 bg-ink-850 text-emerald-200"
              : "border-red-500/30 bg-ink-850 text-red-200"
          }`}
        >
          {t.text}
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Error card                                                          */
/* ------------------------------------------------------------------ */

export function ErrorCard({
  title,
  message,
  hint,
  onRetry,
}: {
  title: string;
  message: string;
  hint?: string;
  onRetry?: () => void;
}) {
  return (
    <Card className="border-red-500/30">
      <div className="flex items-start gap-3 p-5">
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-red-500/15 text-red-300">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path d="M8 5v4m0 3h.01M14 8A6 6 0 1 1 2 8a6 6 0 0 1 12 0Z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
        </div>
        <div className="min-w-0">
          <div className="text-sm font-semibold text-ink-100">{title}</div>
          <p className="mt-1 text-sm text-ink-200">{message}</p>
          {hint && <p className="mt-1 text-[13px] text-ink-300">{hint}</p>}
          {onRetry && (
            <div className="mt-3">
              <Button size="sm" variant="secondary" onClick={onRetry}>
                Try again
              </Button>
            </div>
          )}
        </div>
      </div>
    </Card>
  );
}
