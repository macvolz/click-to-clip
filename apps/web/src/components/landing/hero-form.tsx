"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { Button } from "@/components/ui";

export function HeroForm() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState<"analyze" | "upload" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  async function onAnalyze(e: React.FormEvent) {
    e.preventDefault();
    if (!url.trim() || busy) return;
    setBusy("analyze");
    setError(null);
    try {
      await api.validateSource(url.trim());
      router.push(`/studio?url=${encodeURIComponent(url.trim())}`);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `${err.message} ${err.hint}`
          : "Something went wrong. Please try again.",
      );
      setBusy(null);
    }
  }

  async function onUpload(file: File) {
    if (busy) return;
    setBusy("upload");
    setError(null);
    try {
      const { id } = await api.createProject(file.name.replace(/\.[^.]+$/, ""));
      await api.uploadVideo(id, file);
      router.push(`/studio?p=${id}`);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `${err.message} ${err.hint}`
          : "Upload failed. Please try again.",
      );
      setBusy(null);
    }
  }

  return (
    <div className="mx-auto w-full max-w-2xl">
      <form
        onSubmit={onAnalyze}
        className="flex flex-col gap-3 rounded-2xl border border-ink-700/80 bg-ink-850/90 p-3 shadow-card backdrop-blur sm:flex-row sm:items-center"
      >
        <div className="flex flex-1 items-center gap-3 px-2">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" className="shrink-0 text-ink-400">
            <path d="M10 14a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 10a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="Paste your YouTube video or stream link…"
            className="h-11 w-full bg-transparent text-[15px] text-ink-100 placeholder:text-ink-400 focus:outline-none"
            spellCheck={false}
          />
        </div>
        <div className="flex items-center gap-2">
          <Button type="submit" variant="primary" size="lg" disabled={busy !== null || !url.trim()} className="flex-1 sm:flex-none">
            {busy === "analyze" ? "Checking…" : "Analyze Video"}
          </Button>
          <Button
            variant="secondary"
            size="lg"
            onClick={() => fileRef.current?.click()}
            disabled={busy !== null}
            className="flex-1 sm:flex-none"
          >
            {busy === "upload" ? "Uploading…" : "Upload Video"}
          </Button>
          <input
            ref={fileRef}
            type="file"
            accept="video/*,.mp4,.mov,.mkv,.webm"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUpload(f);
              e.target.value = "";
            }}
          />
        </div>
      </form>
      {error && (
        <p className="mt-3 animate-fade-up rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-[13px] text-red-200">
          {error}
        </p>
      )}
      <p className="mt-3 text-center text-[13px] text-ink-400">
        Works with videos you own or are authorized to process — files stay on your server.
      </p>
    </div>
  );
}
