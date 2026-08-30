"use client";

import type { Job, Project } from "@/lib/types";
import { fmtTime } from "@/lib/format";
import { Card, Spinner } from "@/components/ui";

function StageRow({ done, current, label }: { done: boolean; current: boolean; label: string }) {
  return (
    <div className="flex items-center gap-3 py-2.5">
      <span
        className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold transition-colors ${
          done
            ? "bg-emerald-500/20 text-emerald-300"
            : current
              ? "bg-accent/20 text-accent"
              : "bg-ink-700 text-ink-400"
        }`}
      >
        {done ? (
          <svg width="11" height="11" viewBox="0 0 10 10" fill="none">
            <path d="M1.5 5.5L4 8L8.5 2" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        ) : current ? (
          <Spinner size={12} />
        ) : (
          "•"
        )}
      </span>
      <span
        className={`text-sm ${
          done ? "text-ink-300" : current ? "font-medium text-ink-100" : "text-ink-400"
        }`}
      >
        {label}
      </span>
    </div>
  );
}

export function ProcessingView({ project, job }: { project: Project; job: Job }) {
  const pct = Math.round(job.progress * 100);
  return (
    <div className="animate-fade-up mx-auto max-w-xl">
      <div className="text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-accent-soft text-accent ring-1 ring-inset ring-accent/30">
          <Spinner size={24} />
        </div>
        <h1 className="mt-5 text-2xl font-bold tracking-tight text-white">
          Analyzing your video
        </h1>
        <p className="mt-2 text-ink-300">
          {job.detail ?? "Warming up…"}
        </p>
      </div>

      <Card className="mt-8 p-5">
        {/* progress bar */}
        <div className="flex items-center justify-between text-[13px]">
          <span className="text-ink-300">Overall progress</span>
          <span className="font-mono text-ink-100">{pct}%</span>
        </div>
        <div className="mt-2 h-2 overflow-hidden rounded-full bg-ink-700">
          <div
            className="h-full rounded-full bg-gradient-to-r from-accent to-[#5B8CFF] transition-all duration-500"
            style={{ width: `${Math.max(pct, 2)}%` }}
          />
        </div>

        {/* stage checklist */}
        <div className="mt-5 divide-y divide-ink-800">
          {job.stages.length === 0 && <div className="py-3 text-sm text-ink-400">Starting…</div>}
          {job.stages.map((s) => (
            <StageRow key={s.key} done={s.done} current={s.current} label={s.label} />
          ))}
        </div>
      </Card>

      <div className="mt-5 flex items-center justify-between text-[13px] text-ink-400">
        <span>
          {project.title}
          {project.duration ? ` · ${fmtTime(project.duration)}` : ""}
        </span>
        {project.facecam?.detected && (
          <span className="rounded-md bg-accent/15 px-2 py-0.5 text-[11px] font-medium text-[#B0A5FF]">
            facecam detected
          </span>
        )}
      </div>
    </div>
  );
}
