"use client";

import { useRef, useState } from "react";
import type { SourceInfo } from "@/lib/types";
import { Badge, Button, Card } from "@/components/ui";
import { fmtTime } from "@/lib/format";

export function SourceStep({
  source,
  sourceError,
  busy,
  onUrlSubmitted,
  onFileSelected,
  existingUrl,
}: {
  source: SourceInfo | null;
  sourceError: string | null;
  busy: boolean;
  onUrlSubmitted: (url: string) => void;
  onFileSelected: (file: File, existingUrl: string | null) => void;
  existingUrl: string | null;
}) {
  const [url, setUrl] = useState(existingUrl ?? "");
  const [dragging, setDragging] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  return (
    <div className="animate-fade-up mx-auto max-w-2xl">
      <div className="text-center">
        <h1 className="text-3xl font-bold tracking-tight text-white">
          {source ? "Almost there" : "Start a new project"}
        </h1>
        <p className="mt-2 text-ink-300">
          {source
            ? "This link is ready. To keep everything fast and private, upload the file that corresponds to it."
            : "Paste a link or drop a video file. Only content you own or are authorized to process."}
        </p>
      </div>

      {/* source info card (after URL validation) */}
      {source && (
        <Card className="mt-8 p-5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="accent">{source.provider}</Badge>
            {source.duration !== null && <Badge>{fmtTime(source.duration)}</Badge>}
            {source.requires_file && <Badge tone="amber">file upload required</Badge>}
          </div>
          <div className="mt-3 text-[15px] font-semibold text-ink-100">{source.title}</div>
          {source.author && <div className="mt-0.5 text-sm text-ink-300">{source.author}</div>}
          {source.policy_note && (
            <p className="mt-3 rounded-lg border border-amber-500/25 bg-amber-500/10 px-3.5 py-2.5 text-[13px] leading-relaxed text-amber-200">
              {source.policy_note}
            </p>
          )}
          {source.warnings.map((w) => (
            <p key={w} className="mt-2 text-[13px] text-ink-300">
              ⚠ {w}
            </p>
          ))}
        </Card>
      )}

      {/* URL input (hidden once a source is resolved) */}
      {!source && (
        <form
          className="mt-8 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (url.trim()) onUrlSubmitted(url.trim());
          }}
        >
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://youtube.com/watch?v=…"
            spellCheck={false}
            className="h-12 flex-1 rounded-xl border border-ink-700 bg-ink-850 px-4 text-[15px] text-ink-100 placeholder:text-ink-400 focus:border-accent focus:outline-none"
          />
          <Button type="submit" size="lg" disabled={busy || !url.trim()}>
            {busy ? "Checking…" : "Check link"}
          </Button>
        </form>
      )}
      {sourceError && !source && (
        <p className="mt-3 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-[13px] text-red-200">
          {sourceError}
        </p>
      )}

      {/* dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          const f = e.dataTransfer.files?.[0];
          if (f) onFileSelected(f, source?.url ?? null);
        }}
        onClick={() => fileRef.current?.click()}
        className={`mt-6 cursor-pointer rounded-2xl border-2 border-dashed p-10 text-center transition-colors ${
          dragging
            ? "border-accent bg-accent/10"
            : "border-ink-600 hover:border-ink-400 hover:bg-ink-850/60"
        }`}
      >
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-ink-700/70 text-ink-200">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
            <path d="M12 16V4m0 0 4 4m-4-4-4 4M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
        <p className="mt-4 text-[15px] font-medium text-ink-100">
          {source ? "Upload the video file" : "Drag & drop your video, or click to browse"}
        </p>
        <p className="mt-1 text-[13px] text-ink-400">MP4, MOV, MKV, WebM — processed entirely on your server</p>
        <input
          ref={fileRef}
          type="file"
          accept="video/*,.mp4,.mov,.mkv,.webm"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onFileSelected(f, source?.url ?? null);
            e.target.value = "";
          }}
        />
      </div>
    </div>
  );
}
