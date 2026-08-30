"use client";

import type {
  CaptionSet,
  CaptionStyle,
  ExportOptions,
  Job,
  Project,
} from "@/lib/types";
import { Button, Spinner } from "@/components/ui";

/* ------------------------------------------------------------------ */
/* Shared bits                                                         */
/* ------------------------------------------------------------------ */

function Section({ title, children, hint }: { title: string; children: React.ReactNode; hint?: string }) {
  return (
    <div className="border-b border-ink-800 px-5 py-5">
      <div className="flex items-baseline justify-between">
        <h3 className="text-[13px] font-semibold uppercase tracking-wider text-ink-300">{title}</h3>
      </div>
      <div className="mt-3">{children}</div>
      {hint && <p className="mt-3 text-[12px] leading-relaxed text-ink-400">{hint}</p>}
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="mb-4 flex items-center justify-between gap-4">
      <span className="text-[13px] text-ink-200">{label}</span>
      {children}
    </div>
  );
}

function Segmented<T extends string>({
  value,
  onChange,
  options,
}: {
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string; icon?: React.ReactNode }[];
}) {
  return (
    <div className="flex overflow-hidden rounded-lg ring-1 ring-inset ring-ink-600">
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          className={`flex flex-1 items-center justify-center gap-1.5 px-2.5 py-2 text-[13px] font-medium transition-colors ${
            value === o.value ? "bg-ink-600 text-white" : "bg-ink-800 text-ink-300 hover:text-ink-100"
          }`}
        >
          {o.icon}
          {o.label}
        </button>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Layout panel                                                        */
/* ------------------------------------------------------------------ */

const ASPECTS = [
  { value: "16:9", label: "16:9", w: 18, h: 10 },
  { value: "9:16", label: "9:16", w: 10, h: 18 },
  { value: "1:1", label: "1:1", w: 14, h: 14 },
  { value: "4:5", label: "4:5", w: 12, h: 15 },
] as const;

export function LayoutPanel({
  project,
  options,
  facecamConfirmed,
  onChange,
  onConfirmFacecam,
  onResetFacecam,
  onEditFacecam,
}: {
  project: Project;
  options: ExportOptions;
  facecamConfirmed: boolean;
  onChange: (patch: Partial<ExportOptions>) => void;
  onConfirmFacecam: () => void;
  onResetFacecam: () => void;
  onEditFacecam: () => void;
}) {
  const face = project.facecam;
  const vertical = options.aspect === "9:16" || options.aspect === "4:5";
  const layouts: { value: ExportOptions["layout"]; label: string; disabled: boolean }[] = [
    { value: "original", label: "Original", disabled: false },
    { value: "smart", label: "Smart", disabled: !face?.detected },
    { value: "facecam_top", label: "Facecam top", disabled: !facecamConfirmed },
    { value: "gameplay_top", label: "Gameplay top", disabled: !facecamConfirmed },
    { value: "split", label: "Split", disabled: !facecamConfirmed },
  ];
  const current = layouts.find((l) => l.value === options.layout) ?? layouts[0];

  return (
    <div>
      <Section title="Aspect ratio">
        <div className="grid grid-cols-4 gap-2">
          {ASPECTS.map((a) => (
            <button
              key={a.value}
              onClick={() => onChange({ aspect: a.value, layout: a.value === "16:9" && options.layout !== "original" ? "original" : options.layout })}
              className={`flex flex-col items-center gap-1.5 rounded-lg border px-2 py-2.5 transition-colors ${
                options.aspect === a.value
                  ? "border-accent bg-accent/10 text-white"
                  : "border-ink-600 bg-ink-800 text-ink-300 hover:border-ink-500"
              }`}
            >
              <span
                className={`rounded-[3px] ring-1 ${options.aspect === a.value ? "ring-accent" : "ring-ink-400"}`}
                style={{ width: a.w, height: a.h }}
              />
              <span className="text-[11px] font-medium">{a.label}</span>
            </button>
          ))}
        </div>
        {!vertical && (
          <p className="mt-2 text-[12px] text-ink-400">
            For Shorts/TikTok/Reels use 9:16 — the rest are great for landscape platforms.
          </p>
        )}
      </Section>

      <Section
        title="Layout"
        hint="Smart = face-tracking crop that keeps the subject centered. Facecam layouts need a confirmed region below."
      >
        <div className="space-y-1.5">
          {layouts.map((l) => (
            <button
              key={l.value}
              disabled={l.disabled}
              onClick={() => onChange({ layout: l.value })}
              className={`flex w-full items-center justify-between rounded-lg border px-3.5 py-2.5 text-left text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
                options.layout === l.value
                  ? "border-accent bg-accent/10 text-white"
                  : "border-ink-600 bg-ink-800 text-ink-300 hover:border-ink-500"
              }`}
            >
              {l.label}
              {options.layout === l.value && (
                <svg width="13" height="13" viewBox="0 0 10 10" fill="none">
                  <path d="M1.5 5.5L4 8L8.5 2" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
                </svg>
              )}
            </button>
          ))}
        </div>
        {current.disabled && (
          <p className="mt-2 text-[12px] text-amber-300">Confirm the facecam region below to enable this layout.</p>
        )}
      </Section>

      <Section title="Facecam region" hint={face?.note}>
        {face?.detected ? (
          <div className="space-y-3">
            <div className="flex items-center gap-3 rounded-lg bg-ink-800 px-3.5 py-3 ring-1 ring-inset ring-ink-600">
              <div className="flex-1">
                <div className="text-[13px] font-medium text-ink-100">
                  Facecam detected · {Math.round(face.confidence * 100)}% confidence
                </div>
                <div className="mt-0.5 text-[12px] text-ink-400">{face.method}</div>
              </div>
              <Button size="sm" variant={facecamConfirmed ? "ghost" : "primary"} onClick={facecamConfirmed ? onResetFacecam : onConfirmFacecam}>
                {facecamConfirmed ? "Reset" : "Confirm"}
              </Button>
            </div>
            <Button size="sm" variant="secondary" onClick={onEditFacecam} className="w-full">
              Adjust region manually
            </Button>
          </div>
        ) : (
          <div className="rounded-lg bg-ink-800 px-3.5 py-3 text-[13px] text-ink-300 ring-1 ring-inset ring-ink-600">
            No facecam detected in this video{face?.note ? ` — ${face.note}` : "."} Smart tracking and
            facecam layouts are unavailable; original crop works for any aspect.
          </div>
        )}
      </Section>

      {options.layout === "split" && (
        <Section title="Split balance">
          <Row label="Facecam width">
            <span className="font-mono text-[12px] text-ink-300">{Math.round((options.split_ratio ?? 0.4) * 100)}%</span>
          </Row>
          <input
            type="range"
            min={0.25}
            max={0.6}
            step={0.05}
            value={options.split_ratio ?? 0.4}
            onChange={(e) => onChange({ split_ratio: Number(e.target.value) })}
          />
        </Section>
      )}

      <Section title="Manual crop">
        <Row label="Zoom">
          <span className="font-mono text-[12px] text-ink-300">{(options.zoom ?? 1).toFixed(2)}×</span>
        </Row>
        <input
          type="range"
          min={1}
          max={2}
          step={0.05}
          value={options.zoom ?? 1}
          onChange={(e) => onChange({ zoom: Number(e.target.value) })}
        />
        <div className="mt-3 grid grid-cols-2 gap-3">
          <div>
            <Row label="Pan X">
              <span className="font-mono text-[12px] text-ink-300">{Math.round((options.pan?.x ?? 0.5) * 100)}%</span>
            </Row>
            <input
              type="range"
              min={0.1}
              max={0.9}
              step={0.05}
              value={options.pan?.x ?? 0.5}
              onChange={(e) => onChange({ pan: { x: Number(e.target.value), y: options.pan?.y ?? 0.5 } })}
            />
          </div>
          <div>
            <Row label="Pan Y">
              <span className="font-mono text-[12px] text-ink-300">{Math.round((options.pan?.y ?? 0.5) * 100)}%</span>
            </Row>
            <input
              type="range"
              min={0.1}
              max={0.9}
              step={0.05}
              value={options.pan?.y ?? 0.5}
              onChange={(e) => onChange({ pan: { x: options.pan?.x ?? 0.5, y: Number(e.target.value) } })}
            />
          </div>
        </div>
      </Section>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Captions panel                                                      */
/* ------------------------------------------------------------------ */

const MODES = [
  { value: "en", label: "English" },
  { value: "hinglish", label: "Hinglish" },
  { value: "hi", label: "Hindi (हिंदी)" },
] as const;

export function CaptionsPanel({
  enabled,
  mode,
  style,
  presets,
  captions,
  onToggle,
  onMode,
  onStyle,
  onApplyPreset,
}: {
  enabled: boolean;
  mode: "en" | "hinglish" | "hi";
  style: CaptionStyle;
  presets: Record<string, CaptionStyle>;
  captions: CaptionSet | null;
  onToggle: (v: boolean) => void;
  onMode: (m: "en" | "hinglish" | "hi") => void;
  onStyle: (patch: Partial<CaptionStyle>) => void;
  onApplyPreset: (key: string) => void;
}) {
  return (
    <div>
      <Section title="Captions">
        <label className="flex cursor-pointer items-center justify-between">
          <span className="text-[13px] text-ink-200">Burn captions into the export</span>
          <button
            onClick={() => onToggle(!enabled)}
            className={`relative h-6 w-11 rounded-full transition-colors ${enabled ? "bg-accent" : "bg-ink-600"}`}
            aria-label="Toggle captions"
          >
            <span
              className={`absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all ${enabled ? "left-[22px]" : "left-0.5"}`}
            />
          </button>
        </label>
        {!enabled && (
          <p className="mt-2 text-[12px] text-ink-400">
            Captions stay editable until export — you can export the video without them.
          </p>
        )}
      </Section>

      {enabled && (
        <>
          <Section title="Language">
            <Segmented value={mode} onChange={onMode} options={MODES.map((m) => ({ value: m.value, label: m.label }))} />
            {captions && <p className="mt-3 text-[12px] leading-relaxed text-ink-400">{captions.note}</p>}
          </Section>

          <Section title="Presets">
            <div className="flex flex-wrap gap-2">
              {Object.entries(presets).map(([key, s]) => (
                <button
                  key={key}
                  onClick={() => onApplyPreset(key)}
                  className="group rounded-lg border border-ink-600 bg-ink-800 px-3 py-2 text-left transition-colors hover:border-ink-400"
                >
                  <div className="text-[12px] font-medium capitalize text-ink-200">{key.replace(/_/g, " ")}</div>
                  <div className="mt-1.5 rounded bg-black/50 px-2 py-1" style={{ background: s.box ? s.highlight_color + "33" : "transparent" }}>
                    <span
                      className="text-[13px] font-bold leading-none"
                      style={{
                        color: s.color,
                        textShadow: `0 0 6px ${s.outline_color}, 0 0 6px ${s.outline_color}`,
                      }}
                    >
                      Sample text
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </Section>

          <Section title="Style">
            <Row label="Font">
              <select
                value={style.font_family}
                onChange={(e) => onStyle({ font_family: e.target.value })}
                className="h-9 rounded-lg border border-ink-600 bg-ink-800 px-2.5 text-[13px] text-ink-100 focus:border-accent focus:outline-none"
              >
                <option value="Inter">Inter</option>
                <option value="Noto Sans Devanagari">Noto Sans Devanagari</option>
              </select>
            </Row>
            <Row label="Size">
              <span className="font-mono text-[12px] text-ink-300">{style.font_size.toFixed(1)}</span>
            </Row>
            <input type="range" min={3} max={9} step={0.5} value={style.font_size} onChange={(e) => onStyle({ font_size: Number(e.target.value) })} />
            <div className="mt-4">
              <Row label="Weight">
                <select
                  value={style.font_weight}
                  onChange={(e) => onStyle({ font_weight: Number(e.target.value) })}
                  className="h-9 rounded-lg border border-ink-600 bg-ink-800 px-2.5 text-[13px] text-ink-100 focus:border-accent focus:outline-none"
                >
                  <option value={500}>Medium</option>
                  <option value={700}>Bold</option>
                  <option value={800}>Extra bold</option>
                </select>
              </Row>
            </div>
            <div className="mt-1 grid grid-cols-2 gap-3">
              {(
                [
                  ["Text", "color"],
                  ["Outline", "outline_color"],
                  ["Shadow", "shadow_color"],
                  ["Highlight", "highlight_color"],
                ] as const
              ).map(([label, key]) => (
                <Row key={key} label={label}>
                  <input
                    type="color"
                    value={style[key]}
                    onChange={(e) => onStyle({ [key]: e.target.value })}
                  />
                </Row>
              ))}
            </div>
            <Row label="Outline width">
              <span className="font-mono text-[12px] text-ink-300">{style.outline.toFixed(1)}</span>
            </Row>
            <input type="range" min={0} max={8} step={0.5} value={style.outline} onChange={(e) => onStyle({ outline: Number(e.target.value) })} />
            <div className="mt-4">
              <Row label="Position from bottom">
                <span className="font-mono text-[12px] text-ink-300">{style.position}%</span>
              </Row>
              <input type="range" min={4} max={45} step={1} value={style.position} onChange={(e) => onStyle({ position: Number(e.target.value) })} />
            </div>
            <div className="mt-4 space-y-2.5">
              <label className="flex cursor-pointer items-center justify-between text-[13px] text-ink-200">
                Box background
                <input type="checkbox" checked={style.box} onChange={(e) => onStyle({ box: e.target.checked })} className="h-4 w-4 accent-[#6D5BFF]" />
              </label>
              <label className="flex cursor-pointer items-center justify-between text-[13px] text-ink-200">
                Word-by-word highlight
                <input type="checkbox" checked={style.word_animation} onChange={(e) => onStyle({ word_animation: e.target.checked })} className="h-4 w-4 accent-[#6D5BFF]" />
              </label>
            </div>
          </Section>
        </>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Export panel                                                        */
/* ------------------------------------------------------------------ */

export function ExportPanel({
  quality,
  onQuality,
  exporting,
  exportJob,
  onExport,
  onDownload,
  downloads,
  projectName,
}: {
  quality: string;
  onQuality: (q: "720" | "1080" | "original") => void;
  exporting: boolean;
  exportJob: Job | null;
  onExport: () => void;
  onDownload: (fmt: "srt" | "vtt" | "json") => void;
  downloads: { srt: string; vtt: string; json: string; project: string };
  projectName: string;
}) {
  const pct = Math.round((exportJob?.progress ?? 0) * 100);
  return (
    <div>
      <Section title="Quality">
        <Segmented
          value={quality}
          onChange={(q) => onQuality(q as "720" | "1080" | "original")}
          options={[
            { value: "720", label: "720p" },
            { value: "1080", label: "1080p" },
            { value: "original", label: "Original" },
          ]}
        />
      </Section>

      <div className="px-5 py-6">
        <Button size="lg" className="w-full" onClick={onExport} disabled={exporting}>
          {exporting ? (
            <>
              <Spinner size={16} /> Rendering… {pct}%
            </>
          ) : (
            "Export & download MP4"
          )}
        </Button>
        <p className="mt-3 text-center text-[12px] leading-relaxed text-ink-400">
          Rendered on your server with FFmpeg — no uploads, no watermarks.
        </p>
      </div>

      <Section title="Caption files" hint="Downloads use the current language and word timings.">
        <div className="grid grid-cols-3 gap-2">
          {(["srt", "vtt", "json"] as const).map((fmt) => (
            <a key={fmt} href={downloads[fmt]}>
              <Button size="sm" variant="secondary" className="w-full uppercase">{fmt}</Button>
            </a>
          ))}
        </div>
        <div className="mt-3">
          <a href={downloads.project}>
            <Button size="sm" variant="ghost" className="w-full">
              ⤓ Project JSON
            </Button>
          </a>
        </div>
      </Section>
      <div className="px-5 py-4 text-[12px] text-ink-500">{projectName}</div>
    </div>
  );
}
