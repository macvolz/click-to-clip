"use client";

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import type {
  CaptionSet,
  CaptionStyle,
  Clip,
  ExportOptions,
  Job,
  Project,
} from "@/lib/types";
import { fmtTime } from "@/lib/format";
import { Badge, Button, Card, ErrorCard, Spinner, Toaster, toast } from "@/components/ui";
import { Logo } from "@/components/logo";
import { Timeline } from "@/components/editor/Timeline";
import { CaptionsPanel, ExportPanel, LayoutPanel } from "@/components/editor/panels";

const DEFAULT_STYLE: CaptionStyle = {
  font_family: "Inter",
  font_size: 5,
  font_weight: 800,
  color: "#FFFFFF",
  outline_color: "#000000",
  shadow_color: "#000000",
  highlight_color: "#FFD500",
  outline: 2.5,
  shadow: 2,
  box: false,
  word_animation: true,
  position: 12,
};

type Box = { x: number; y: number; w: number; h: number };

function aspectRatio(a: string): number {
  return a === "9:16" ? 9 / 16 : a === "1:1" ? 1 : a === "4:5" ? 4 / 5 : 16 / 9;
}

function ClipEditorApp() {
  const { clipId } = useParams<{ clipId: string }>();
  const params = useSearchParams();
  const projectId = params.get("p");

  const [clip, setClip] = useState<Clip | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  // ---- editor state ---------------------------------------------------
  const [tab, setTab] = useState<"layout" | "captions" | "export">("layout");
  const [aspect, setAspect] = useState("9:16");
  const [layout, setLayout] = useState("original");
  const [quality, setQuality] = useState<"720" | "1080" | "original">("1080");
  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(0);
  const [facecamBox, setFacecamBox] = useState<Box | null>(null);
  const [facecamConfirmed, setFacecamConfirmed] = useState(false);
  const [editingBox, setEditingBox] = useState(false);
  const [splitRatio, setSplitRatio] = useState(0.4);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0.5, y: 0.5 });

  const [capsEnabled, setCapsEnabled] = useState(true);
  const [mode, setMode] = useState<"en" | "hinglish" | "hi">("hinglish");
  const [style, setStyle] = useState<CaptionStyle>(DEFAULT_STYLE);
  const [presets, setPresets] = useState<Record<string, CaptionStyle>>({});
  const [captions, setCaptions] = useState<CaptionSet | null>(null);

  const [exporting, setExporting] = useState(false);
  const [exportJob, setExportJob] = useState<Job | null>(null);
  const pollRef = useRef<number | null>(null);

  const videoRef = useRef<HTMLVideoElement>(null);
  const [time, setTime] = useState(0); // absolute source time of playhead
  const [playing, setPlaying] = useState(false);

  // ---- load ------------------------------------------------------------
  useEffect(() => {
    (async () => {
      try {
        if (!projectId) throw new Error("missing project id");
        const [c, p] = await Promise.all([api.getClip(clipId), api.getProject(projectId)]);
        setClip(c);
        setProject(p);
        setStart(c.start);
        setEnd(c.end);
        if (p.facecam?.detected && p.facecam.box) {
          setFacecamBox(p.facecam.box);
        }
      } catch (e) {
        setLoadError(e instanceof ApiError ? e.message : "Couldn't load this clip.");
      }
    })();
  }, [clipId, projectId]);

  useEffect(() => {
    api.presets().then((r) => setPresets(r.presets)).catch(() => {});
  }, []);

  // ---- captions (fetched per mode, cached server-side) -------------------
  useEffect(() => {
    if (!capsEnabled || !clip || !project?.transcript_available) {
      setCaptions(null);
      return;
    }
    let live = true;
    setCaptions(null);
    api.getCaptions(clip.id, mode).then((cs) => live && setCaptions(cs)).catch(() => {});
    return () => {
      live = false;
    };
  }, [clip, mode, capsEnabled, project?.transcript_available]);

  // ---- export polling ---------------------------------------------------
  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);
  useEffect(() => () => stopPolling(), [stopPolling]);

  async function onExport() {
    if (!clip || !project) return;
    setExporting(true);
    setExportJob(null);
    // shift face track to clip-relative (backend expects output-local time)
    const track = (project.facecam?.face_track ?? [])
      .map((p) => ({ t: Number((p.t - start).toFixed(3)), cx: p.cx }))
      .filter((p) => p.t > -0.05 && p.t < end - start + 0.05)
      .map((p) => ({ t: Math.max(0, p.t), cx: p.cx }));
    const options: ExportOptions = {
      aspect: aspect as ExportOptions["aspect"],
      layout: layout as ExportOptions["layout"],
      quality,
      start,
      end,
      captions: { enabled: capsEnabled, mode, style },
      zoom,
      pan,
      facecam_box: facecamConfirmed && facecamBox ? facecamBox : null,
      split_ratio: splitRatio,
      face_track: track,
    };
    try {
      const { job } = await api.exportClip(clip.id, options);
      setExportJob(job);
      pollRef.current = window.setInterval(async () => {
        try {
          const j = await api.getJob(job.id);
          setExportJob(j);
          if (j.status === "ready") {
            stopPolling();
            setExporting(false);
            const a = document.createElement("a");
            a.href = api.downloadUrl(clip.id, job.id);
            a.download = "";
            document.body.appendChild(a);
            a.click();
            a.remove();
            toast("ok", "Export downloaded");
          } else if (j.status === "failed") {
            stopPolling();
            setExporting(false);
            toast("err", j.error ?? "Export failed.");
          }
        } catch {
          stopPolling();
          setExporting(false);
          toast("err", "Lost connection while exporting.");
        }
      }, 1200);
    } catch (e) {
      setExporting(false);
      const err = e instanceof ApiError ? e : null;
      toast("err", err ? `${err.message} ${err.hint}` : "Couldn't start the export.");
    }
  }

  // ---- preview time ------------------------------------------------------
  const clipDur = clip ? Math.max(0.001, clip.end - clip.start) : 1;
  const trimOffset = clip ? Math.max(0, start - clip.start) : 0;

  const activeCaption = useMemo(() => {
    if (!captions || !clip) return null;
    const local = Math.max(0, time - clip.start) - trimOffset;
    const seg = captions.segments.find((s) => local >= s.start && local <= s.end + 0.05);
    return seg ?? null;
  }, [captions, time, clip, trimOffset]);

  // facecam box drag/resize
  const previewRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<{ kind: "move" | "resize"; sx: number; sy: number; box: Box } | null>(null);

  const startBoxDrag = (e: React.PointerEvent, kind: "move" | "resize") => {
    if (!facecamBox) return;
    e.stopPropagation();
    dragRef.current = { kind, sx: e.clientX, sy: e.clientY, box: facecamBox };
    const move = (ev: PointerEvent) => {
      const d = dragRef.current;
      const el = previewRef.current;
      if (!d || !el) return;
      const r = el.getBoundingClientRect();
      const dx = (ev.clientX - d.sx) / r.width;
      const dy = (ev.clientY - d.sy) / r.height;
      if (d.kind === "move") {
        setFacecamBox({
          x: Math.max(0, Math.min(1 - d.box.w, d.box.x + dx)),
          y: Math.max(0, Math.min(1 - d.box.h, d.box.y + dy)),
          w: d.box.w,
          h: d.box.h,
        });
      } else {
        setFacecamBox({
          x: d.box.x,
          y: d.box.y,
          w: Math.max(0.05, Math.min(1 - d.box.x, d.box.w + dx)),
          h: Math.max(0.05, Math.min(1 - d.box.y, d.box.h + dy)),
        });
      }
    };
    const up = () => {
      dragRef.current = null;
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  // ---- render ------------------------------------------------------------
  if (loadError) {
    return (
      <div className="flex min-h-screen items-center justify-center px-6">
        <div className="w-full max-w-md">
          <ErrorCard title="Clip not found" message={loadError} />
          <div className="mt-4 text-center">
            <Link href="/studio">
              <Button variant="ghost" size="sm">Back to studio</Button>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (!clip || !project) {
    return (
      <div className="flex min-h-screen items-center justify-center text-ink-300">
        <Spinner size={22} /> Loading clip…
      </div>
    );
  }

  const ar = aspectRatio(aspect);
  const box = facecamConfirmed || editingBox ? facecamBox : null;

  return (
    <div className="min-h-screen">
      <Toaster />
      {/* header */}
      <header className="sticky top-0 z-30 border-b border-ink-800/80 bg-ink-950/80 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-[1400px] items-center justify-between gap-4 px-6">
          <div className="flex min-w-0 items-center gap-3">
            <Link href="/" aria-label="Home"><Logo size={22} /></Link>
            <span className="text-ink-600">/</span>
            <Link href={`/studio?p=${project.id}`} className="text-[13px] text-ink-300 hover:text-ink-100">
              {project.title}
            </Link>
            <span className="text-ink-600">/</span>
            <span className="truncate text-[13px] font-medium text-ink-100">{clip.title}</span>
          </div>
          <div className="flex items-center gap-2">
            <Badge className={clip.score >= 60 ? "bg-accent/15 text-[#B0A5FF] ring-accent/40" : "bg-ink-700/70 text-ink-200 ring-ink-500/40"}>
              {clip.score} virality
            </Badge>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-[1400px] gap-6 px-6 py-6 lg:grid-cols-[1fr_360px]">
        {/* ---------------- left: preview + timeline ---------------- */}
        <div className="min-w-0">
          <div
            ref={previewRef}
            className="relative mx-auto w-full overflow-hidden rounded-xl bg-black ring-1 ring-ink-700"
            style={{ aspectRatio: ar, maxHeight: "64vh" }}
          >
            {clip.preview_url ? (
              <video
                ref={videoRef}
                src={clip.preview_url}
                muted
                playsInline
                loop
                className="h-full w-full object-cover"
                style={{
                  transform: zoom > 1.01 ? `scale(${zoom})` : undefined,
                  transformOrigin: `${pan.x * 100}% ${pan.y * 100}%`,
                }}
                onTimeUpdate={(e) => {
                  const v = e.currentTarget;
                  setTime(clip.start + v.currentTime);
                  setPlaying(!v.paused);
                }}
                onPlay={() => setPlaying(true)}
                onPause={() => setPlaying(false)}
              />
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-ink-400">
                No preview available
              </div>
            )}

            {/* facecam box overlay */}
            {box && (
              <div
                className={`absolute cursor-move touch-none ${editingBox ? "z-20 border-2 border-accent bg-accent/10" : "border border-accent/70 bg-accent/5"}`}
                style={{
                  left: `${box.x * 100}%`,
                  top: `${box.y * 100}%`,
                  width: `${box.w * 100}%`,
                  height: `${box.h * 100}%`,
                }}
                onPointerDown={(e) => editingBox && startBoxDrag(e, "move")}
              >
                {editingBox && (
                  <>
                    <span className="absolute left-1 top-1 rounded bg-accent px-1.5 py-0.5 text-[10px] font-semibold text-white">
                      facecam
                    </span>
                    <div
                      onPointerDown={(e) => startBoxDrag(e, "resize")}
                      className="absolute -bottom-1.5 -right-1.5 h-4 w-4 cursor-nwse-resize rounded-sm bg-accent"
                    />
                  </>
                )}
              </div>
            )}

            {/* smart tracking indicator */}
            {layout === "smart" && project.facecam?.detected && (
              <div className="pointer-events-none absolute left-1/2 top-3 -translate-x-1/2">
                <span className="rounded-full bg-black/60 px-3 py-1 text-[11px] font-medium text-white backdrop-blur">
                  ● smart tracking on
                </span>
              </div>
            )}

            {/* caption overlay (styled preview) */}
            {capsEnabled && activeCaption && (
              <div
                className="pointer-events-none absolute inset-x-0 flex justify-center"
                style={{
                  bottom: `${(style.position / 100) * 100 * 0.6}%`,
                  containerType: "inline-size",
                }}
              >
                <div
                  className="px-4 py-1 text-center"
                  style={{
                    fontFamily: `"${style.font_family}", sans-serif`,
                    fontSize: `${style.font_size}cqw`,
                    fontWeight: style.font_weight,
                    color: style.color,
                    lineHeight: 1.15,
                    background: style.box ? "rgba(0,0,0,0.55)" : "transparent",
                    borderRadius: style.box ? 8 : undefined,
                    textShadow:
                      style.outline > 0
                        ? `0 ${style.outline * 0.4}px ${style.outline * 0.8}px ${style.outline_color}, 0 0 ${style.outline * 2}px ${style.outline_color}`
                        : `0 ${style.shadow * 0.5}px ${style.shadow}px ${style.shadow_color}`,
                  }}
                >
                  {style.word_animation ? (
                    activeCaption.words.map((w, i) => {
                      const active = time - clip.start - trimOffset >= w.start && time - clip.start - trimOffset < w.end;
                      return (
                        <span
                          key={i}
                          style={{
                            background: active ? style.highlight_color : "transparent",
                            color: active ? "#111" : style.color,
                            borderRadius: 4,
                            padding: "0 0.08em",
                            transition: "background 80ms",
                          }}
                        >
                          {w.w}{" "}
                        </span>
                      );
                    })
                  ) : (
                    activeCaption.text
                  )}
                </div>
              </div>
            )}

            {/* play controls */}
            <div className="absolute inset-x-0 bottom-0 flex items-center justify-between bg-gradient-to-t from-black/70 to-transparent px-4 pb-2.5 pt-8">
              <button
                onClick={() => {
                  const v = videoRef.current;
                  if (!v) return;
                  if (v.paused) v.play().catch(() => {});
                  else v.pause();
                }}
                className="flex h-9 w-9 items-center justify-center rounded-full bg-white/15 text-white backdrop-blur transition-colors hover:bg-white/25"
                aria-label={playing ? "Pause" : "Play"}
              >
                {playing ? (
                  <svg width="13" height="13" viewBox="0 0 12 12" fill="currentColor">
                    <rect x="1.5" y="1" width="3" height="10" rx="1" />
                    <rect x="7.5" y="1" width="3" height="10" rx="1" />
                  </svg>
                ) : (
                  <svg width="13" height="13" viewBox="0 0 12 12" fill="currentColor">
                    <path d="M2.5 1.2v9.6L11 6 2.5 1.2Z" />
                  </svg>
                )}
              </button>
              <span className="font-mono text-[11px] text-white/80">
                {fmtTime(time - clip.start)} / {fmtTime(clipDur)}
              </span>
            </div>
          </div>

          <p className="mt-2 text-center text-[12px] text-ink-500">
            Live preview is an approximation — the final render applies these settings server-side.
          </p>

          {/* timeline */}
          <div className="mt-4">
            <Timeline
              baseStart={clip.start}
              baseEnd={clip.end}
              start={start}
              end={end}
              time={time}
              onChange={(s, e) => {
                setStart(s);
                setEnd(e);
              }}
            />
          </div>

          <Card className="mt-4 p-4">
            <h3 className="text-[15px] font-semibold text-ink-100">{clip.title}</h3>
            <p className="mt-1 text-[13px] leading-relaxed text-ink-300">{clip.reason}</p>
            <div className="mt-3 flex flex-wrap gap-2 text-[12px] text-ink-400">
              <Badge>clip {clip.index + 1}</Badge>
              <Badge>{fmtTime(clip.start)} – {fmtTime(clip.end)}</Badge>
              {clip.has_transcript && <Badge tone="green">has speech</Badge>}
            </div>
          </Card>
        </div>

        {/* ---------------- right: panels ---------------- */}
        <div className="lg:sticky lg:top-20 lg:self-start">
          <div className="flex overflow-hidden rounded-lg ring-1 ring-inset ring-ink-600">
            {(
              [
                ["layout", "Layout"],
                ["captions", "Captions"],
                ["export", "Export"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={`flex-1 px-3 py-2.5 text-[13px] font-medium transition-colors ${
                  tab === key ? "bg-ink-600 text-white" : "bg-ink-800 text-ink-300 hover:text-ink-100"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <Card className="mt-3 max-h-[calc(100vh-160px)] overflow-y-auto rounded-tl-none">
            {tab === "layout" && (
              <LayoutPanel
                project={project}
                options={{
                  aspect: aspect as ExportOptions["aspect"],
                  layout: layout as ExportOptions["layout"],
                  quality,
                  captions: { enabled: capsEnabled, mode, style },
                  zoom,
                  pan,
                  facecam_box: facecamBox,
                  split_ratio: splitRatio,
                }}
                facecamConfirmed={facecamConfirmed}
                onChange={(patch) => {
                  if (patch.aspect) setAspect(patch.aspect);
                  if (patch.layout) setLayout(patch.layout);
                  if (patch.split_ratio) setSplitRatio(patch.split_ratio);
                  if (patch.zoom) setZoom(patch.zoom);
                  if (patch.pan) setPan(patch.pan);
                }}
                onConfirmFacecam={() => {
                  setFacecamConfirmed(true);
                  setEditingBox(false);
                  toast("ok", "Facecam region confirmed");
                }}
                onResetFacecam={() => setFacecamConfirmed(false)}
                onEditFacecam={() => setEditingBox(true)}
              />
            )}

            {tab === "captions" && (
              <CaptionsPanel
                enabled={capsEnabled}
                mode={mode}
                style={style}
                presets={presets}
                captions={captions}
                onToggle={setCapsEnabled}
                onMode={setMode}
                onStyle={(patch) => setStyle((s) => ({ ...s, ...patch }))}
                onApplyPreset={(key) => {
                  const p = presets[key];
                  if (p) setStyle({ ...DEFAULT_STYLE, ...p });
                }}
              />
            )}

            {tab === "export" && (
              <ExportPanel
                quality={quality}
                onQuality={setQuality}
                exporting={exporting}
                exportJob={exportJob}
                onExport={onExport}
                onDownload={(fmt) => toast("ok", `${fmt.toUpperCase()} download started`)}
                downloads={{
                  srt: api.captionFileUrl(clip.id, "srt", mode),
                  vtt: api.captionFileUrl(clip.id, "vtt", mode),
                  json: api.captionFileUrl(clip.id, "json", mode),
                  project: api.projectJsonUrl(project.id),
                }}
                projectName={project.title}
              />
            )}
          </Card>
        </div>
      </main>
    </div>
  );
}

export default function ClipEditorPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center text-sm text-ink-400">
          <Spinner size={20} /> Loading editor…
        </div>
      }
    >
      <ClipEditorApp />
    </Suspense>
  );
}
