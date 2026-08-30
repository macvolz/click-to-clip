"""Click to Clip — HTTP API."""
from __future__ import annotations

import re
import threading
import time
from pathlib import Path

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy import desc, select

from .. import db
from ..config import get_settings
from ..errors import (
    C2CError,
    FileTooLargeError,
    InvalidMediaError,
    InvalidURLError,
    NotFoundError,
    RateLimitedError,
    UnsupportedSourceError,
    VideoTooLongError,
)
from ..features.captions import PRESETS, to_json, to_srt, to_vtt
from ..ffmpegx import FfmpegError, probe
from ..services import pipeline
from ..services.jobs import STAGES
from ..services.sources import find_provider

router = APIRouter()

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _settings():
    return get_settings()


def _get_project_or_404(session, pid: str) -> db.Project:
    p = session.get(db.Project, pid)
    if p is None:
        raise NotFoundError(log=f"project {pid}")
    return p


def _latest_job(session, pid: str, kind: str | None = None) -> db.Job | None:
    q = select(db.Job).where(db.Job.project_id == pid)
    if kind:
        q = q.where(db.Job.kind == kind)
    job = session.execute(q.order_by(desc(db.Job.created_at)).limit(1)).scalar_one_or_none()
    return job


def _stages_view(current_key: str | None, status: str) -> list[dict]:
    idx = -1
    for i, (key, _, _) in enumerate(STAGES):
        if key == current_key:
            idx = i
    out = []
    for i, (key, label, _) in enumerate(STAGES):
        done = (status == "ready") or (idx >= 0 and i < idx)
        out.append({"key": key, "label": label,
                    "done": done, "current": (status == "running" and key == current_key)})
    return out


def _job_dict(j: db.Job | None) -> dict | None:
    if j is None:
        return None
    return {
        "id": j.id,
        "kind": j.kind,
        "status": j.status,
        "stage": j.stage,
        "progress": j.progress,
        "detail": j.detail,
        "error": j.error,
        "error_code": j.error_code,
        "stages": _stages_view(j.stage, j.status) if j.kind == "analysis" else [],
        "created_at": j.created_at.isoformat(),
    }


def _clip_dict(c: db.Clip, p: db.Project) -> dict:
    dur = round(c.end - c.start, 2)
    return {
        "id": c.id,
        "index": c.index,
        "start": c.start,
        "end": c.end,
        "duration": dur,
        "score": c.score,
        "virality": c.virality,
        "title": c.title,
        "reason": c.reason,
        "factors": c.candidate_json,
        "thumbnail_url": f"/api/medias/{p.id}/thumbs/clip_{c.index}.jpg" if c.thumbnail_path else None,
        "preview_url": f"/api/medias/{p.id}/previews/clip_{c.index}.mp4" if c.preview_path else None,
        "has_transcript": bool(p.transcript and p.transcript.get("segments")),
    }


def _project_dict(p: db.Project, job: db.Job | None) -> dict:
    return {
        "id": p.id,
        "title": p.title,
        "source_type": p.source_type,
        "source_ref": p.source_ref,
        "duration": p.duration,
        "width": p.width,
        "height": p.height,
        "fps": p.fps,
        "size_bytes": p.size_bytes,
        "has_audio": p.has_audio,
        "warnings": p.warnings or [],
        "facecam": p.facecam,
        "transcript_available": bool(p.transcript and p.transcript.get("segments")),
        "created_at": p.created_at.isoformat(),
        "job": _job_dict(job),
        "clips": [_clip_dict(c, p) for c in sorted(p.clips, key=lambda c: (c.index, c.created_at))],
    }


def _enqueue(session, project_id: str, kind: str, payload: dict | None = None) -> db.Job:
    job = db.Job(project_id=project_id, kind=kind, payload=payload)
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


# ---- rate limiting (simple in-memory token bucket per IP) -------------------
_rate_lock = threading.Lock()
_rate_buckets: dict[str, list[float]] = {}


def _rate_limit(request: Request, kind: str = "api") -> None:
    limit = _settings().rate_limit_per_minute
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    with _rate_lock:
        bucket = [t for t in _rate_buckets.get(ip, []) if now - t < 60]
        if len(bucket) >= limit:
            raise RateLimitedError()
        bucket.append(now)
        _rate_buckets[ip] = bucket


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------


@router.post("/projects")
def create_project(request: Request, payload: dict | None = None):
    _rate_limit(request, "write")
    session = db.get_session()
    try:
        title = (payload or {}).get("title") or "Untitled project"
        p = db.Project(title=str(title)[:300])
        session.add(p)
        session.commit()
        session.refresh(p)
        return {"id": p.id}
    finally:
        session.close()


@router.post("/projects/{pid}/upload")
async def upload_video(request: Request, pid: str, file: UploadFile = File(...)):
    _rate_limit(request, "write")
    settings = _settings()
    session = db.get_session()
    try:
        p = _get_project_or_404(session, pid)
        if p.video_path and Path(p.video_path).exists():
            raise C2CError(
                "This project already has a video attached.",
                hint="Create a new project to process another video.",
            )
        d = pipeline.project_dir(p)
        (d / "media").mkdir(exist_ok=True)
        dest = d / "media" / "source.mp4"

        # stream to disk with size limit
        limit = settings.max_upload_mb * 1024 * 1024
        written = 0
        try:
            with open(dest, "wb") as f:
                while chunk := await file.read(1024 * 1024):
                    written += len(chunk)
                    if written > limit:
                        raise FileTooLargeError(
                            log=f"upload exceeded {settings.max_upload_mb}MB at {written}B"
                        )
                    f.write(chunk)
        except FileTooLargeError:
            dest.unlink(missing_ok=True)
            raise

        # validate: must be a real video
        try:
            meta = probe(dest)
        except InvalidMediaError:
            dest.unlink(missing_ok=True)
            raise
        except FfmpegError as exc:
            dest.unlink(missing_ok=True)
            raise InvalidMediaError(log=exc.stderr_tail[-500:]) from exc
        if meta["duration"] and meta["duration"] > settings.max_duration_hours * 3600:
            dest.unlink(missing_ok=True)
            raise VideoTooLongError(log=f"{meta['duration']}s")

        if not p.title or p.title == "Untitled project":
            p.title = (file.filename or "Uploaded video")[:200]
        p.video_path = str(dest)
        p.source_type = "file"
        p.source_ref = file.filename
        session.commit()

        job = _enqueue(session, pid, "analysis")
        return {"job": _job_dict(job), "project": _project_dict(p, job)}
    finally:
        session.close()


@router.post("/projects/{pid}/source-url")
def attach_source_url(pid: str, payload: dict):
    """Attach a validated URL (metadata only) to a project.

    URL sources never stream content from the platform — the user then
    uploads an authorized file, which is what actually gets processed.
    """
    session = db.get_session()
    try:
        p = _get_project_or_404(session, pid)
        url = (payload or {}).get("url") or ""
        provider = find_provider(url)
        if provider is None:
            raise UnsupportedSourceError(log=f"no provider for {url!r}")
        if provider.name == "file":
            raise InvalidURLError(log="file provider is not a URL source")
        info = provider.resolve(url)  # may raise PrivateVideoError etc.
        p.source_type = "url"
        p.source_ref = url
        if info.title and not p.title:
            p.title = info.title[:300]
        p.warnings = list(p.warnings or []) + info.warnings
        session.commit()
        return {
            "source": {
                "provider": info.provider,
                "url": info.url,
                "title": info.title,
                "author": info.author,
                "duration": info.duration,
                "requires_file": info.requires_file,
                "policy_note": info.policy_note,
                "warnings": info.warnings,
            }
        }
    finally:
        session.close()


@router.get("/projects/{pid}")
def get_project(pid: str):
    session = db.get_session()
    try:
        p = _get_project_or_404(session, pid)
        job = _latest_job(session, pid)
        return _project_dict(p, job)
    finally:
        session.close()


@router.get("/projects/{pid}/export.json")
def export_project_json(pid: str):
    """Download the whole project as portable JSON."""
    session = db.get_session()
    try:
        p = _get_project_or_404(session, pid)
        job = _latest_job(session, pid)
        data = _project_dict(p, job)
        data["clips"] = [
            {**_clip_dict(c, p), "captions_en": _safe_caption_set(c, "en")}
            for c in sorted(p.clips, key=lambda c: c.index)
        ]
        return JSONResponse(
            data,
            headers={"Content-Disposition":
                     f'attachment; filename="click-to-clip-{pid[:8]}.json"'},
        )
    finally:
        session.close()


def _safe_caption_set(clip: db.Clip, mode: str) -> list | None:
    session = db.get_session()
    try:
        if not (clip.project.transcript or {}).get("segments"):
            return None
        cs = pipeline.get_caption_set(session, clip, mode)
        return cs["segments"]
    except Exception:
        return None
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------


@router.post("/sources/validate")
def validate_source(payload: dict):
    url = (payload or {}).get("url") or ""
    if not url.strip():
        raise InvalidURLError()
    provider = find_provider(url)
    if provider is None:
        raise UnsupportedSourceError(
            log=f"no provider matched {url!r}",
        )
    if provider.name == "file":
        raise InvalidURLError(log="not a URL")
    info = provider.resolve(url)
    return {
        "provider": info.provider,
        "url": info.url,
        "title": info.title,
        "author": info.author,
        "duration": info.duration,
        "requires_file": info.requires_file,
        "policy_note": info.policy_note,
        "warnings": info.warnings,
    }


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    session = db.get_session()
    try:
        j = session.get(db.Job, job_id)
        if j is None:
            raise NotFoundError(log=f"job {job_id}")
        return _job_dict(j)
    finally:
        session.close()


@router.post("/jobs/{job_id}/retry")
def retry_job(request: Request, job_id: str):
    _rate_limit(request, "write")
    session = db.get_session()
    try:
        j = session.get(db.Job, job_id)
        if j is None:
            raise NotFoundError(log=f"job {job_id}")
        if j.kind == "analysis":
            p = session.get(db.Project, j.project_id)
            # fresh start for analysis
            for c in list(p.clips):
                session.delete(c)
        j.status = "queued"
        j.stage = None
        j.progress = 0.0
        j.error = None
        j.error_code = None
        j.detail = None
        j.updated_at = db.utcnow()
        session.commit()
        session.refresh(j)
        return _job_dict(j)
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Clips
# ---------------------------------------------------------------------------


@router.post("/clips/generate")
def generate_more_clips(request: Request, payload: dict):
    """Analyze remaining potential moments (deduped) and add more clips."""
    _rate_limit(request, "write")
    pid = (payload or {}).get("project_id")
    if not pid:
        raise C2CError("project_id is required")
    session = db.get_session()
    try:
        p = _get_project_or_404(session, pid)
        if not p.video_path or not Path(p.video_path).exists():
            raise C2CError("This project has no processed video yet.",
                           hint="Wait for the analysis to finish.")
        existing = _latest_job(session, pid, "more_clips")
        if existing and existing.status == "running":
            return {"job": _job_dict(existing)}
        job = _enqueue(session, pid, "more_clips")
        return {"job": _job_dict(job)}
    finally:
        session.close()


@router.get("/clips/{clip_id}")
def get_clip(clip_id: str):
    session = db.get_session()
    try:
        c = session.get(db.Clip, clip_id)
        if c is None:
            raise NotFoundError(log=f"clip {clip_id}")
        p = session.get(db.Project, c.project_id)
        return _clip_dict(c, p)
    finally:
        session.close()


@router.post("/clips/{clip_id}/captions")
def get_captions(clip_id: str, payload: dict):
    """Get (and cache) a caption set for a mode: en | hi | hinglish."""
    mode = ((payload or {}).get("mode") or "en").lower()
    if mode not in ("en", "hi", "hinglish"):
        raise C2CError(f"Unknown caption mode: {mode}", hint="Use en, hi or hinglish.")
    session = db.get_session()
    try:
        c = session.get(db.Clip, clip_id)
        if c is None:
            raise NotFoundError(log=f"clip {clip_id}")
        if not (c.project.transcript or {}).get("segments"):
            raise C2CError(
                "Captions are unavailable for this clip — no speech was transcribed "
                "from the source video.",
                hint="If you expected captions, check that the server has a "
                     "transcription provider configured (.env.example).",
            )
        cs = pipeline.get_caption_set(session, c, mode)
        return {
            "mode": mode,
            "provider": cs["provider"],
            "note": cs["note"],
            "segments": cs["segments"],
        }
    finally:
        session.close()


@router.get("/clips/{clip_id}/captions.{fmt}")
def download_captions(clip_id: str, fmt: str, mode: str = "en",
                      style: str | None = None):
    if fmt not in ("srt", "vtt", "json"):
        raise NotFoundError(log=f"bad caption format {fmt}")
    mode = (mode or "en").lower()
    if mode not in ("en", "hi", "hinglish"):
        raise C2CError(f"Unknown caption mode: {mode}")
    session = db.get_session()
    try:
        c = session.get(db.Clip, clip_id)
        if c is None:
            raise NotFoundError(log=f"clip {clip_id}")
        if not (c.project.transcript or {}).get("segments"):
            raise C2CError("No captions available for this clip (no transcript).")
        cs = pipeline.get_caption_set(session, c, mode)
        segs = cs["segments"]
        if fmt == "srt":
            content, ctype = to_srt(segs), "text/plain"
        elif fmt == "vtt":
            content, ctype = to_vtt(segs), "text/vtt"
        else:
            content, ctype = to_json(segs, mode, cs["provider"], cs["note"]), "application/json"
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", c.title)[:60] or "clip"
        return Response(
            content,
            media_type=ctype,
            headers={"Content-Disposition":
                     f'attachment; filename="{name}-{mode}.{fmt}"'},
        )
    finally:
        session.close()


@router.post("/clips/{clip_id}/export")
def export_clip(request: Request, clip_id: str, payload: dict):
    """Queue an export with the editor's options (aspect/layout/quality/captions)."""
    _rate_limit(request, "write")
    payload = payload or {}
    opts = payload.get("options") or {}
    aspect = opts.get("aspect", "16:9")
    if aspect not in ("16:9", "9:16", "1:1", "4:5"):
        raise C2CError(f"Unsupported aspect ratio: {aspect}")
    layout = opts.get("layout", "original")
    if layout not in ("original", "smart", "facecam_top", "gameplay_top", "split"):
        raise C2CError(f"Unsupported layout: {layout}")
    quality = opts.get("quality", "1080")
    if quality not in ("720", "1080", "original"):
        raise C2CError(f"Unsupported quality: {quality}")
    session = db.get_session()
    try:
        c = session.get(db.Clip, clip_id)
        if c is None:
            raise NotFoundError(log=f"clip {clip_id}")
        # dedupe: reuse a ready export job with identical options
        for j in session.execute(
            select(db.Job).where(db.Job.project_id == c.project_id,
                                 db.Job.kind == "export")
            .order_by(desc(db.Job.created_at)).limit(5)
        ).scalars():
            if j.status == "ready" and (j.payload or {}).get("options") == opts:
                return {"job": _job_dict(j)}
        job = _enqueue(session, c.project_id, "export",
                       {"clip_id": c.id, "options": opts})
        return {"job": _job_dict(job)}
    finally:
        session.close()


@router.get("/clips/{clip_id}/download")
def download_export(clip_id: str, job_id: str):
    session = db.get_session()
    try:
        c = session.get(db.Clip, clip_id)
        if c is None:
            raise NotFoundError(log=f"clip {clip_id}")
        j = session.get(db.Job, job_id)
        if j is None or j.project_id != c.project_id or j.kind != "export":
            raise NotFoundError(log=f"export job {job_id}")
        if j.status != "ready" or not j.result_path or not Path(j.result_path).exists():
            return JSONResponse({"status": j.status}, status_code=202)
        name = sanitize_name(c.title)
        return FileResponse(j.result_path, filename=f"{name}.mp4",
                            media_type="video/mp4")
    finally:
        session.close()


def sanitize_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip()[:80] or "clip"


# ---------------------------------------------------------------------------
# Media files (safe, project-scoped paths only)
# ---------------------------------------------------------------------------


_KINDS = {"thumbs": "thumbs", "previews": "previews", "exports": "exports",
          "media": "media"}


@router.get("/medias/{pid}/{kind}/{name}")
def media_file(pid: str, kind: str, name: str):
    if kind not in _KINDS or not _NAME_RE.match(name):
        raise NotFoundError(log=f"bad media path {kind}/{name}")
    settings = _settings()
    path = (settings.data_dir / "projects" / pid / _KINDS[kind] / name).resolve()
    # defense in depth: must stay inside the project dir
    root = (settings.data_dir / "projects" / pid).resolve()
    if not str(path).startswith(str(root) + "/") or not path.is_file():
        raise NotFoundError(log=f"media not found {kind}/{name}")
    media = {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
        ".mp4": "video/mp4", ".webm": "video/webm",
    }.get(path.suffix.lower())
    if not media:
        raise NotFoundError(log=f"unsupported media type {path.suffix}")
    return FileResponse(path, media_type=media)


# ---------------------------------------------------------------------------
# Presets (shared with the frontend)
# ---------------------------------------------------------------------------


@router.get("/presets/captions")
def caption_presets():
    return {"presets": PRESETS}
