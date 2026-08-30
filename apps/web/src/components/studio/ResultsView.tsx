"use client";

import { useMemo, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import type { Clip, Project } from "@/lib/types";
import { api, ApiError } from "@/lib/api";
import { fmtTime, scoreBg, scoreTone } from "@/lib/format";
import { Badge, Button, Card, Checkbox, Spinner, Toaster, toast } from "@/components/ui";

function ClipCard({
  clip,
  selected,
  onSelect,
  onPreview,
}: {
  clip: Clip;
  selected: boolean;
  onSelect: () => void;
  onPreview: () => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  return (
    <Card hover className="group relative overflow-hidden">
      {/* thumbnail / hover preview */}
      <div
        className="relative aspect-video w-full cursor-pointer overflow-hidden bg-black"
        onClick={onPreview}
        onMouseEnter={() => videoRef.current?.play().catch(() => {})}
        onMouseLeave={() => {
          videoRef.current?.pause();
          if (videoRef.current) videoRef.current.currentTime = 0;
        }}
      >
        {clip.preview_url ? (
          <video
            ref={videoRef}
            src={clip.preview_url}
            muted
            playsInline
            preload="metadata"
            className="h-full w-full object-contain"
          />
        ) : clip.thumbnail_url ? (
          <Image
            src={clip.thumbnail_url}
            alt={clip.title}
            fill
            className="object-cover"
            sizes="100vw"
            unoptimized
          />
        ) : (
          <div className="flex h-full items-center justify-center text-ink-500">no preview</div>
        )}
        <div className="absolute left-2 top-2">
          <Badge className={scoreBg(clip.score)}>{clip.score} virality</Badge>
        </div>
        <div className="absolute bottom-2 right-2 rounded-md bg-black/70 px-2 py-0.5 font-mono text-[11px] text-white">
          {fmtTime(clip.duration)}
        </div>
        <div className="absolute inset-0 flex items-center justify-center opacity-0 transition-opacity group-hover:opacity-100">
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-black/60 text-white backdrop-blur">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
              <path d="M4 2.5v11l9-5.5-9-5.5Z" />
            </svg>
          </span>
        </div>
      </div>

      <div className="p-4">
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <span className={`text-[13px] font-semibold ${scoreTone(clip.score)}`}>{clip.score}</span>
              <span className="font-mono text-[11px] text-ink-400">
                {fmtTime(clip.start)} – {fmtTime(clip.end)}
              </span>
            </div>
            <h3 className="mt-1 truncate text-[15px] font-semibold text-ink-100" title={clip.title}>
              {clip.title}
            </h3>
            <p className="mt-1 line-clamp-2 text-[13px] leading-relaxed text-ink-300">{clip.reason}</p>
          </div>
          <div onClick={(e) => e.stopPropagation()}>
            <Checkbox checked={selected} onChange={onSelect} />
          </div>
        </div>
        <div className="mt-4 flex items-center gap-2">
          <Link
            href={`/studio/clips/${clip.id}`}
            className="flex-1"
          >
            <Button size="sm" variant="secondary" className="w-full">
              Edit clip
            </Button>
          </Link>
          <Button size="sm" variant="ghost" onClick={onPreview}>
            Preview
          </Button>
        </div>
      </div>
    </Card>
  );
}

export function ResultsView({ project }: { project: Project }) {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [sort, setSort] = useState<"score" | "time">("score");
  const [preview, setPreview] = useState<Clip | null>(null);
  const [generating, setGenerating] = useState(false);

  const clips = useMemo(() => {
    const list = [...project.clips];
    if (sort === "score") list.sort((a, b) => b.score - a.score);
    else list.sort((a, b) => a.start - b.start);
    return list;
  }, [project.clips, sort]);

  async function generateMore() {
    setGenerating(true);
    try {
      const { job } = await api.generateMoreClips(project.id);
      void job;
      toast("ok", "Searching for more clips…");
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      toast("err", err ? err.message : "Couldn't start the search.");
    } finally {
      setGenerating(false);
    }
  }

  function toggle(clip: Clip) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(clip.id)) next.delete(clip.id);
      else next.add(clip.id);
      return next;
    });
  }

  return (
    <div className="animate-fade-up">
      <Toaster />
      {/* toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="truncate text-2xl font-bold tracking-tight text-white">{project.title}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-[13px] text-ink-400">
            <span>{project.clips.length} clips found</span>
            {project.duration !== null && <span>· {fmtTime(project.duration)}</span>}
            {project.has_audio && <span>· has audio</span>}
            {project.facecam?.detected && (
              <Badge tone="accent">facecam {Math.round(project.facecam.confidence * 100)}%</Badge>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {selected.size > 0 && (
            <span className="text-[13px] text-ink-300">{selected.size} selected</span>
          )}
          <div className="flex overflow-hidden rounded-lg ring-1 ring-inset ring-ink-600">
            {(["score", "time"] as const).map((s) => (
              <button
                key={s}
                onClick={() => setSort(s)}
                className={`px-3.5 py-2 text-[13px] font-medium transition-colors ${
                  sort === s ? "bg-ink-600 text-white" : "bg-ink-800 text-ink-300 hover:text-ink-100"
                }`}
              >
                {s === "score" ? "Top score" : "By time"}
              </button>
            ))}
          </div>
          <Button onClick={generateMore} disabled={generating}>
            {generating ? <Spinner size={14} /> : <PlusIcon />}
            Generate more
          </Button>
        </div>
      </div>

      {project.warnings.length > 0 && (
        <div className="mt-4 space-y-2">
          {project.warnings.map((w) => (
            <p key={w} className="rounded-lg border border-amber-500/25 bg-amber-500/10 px-4 py-2.5 text-[13px] text-amber-200">
              {w}
            </p>
          ))}
        </div>
      )}

      {/* clip grid */}
      {clips.length === 0 ? (
        <Card className="mt-8 p-12 text-center">
          <p className="text-ink-300">
            No clips yet. Try{" "}
            <Button size="sm" variant="ghost" onClick={generateMore} disabled={generating}>
              generating more clips
            </Button>{" "}
            or re-run the analysis.
          </p>
        </Card>
      ) : (
        <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {clips.map((c) => (
            <ClipCard
              key={c.id}
              clip={c}
              selected={selected.has(c.id)}
              onSelect={() => toggle(c)}
              onPreview={() => setPreview(c)}
            />
          ))}
        </div>
      )}

      {/* preview modal */}
      {preview && (
        <div
          className="fixed inset-0 z-40 flex items-center justify-center bg-black/80 p-6 backdrop-blur-sm"
          onClick={() => setPreview(null)}
        >
          <div
            className="w-full max-w-3xl overflow-hidden rounded-2xl border border-ink-700 bg-ink-900 shadow-card"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-ink-800 px-5 py-3">
              <div className="flex items-center gap-3">
                <Badge className={scoreBg(preview.score)}>{preview.score} virality</Badge>
                <span className="font-mono text-[12px] text-ink-400">
                  {fmtTime(preview.start)} – {fmtTime(preview.end)}
                </span>
              </div>
              <button
                onClick={() => setPreview(null)}
                className="rounded-md p-1.5 text-ink-400 transition-colors hover:bg-ink-700 hover:text-ink-100"
                aria-label="Close preview"
              >
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                  <path d="m3 3 10 10M13 3 3 13" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                </svg>
              </button>
            </div>
            <video
              src={preview.preview_url ?? undefined}
              poster={preview.thumbnail_url ?? undefined}
              controls
              autoPlay
              className="max-h-[62vh] w-full bg-black"
            />
            <div className="px-5 py-4">
              <h3 className="text-[15px] font-semibold text-ink-100">{preview.title}</h3>
              <p className="mt-1 text-[13px] leading-relaxed text-ink-300">{preview.reason}</p>
              <div className="mt-4 flex justify-end">
                <Link href={`/studio/clips/${preview.id}`}>
                  <Button size="sm">Open in editor</Button>
                </Link>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function PlusIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
      <path d="M7 2v10M2 7h10" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}
