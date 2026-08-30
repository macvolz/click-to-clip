"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import type { Job, Project, SourceInfo } from "@/lib/types";
import { Logo } from "@/components/logo";
import { Button, Card, ErrorCard, Toaster, toast } from "@/components/ui";
import { SourceStep } from "@/components/studio/SourceStep";
import { ProcessingView } from "@/components/studio/ProcessingView";
import { ResultsView } from "@/components/studio/ResultsView";

type Stage =
  | { name: "source" }
  | { name: "processing"; project: Project; job: Job }
  | { name: "results"; project: Project }
  | { name: "error"; title: string; message: string; hint?: string; projectId?: string; project?: Project; job?: Job };

function StudioApp() {
  const params = useSearchParams();
  const urlParam = params.get("url");
  const pParam = params.get("p");

  const [stage, setStage] = useState<Stage>({ name: "source" });
  const [source, setSource] = useState<SourceInfo | null>(null);
  const [sourceError, setSourceError] = useState<string | null>(null);
  const [sourceBusy, setSourceBusy] = useState(false);
  const pollRef = useRef<number | null>(null);

  // ---- polling -------------------------------------------------------
  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const pollJob = useCallback(
    (projectId: string, jobId: string, kind: "analysis" | "more_clips" | "export") => {
      stopPolling();
      pollRef.current = window.setInterval(async () => {
        try {
          const job = await api.getJob(jobId);
          if (job.status === "running" || job.status === "queued") {
            if (kind === "analysis") {
              const project = await api.getProject(projectId);
              setStage((s) =>
                s.name === "processing" && s.job.id === jobId
                  ? { name: "processing", project, job }
                  : s,
              );
            }
            return;
          }
          stopPolling();
          const project = await api.getProject(projectId);
          if (job.status === "ready") {
            setStage({ name: "results", project });
            if (kind !== "analysis") toast("ok", "Clips updated");
          } else {
            setStage({
              name: "error",
              title: kind === "analysis" ? "Analysis failed" : "Something went wrong",
              message: job.error ?? "The job failed.",
              hint: job.detail ?? undefined,
              projectId,
              project,
              job,
            });
          }
        } catch (e) {
          stopPolling();
          const msg = e instanceof ApiError ? e.message : "Lost connection to the server.";
          setStage({ name: "error", title: "Connection problem", message: msg, hint: "Check that the API service is running, then retry." });
        }
      }, 1000);
    },
    [stopPolling],
  );

  useEffect(() => () => stopPolling(), [stopPolling]);

  // ---- initial routing from ?url / ?p --------------------------------
  useEffect(() => {
    if (pParam) {
      (async () => {
        try {
          const project = await api.getProject(pParam);
          const job = project.job;
          if (job && (job.status === "running" || job.status === "queued")) {
            setStage({ name: "processing", project, job });
            pollJob(project.id, job.id, "analysis");
          } else if (job?.status === "failed") {
            setStage({
              name: "error",
              title: "Analysis failed",
              message: job.error ?? "The analysis job failed.",
              hint: job.detail ?? undefined,
              projectId: project.id,
              project,
              job,
            });
          } else {
            setStage({ name: "results", project });
          }
        } catch (e) {
          setStage({
            name: "error",
            title: "Couldn't load that project",
            message: e instanceof ApiError ? e.message : "Unknown error",
            hint: "It may have been deleted.",
          });
        }
      })();
    } else if (urlParam) {
      (async () => {
        setSourceBusy(true);
        setSourceError(null);
        try {
          const info = await api.validateSource(urlParam);
          setSource(info);
        } catch (e) {
          setSourceError(
            e instanceof ApiError ? `${e.message} ${e.hint}` : "Couldn't validate that link.",
          );
        } finally {
          setSourceBusy(false);
        }
      })();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---- actions --------------------------------------------------------
  async function onUrlSubmitted(url: string) {
    setSourceBusy(true);
    setSourceError(null);
    setSource(null);
    try {
      const info = await api.validateSource(url);
      setSource(info);
    } catch (e) {
      setSourceError(e instanceof ApiError ? `${e.message} ${e.hint}` : "Couldn't validate that link.");
    } finally {
      setSourceBusy(false);
    }
  }

  async function onFileSelected(file: File, existingUrl: string | null) {
    try {
      const title = existingUrl ? "" : file.name.replace(/\.[^.]+$/, "");
      const { id } = await api.createProject(title);
      if (existingUrl) await api.attachSourceUrl(id, existingUrl);
      const up = await api.uploadVideo(id, file);
      setSource(null);
      setStage({ name: "processing", project: up.project, job: up.job });
      pollJob(id, up.job.id, "analysis");
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      toast("err", err ? err.message : "Upload failed.");
    }
  }

  async function onRetry() {
    if (stage.name !== "error" || !stage.job || !stage.projectId) return;
    try {
      const job = await api.retryJob(stage.job.id);
      const project = await api.getProject(stage.projectId);
      setStage({ name: "processing", project, job });
      pollJob(stage.projectId, job.id, "analysis");
    } catch {
      toast("err", "Couldn't retry the job.");
    }
  }

  return (
    <div className="min-h-screen">
      <Toaster />
      <header className="sticky top-0 z-30 border-b border-ink-800/80 bg-ink-950/80 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-6">
          <Link href="/" aria-label="Home">
            <Logo size={24} />
          </Link>
          <div className="flex items-center gap-3 text-sm">
            <Link href="/" className="text-ink-300 transition-colors hover:text-ink-100">
              Home
            </Link>
            <span className="text-ink-600">/</span>
            <span className="font-medium text-ink-200">Studio</span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-10">
        {stage.name === "source" && (
          <SourceStep
            source={source}
            sourceError={sourceError}
            busy={sourceBusy}
            onUrlSubmitted={onUrlSubmitted}
            onFileSelected={onFileSelected}
            existingUrl={source?.url ?? null}
          />
        )}

        {stage.name === "processing" && (
          <ProcessingView project={stage.project} job={stage.job} />
        )}

        {stage.name === "results" && <ResultsView project={stage.project} />}

        {stage.name === "error" && (
          <div className="mx-auto max-w-xl">
            <ErrorCard
              title={stage.title}
              message={stage.message}
              hint={stage.hint}
              onRetry={stage.job ? onRetry : undefined}
            />
            {stage.project && (
              <div className="mt-4 text-center">
                <Button variant="ghost" size="sm" onClick={() => setStage({ name: "results", project: stage.project! })}>
                  Back to project
                </Button>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

export default function StudioPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center text-sm text-ink-400">
          Loading studio…
        </div>
      }
    >
      <StudioApp />
    </Suspense>
  );
}
