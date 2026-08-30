export function fmtTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const s = Math.floor(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
  return `${m}:${String(sec).padStart(2, "0")}`;
}

export function fmtBytes(bytes: number | null): string {
  if (!bytes) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let v = bytes;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v >= 100 ? Math.round(v) : v.toFixed(1)} ${units[i]}`;
}

export function scoreTone(score: number): string {
  if (score >= 80) return "text-emerald-400";
  if (score >= 60) return "text-accent";
  if (score >= 40) return "text-amber-400";
  return "text-ink-300";
}

export function scoreBg(score: number): string {
  if (score >= 80) return "bg-emerald-500/15 text-emerald-300 ring-emerald-400/30";
  if (score >= 60) return "bg-accent/15 text-[#B0A5FF] ring-accent/40";
  if (score >= 40) return "bg-amber-500/15 text-amber-300 ring-amber-400/30";
  return "bg-ink-700/60 text-ink-200 ring-ink-500/40";
}
