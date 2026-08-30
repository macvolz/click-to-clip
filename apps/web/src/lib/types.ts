export interface JobStage {
  key: string;
  label: string;
  done: boolean;
  current: boolean;
}

export interface Job {
  id: string;
  kind: "analysis" | "more_clips" | "export";
  status: "queued" | "running" | "ready" | "failed";
  stage: string | null;
  progress: number;
  detail: string | null;
  error: string | null;
  error_code: string | null;
  stages: JobStage[];
  created_at: string;
}

export interface Clip {
  id: string;
  index: number;
  start: number;
  end: number;
  duration: number;
  score: number;
  virality: number;
  title: string;
  reason: string;
  thumbnail_url: string | null;
  preview_url: string | null;
  has_transcript: boolean;
}

export interface FacecamInfo {
  detected: boolean;
  confidence: number;
  box: { x: number; y: number; w: number; h: number } | null;
  face_track: { t: number; cx: number }[];
  method: string;
  note?: string;
}

export interface Project {
  id: string;
  title: string;
  source_type: "file" | "url";
  source_ref: string | null;
  duration: number | null;
  width: number | null;
  height: number | null;
  fps: number | null;
  size_bytes: number | null;
  has_audio: boolean | null;
  warnings: string[];
  facecam: FacecamInfo | null;
  transcript_available: boolean;
  created_at: string;
  job: Job | null;
  clips: Clip[];
}

export interface SourceInfo {
  provider: string;
  url: string;
  title: string | null;
  author: string | null;
  duration: number | null;
  requires_file: boolean;
  policy_note: string | null;
  warnings: string[];
}

export interface CaptionSegment {
  start: number;
  end: number;
  text: string;
  words: { w: string; start: number; end: number }[];
}

export interface CaptionSet {
  mode: "en" | "hinglish" | "hi";
  provider: string;
  note: string;
  segments: CaptionSegment[];
}

export interface CaptionStyle {
  font_family: string;
  font_size: number;
  font_weight: number;
  color: string;
  outline_color: string;
  shadow_color: string;
  highlight_color: string;
  outline: number;
  shadow: number;
  box: boolean;
  word_animation: boolean;
  position: number;
}

export interface CaptionPreset {
  [key: string]: CaptionStyle;
}

export interface ExportOptions {
  aspect: "16:9" | "9:16" | "1:1" | "4:5";
  layout: "original" | "smart" | "facecam_top" | "gameplay_top" | "split";
  quality: "720" | "1080" | "original";
  /** optional editor trim (source seconds, clamped server-side to the clip) */
  start?: number;
  end?: number;
  captions: { enabled: boolean; mode: string; style: CaptionStyle };
  crop?: { x: number; y: number; w: number; h: number };
  zoom?: number;
  pan?: { x: number; y: number };
  facecam_box?: { x: number; y: number; w: number; h: number } | null;
  split_ratio?: number;
  face_track?: { t: number; cx: number }[];
}

export interface ApiError {
  code: string;
  message: string;
  hint: string;
  retryable: boolean;
}
