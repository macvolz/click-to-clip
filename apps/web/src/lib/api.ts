import type {
  CaptionSet,
  CaptionStyle,
  Clip,
  ExportOptions,
  Job,
  Project,
  SourceInfo,
} from "./types";

export class ApiError extends Error {
  code: string;
  hint: string;
  retryable: boolean;
  constructor(e: { code: string; message: string; hint: string; retryable: boolean }) {
    super(e.message);
    this.code = e.code;
    this.hint = e.hint;
    this.retryable = e.retryable;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: {
      ...(init?.body && !(init.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...init?.headers,
    },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new ApiError(
      data?.error ?? {
        code: "http_error",
        message: `Request failed (${res.status})`,
        hint: "Please try again.",
        retryable: true,
      },
    );
  }
  return data as T;
}

export const api = {
  health: () => request<{ ok: boolean; ffmpeg: boolean; transcription: string }>("/api/health"),

  createProject: (title?: string) =>
    request<{ id: string }>("/api/projects", {
      method: "POST",
      body: JSON.stringify({ title: title ?? "" }),
    }),

  uploadVideo: (projectId: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ project: Project; job: Job }>(
      `/api/projects/${projectId}/upload`,
      { method: "POST", body: fd },
    );
  },

  validateSource: (url: string) =>
    request<SourceInfo>("/api/sources/validate", {
      method: "POST",
      body: JSON.stringify({ url }),
    }),

  attachSourceUrl: (projectId: string, url: string) =>
    request<{ source: SourceInfo }>(`/api/projects/${projectId}/source-url`, {
      method: "POST",
      body: JSON.stringify({ url }),
    }),

  getProject: (id: string) => request<Project>(`/api/projects/${id}`),
  getClip: (id: string) => request<Clip>(`/api/clips/${id}`),
  getJob: (id: string) => request<Job>(`/api/jobs/${id}`),
  retryJob: (id: string) =>
    request<Job>(`/api/jobs/${id}/retry`, { method: "POST" }),

  generateMoreClips: (projectId: string) =>
    request<{ job: Job }>("/api/clips/generate", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId }),
    }),

  getCaptions: (clipId: string, mode: "en" | "hinglish" | "hi") =>
    request<CaptionSet>(`/api/clips/${clipId}/captions`, {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),

  captionFileUrl: (clipId: string, fmt: "srt" | "vtt" | "json", mode: string) =>
    `/api/clips/${clipId}/captions.${fmt}?mode=${mode}`,

  projectJsonUrl: (projectId: string) => `/api/projects/${projectId}/export.json`,

  exportClip: (clipId: string, options: ExportOptions) =>
    request<{ job: Job }>(`/api/clips/${clipId}/export`, {
      method: "POST",
      body: JSON.stringify({ options }),
    }),

  downloadUrl: (clipId: string, jobId: string) =>
    `/api/clips/${clipId}/download?job_id=${jobId}`,

  presets: () => request<{ presets: Record<string, CaptionStyle> }>(
    "/api/presets/captions",
  ),
};
