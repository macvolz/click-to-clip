"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** Draggable in/out trim bar over a base range [baseStart, baseEnd]. */
export function Timeline({
  baseStart,
  baseEnd,
  start,
  end,
  time,
  onChange,
}: {
  baseStart: number;
  baseEnd: number;
  start: number;
  end: number;
  time: number;
  onChange: (start: number, end: number) => void;
}) {
  const barRef = useRef<HTMLDivElement>(null);
  const total = Math.max(0.001, baseEnd - baseStart);
  const pct = (t: number) => ((t - baseStart) / total) * 100;
  const [dragging, setDragging] = useState<"in" | "out" | null>(null);

  const timeAt = useCallback(
    (clientX: number) => {
      const el = barRef.current;
      if (!el) return baseStart;
      const r = el.getBoundingClientRect();
      const f = Math.max(0, Math.min(1, (clientX - r.left) / r.width));
      return baseStart + f * total;
    },
    [baseStart, total],
  );

  useEffect(() => {
    if (!dragging) return;
    const move = (e: PointerEvent) => {
      const t = timeAt(e.clientX);
      if (dragging === "in") onChange(Math.min(t, end - 2), end);
      else onChange(start, Math.max(t, start + 2));
    };
    const up = () => setDragging(null);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
  }, [dragging, start, end, onChange, timeAt]);

  const inP = pct(start);
  const outP = pct(end);
  const tp = pct(Math.max(baseStart, Math.min(baseEnd, time)));

  return (
    <div className="select-none">
      <div
        ref={barRef}
        className="relative h-10 cursor-crosshair rounded-lg bg-ink-700/70 ring-1 ring-inset ring-ink-600"
        onPointerDown={(e) => {
          // clicking the bar seeks via the parent (time prop is display-only)
          const t = timeAt(e.clientX);
          if (t > start && t < end) onChange(start, end);
        }}
      >
        {/* selected window */}
        <div
          className="absolute inset-y-0 rounded-md bg-accent/25 ring-1 ring-inset ring-accent/60"
          style={{ left: `${inP}%`, width: `${Math.max(0.5, outP - inP)}%` }}
        />
        {/* dimmed outside regions */}
        <div className="absolute inset-y-0 left-0 rounded-l-md bg-ink-900/70" style={{ width: `${inP}%` }} />
        <div
          className="absolute inset-y-0 right-0 rounded-r-md bg-ink-900/70"
          style={{ width: `${100 - outP}%` }}
        />
        {/* playhead */}
        <div
          className="pointer-events-none absolute inset-y-0 w-0.5 bg-white/90"
          style={{ left: `${tp}%` }}
        >
          <div className="absolute -top-1 left-1/2 h-2 w-2 -translate-x-1/2 rotate-45 bg-white/90" />
        </div>
        {/* handles */}
        {(["in", "out"] as const).map((which) => (
          <div
            key={which}
            onPointerDown={(e) => {
              e.stopPropagation();
              setDragging(which);
            }}
            className={`absolute top-1/2 z-10 flex h-9 w-4 -translate-y-1/2 cursor-ew-resize items-center justify-center rounded-md bg-accent shadow ${
              which === "in" ? "" : ""
            }`}
            style={which === "in" ? { left: `calc(${inP}% - 8px)` } : { left: `calc(${outP}% - 8px)` }}
            role="slider"
            aria-label={which === "in" ? "Trim start" : "Trim end"}
            aria-valuemin={baseStart}
            aria-valuemax={baseEnd}
            aria-valuenow={which === "in" ? start : end}
          >
            <div className="h-4 w-0.5 rounded bg-white/80" />
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex justify-between font-mono text-[11px] text-ink-400">
        <span>{start.toFixed(1)}s in</span>
        <span>{(end - start).toFixed(1)}s selected</span>
        <span>{end.toFixed(1)}s out</span>
      </div>
    </div>
  );
}
