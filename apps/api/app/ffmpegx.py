"""Thin, defensive wrapper around FFmpeg/FFprobe.

Everything here streams or works on files — never loads whole videos into
memory. All subprocesses run with a timeout and surface the stderr tail in
the raised error so the job system can show meaningful failures.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

from .config import get_settings
from .errors import DiskSpaceError, FfmpegMissingError, InvalidMediaError


class FfmpegError(RuntimeError):
    def __init__(self, message: str, stderr_tail: str = "", cmd: list[str] | None = None):
        super().__init__(message)
        self.stderr_tail = stderr_tail
        self.cmd = cmd


def ffmpeg_bin() -> str:
    try:
        return get_settings().resolved_ffmpeg
    except RuntimeError as exc:
        raise FfmpegMissingError(log=str(exc)) from exc


def _check_disk(path: Path, minimum_gb: float = 0.5) -> None:
    usage = path.resolve().parent.statvfs(path.resolve()) if hasattr(path.resolve().parent, "statvfs") else None
    try:
        usage = path.resolve().statvfs()
    except (AttributeError, OSError):
        return
    if usage.f_bavail * usage.f_fragsize < minimum_gb * 1e9:
        raise DiskSpaceError(
            log=f"only {usage.f_bavail * usage.f_fragsize / 1e9:.2f} GB free in {path.parent}"
        )


def run_ff(args: list[str], timeout: int = 1800, binary: str | None = None) -> subprocess.CompletedProcess:
    exe = binary or ffmpeg_bin()
    _check_disk(Path(tempfile.gettempdir()))
    try:
        proc = subprocess.run(
            [exe, "-hide_banner", "-nostdin", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise FfmpegMissingError(log=str(exc)) from exc
    except subprocess.TimeoutExpired as exc:
        raise FfmpegError(f"FFmpeg timed out after {timeout}s", cmd=args) from exc
    if proc.returncode != 0:
        tail = (proc.stderr or "")[-2000:]
        raise FfmpegError("FFmpeg command failed", stderr_tail=tail, cmd=args)
    return proc


# ---------------------------------------------------------------------------


def probe(path: str | Path) -> dict:
    """Return video metadata. Raises InvalidMediaError when no video stream."""
    path = str(path)
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", path],
            capture_output=True, text=True, timeout=120,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return _probe_via_ffmpeg(path)
    # ffprobe may not exist as a separate binary with imageio-ffmpeg; fall back
    if proc.returncode != 0:
        return _probe_via_ffmpeg(path)
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise InvalidMediaError(log=f"ffprobe: {proc.stderr[-500:]}") from exc
    return _normalize_probe(data)


def _probe_via_ffmpeg(path: str) -> dict:
    """ffprobe isn't shipped with imageio-ffmpeg — parse `ffmpeg -i` instead."""
    proc = subprocess.run(
        [ffmpeg_bin(), "-hide_banner", "-i", path],
        capture_output=True, text=True, timeout=120,
    )
    out = (proc.stderr or "")
    info: dict = {"format": {"duration": None, "size": None}, "streams": []}
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", out)
    if m:
        info["format"]["duration"] = f"{m.group(1)}:{m.group(2)}:{m.group(3)}"
        info["format"]["duration_seconds"] = (
            int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        )
    m = re.search(r"(\d+)x(\d+)[,\s]", out)
    if m:
        info["streams"].append({"codec_type": "video", "width": int(m.group(1)), "height": int(m.group(2))})
    if "Audio:" in out or "Stream #0:1" in out:
        info["streams"].append({"codec_type": "audio"})
    m = re.search(r"(\d+\.\d+) fps", out)
    if m:
        info["fps"] = float(m.group(1))
    return _normalize_probe(info, raw=True)


def _normalize_probe(data: dict, raw: bool = False) -> dict:
    streams = data.get("streams", []) or []
    vstreams = [s for s in streams if s.get("codec_type") == "video"]
    astreams = [s for s in streams if s.get("codec_type") == "audio"]
    if not vstreams:
        raise InvalidMediaError(
            message="We couldn't find a playable video stream in that file.",
            log="no video stream in ffprobe output",
        )
    vs = vstreams[0]
    fmt = data.get("format", {}) or {}
    duration = None
    if raw:
        duration = fmt.get("duration_seconds")
    else:
        ds = fmt.get("duration")
        if ds:
            duration = float(ds)
        else:
            duration = vs.get("duration") and float(vs["duration"])
    fps = None
    if raw:
        fps = data.get("fps")
    else:
        for cand in (vs.get("avg_frame_rate"), vs.get("r_frame_rate")):
            if cand and cand != "0/1":
                num, _, den = cand.partition("/")
                try:
                    den_f = float(den or 1)
                    fps = round(float(num) / den_f, 3) if den_f else None
                    if fps:
                        break
                except ValueError:
                    continue
    return {
        "duration": round(duration, 3) if duration else None,
        "width": vs.get("width"),
        "height": vs.get("height"),
        "fps": fps,
        "has_audio": bool(astreams),
        "video_codec": vs.get("codec_name"),
        "size_bytes": int(float(fmt.get("size", 0) or 0)) if fmt.get("size") else None,
        "n_streams": len(streams),
    }


# ---------------------------------------------------------------------------
# Pipeline helpers
# ---------------------------------------------------------------------------


def extract_audio_16k(video: str, out_wav: str) -> None:
    """16 kHz mono PCM — the ASR working format. Streams, doesn't buffer."""
    run_ff([
        "-i", video,
        "-vn", "-ac", "1", "-ar", "16000",
        "-c:a", "pcm_s16le",
        "-y", out_wav,
    ], timeout=3600)


def make_clip_preview(video: str, start: float, end: float, out: str, width: int = 640) -> None:
    """Small 480p-ish MP4 of the clip region, for instant web playback."""
    run_ff([
        "-ss", f"{start:.3f}", "-i", video, "-t", f"{end - start:.3f}",
        "-vf", f"scale={width}:-2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
        "-c:a", "aac", "-b:a", "96k", "-ar", "44100",
        "-movflags", "+faststart", "-y", out,
    ], timeout=1800)


def make_thumbnail(video: str, at: float, out: str, width: int = 640) -> None:
    run_ff([
        "-ss", f"{at:.3f}", "-i", video, "-frames:v", "1",
        "-vf", f"scale={width}:-2",
        "-q:v", "3", "-y", out,
    ], timeout=300)


def detect_scene_changes(video: str, fps: int = 5, threshold: float = 0.15,
                         width: int = 426) -> list[dict]:
    """Cheap scene-change detection on a downscaled, decimated pass.

    Runs ``select=gte(scene,T)`` + ``metadata=print`` on a small proxy and
    parses ``lavfi.scene_score`` + ``pts_time`` from the frame metadata.
    """
    out = run_ff([
        "-i", video,
        "-vf", (
            f"fps={fps},scale={width}:-2,"
            f"select='gte(scene\\,{threshold})',"
            "metadata=print:file=-"
        ),
        "-an", "-f", "null", "-",
    ], timeout=3600)
    changes: list[dict] = []
    pts_time: float | None = None
    for line in (out.stdout or "").splitlines():
        line = line.strip()
        m = re.match(r"^frame:.*pts_time:([\d.]+)", line)
        if m:
            pts_time = float(m.group(1))
            continue
        if line.startswith("lavfi.scene_score=") and pts_time is not None:
            try:
                score = float(line.split("=", 1)[1])
            except ValueError:
                continue
            if not changes or pts_time - changes[-1]["time"] >= 0.8:
                changes.append({"time": round(pts_time, 3), "score": round(score, 4)})
            pts_time = None
    return changes
