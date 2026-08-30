"""Processing pipeline — every stage is independent and replaceable.

    INPUT VIDEO → METADATA → AUDIO → TRANSCRIPT → SPEECH → SCENES
    → HIGHLIGHTS → CLIP SELECTION → PREVIEWS → CAPTIONS → EXPORT

Stages update the job row (stage/progress/detail) so the frontend shows
real progress. Artifacts are cached under ``storage/projects/<id>/`` and the
key analysis results are persisted on the project row, so "generate more
clips" and re-exports never repeat expensive work.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .. import db
from ..ai import transcription as asr
from ..ai.highlights import llm_refine, score_windows
from ..ai.vision import detect_facecam
from ..config import get_settings
from ..errors import (
    C2CError,
    ExportFailedError,
    FfmpegMissingError,
    FileTooLargeError,
    InvalidMediaError,
    NotFoundError,
    VideoTooLongError,
)
from ..features.audio_analysis import analyze_audio
from ..features.captions import build_clip_captions, convert_mode, to_ass
from ..features.export import render_export
from ..ffmpegx import (
    FfmpegError,
    detect_scene_changes,
    extract_audio_16k,
    make_clip_preview,
    make_thumbnail,
    probe,
)
from .jobs import set_stage, stage_progress

log = logging.getLogger("c2c.pipeline")


def project_dir(project: db.Project) -> Path:
    d = get_settings().data_dir / "projects" / project.id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _fail(msg: str, code: str, retryable: bool) -> C2CError:
    return C2CError(message=msg, log=code, retryable=retryable)


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------


def run_analysis(job_id: str, session: db.sessionmaker) -> None:  # type: ignore[name-defined]
    settings = get_settings()
    job = session.get(db.Job, job_id)
    if job is None:
        return
    project = session.get(db.Project, job.project_id)
    if project is None or not project.video_path or not Path(project.video_path).exists():
        raise NotFoundError(log="project/video missing for analysis job")

    d = project_dir(project)
    video = project.video_path
    warnings: list[str] = list(project.warnings or [])

    # ---- 1. metadata ----------------------------------------------------
    set_stage(session, job, "metadata", stage_progress("metadata", 0.2), "Probing video…")
    try:
        meta = probe(video)
    except FfmpegMissingError:
        raise
    except InvalidMediaError:
        raise
    except Exception as exc:
        raise InvalidMediaError(log=f"probe failed: {exc}") from exc

    size = Path(video).stat().st_size
    if size > settings.max_upload_mb * 1024 * 1024:
        raise FileTooLargeError(
            log=f"file {size}B > limit {settings.max_upload_mb}MB"
        )
    if meta["duration"] and meta["duration"] > settings.max_duration_hours * 3600:
        raise VideoTooLongError(log=f"duration {meta['duration']}s")
    if not meta["duration"]:
        raise InvalidMediaError(
            message="We couldn't determine the video's length — the file may be truncated.",
            log="probe returned no duration",
        )

    project.duration = meta["duration"]
    project.width, project.height = meta["width"], meta["height"]
    project.fps = meta["fps"]
    project.size_bytes = size
    project.has_audio = meta["has_audio"]
    if not project.title or project.title in ("Untitled project",):
        project.title = Path(video).stem[:200]
    session.commit()
    set_stage(session, job, "metadata", stage_progress("metadata", 1.0),
              f"{project.width}×{project.height} · {fmt_dur(project.duration)}")

    # ---- 2. audio --------------------------------------------------------
    set_stage(session, job, "audio", stage_progress("audio", 0.2), "Pulling the 16 kHz track…")
    wav = str(d / "audio16k.wav")
    try:
        extract_audio_16k(video, wav)
    except FfmpegError as exc:
        raise InvalidMediaError(
            message="We couldn't read the audio track from that file.",
            log=exc.stderr_tail[-800:],
        ) from exc
    set_stage(session, job, "audio", stage_progress("audio", 1.0))

    energy = analyze_audio(wav)
    (d / "energy.json").write_text(json.dumps(energy))

    # ---- 3. transcript ----------------------------------------------------
    set_stage(session, job, "transcribe", stage_progress("transcribe", 0.05),
              "Selecting transcription provider…")
    transcript: dict | None = None
    try:
        provider, note = asr.resolve_transcription_provider(settings)
    except Exception as exc:
        provider, note = None, str(exc)
    if provider is None:
        warnings.append(note or "No transcription provider available.")
        set_stage(session, job, "transcribe", stage_progress("transcribe", 1.0),
                  "Skipped — no ASR provider configured")
    else:
        def _p(frac: float):
            set_stage(session, job, "transcribe",
                      stage_progress("transcribe", 0.1 + frac * 0.9),
                      "Listening…")
        try:
            set_stage(session, job, "transcribe", stage_progress("transcribe", 0.1),
                      f"Transcribing with {provider.name}…")
            transcript = provider.transcribe(wav, on_progress=_p)
        except C2CError as exc:
            warnings.append(
                "Transcript generation failed, so clips are scored from audio & visual "
                f"signals only. ({exc.message})"
            )
            transcript = None
    if transcript is not None and not transcript.get("segments"):
        warnings.append("No speech was detected in the audio track, so captions are unavailable.")
        transcript = None
    if transcript:
        project.transcript = {
            "provider": transcript["provider"],
            "segments": transcript["segments"],
        }
        n = len(transcript["segments"])
        set_stage(session, job, "transcribe", stage_progress("transcribe", 1.0),
                  f"{n} segments · {transcript['provider']}")
    session.commit()

    segments = transcript["segments"] if transcript else []

    # ---- 4. speech / pauses ----------------------------------------------
    set_stage(session, job, "speech", stage_progress("speech", 0.3),
              "Measuring speech rate & pauses…")
    speech = analyze_speech(segments, energy)
    project.speech = speech
    session.commit()
    set_stage(session, job, "speech", stage_progress("speech", 1.0))

    # ---- 5. scenes ---------------------------------------------------------
    set_stage(session, job, "scenes", stage_progress("scenes", 0.2),
              "Scanning for scene changes…")
    try:
        scenes = detect_scene_changes(video)
    except FfmpegError as exc:
        scenes = []
        warnings.append("Scene analysis was unavailable on this file; visual activity "
                        "is estimated from audio only.")
        log.warning("scene detection failed: %s", exc.stderr_tail[-400:])
    project.scenes = {"changes": scenes, "count": len(scenes)}
    session.commit()
    set_stage(session, job, "scenes", stage_progress("scenes", 1.0),
              f"{len(scenes)} scene changes")

    # ---- 6. scoring ---------------------------------------------------------
    set_stage(session, job, "score", stage_progress("score", 0.1),
              "Scoring highlight windows…")
    clip_len = clamp_clip_len(settings.clip_target_seconds, meta["duration"])
    windows = score_windows(
        duration=meta["duration"],
        energy=energy["energy"],
        scenes=[s["time"] for s in scenes],
        transcript_segments=segments,
        clip_len=clip_len,
    )
    if settings.llm_highlights:
        llm = llm_refine(settings, windows, segments)
        if llm:
            warnings.append("LLM semantic review was blended into the highlight scores.")
            windows = score_windows(
                duration=meta["duration"], energy=energy["energy"],
                scenes=[s["time"] for s in scenes], transcript_segments=segments,
                clip_len=clip_len, llm_scores=llm,
            )
    if not windows:
        raise C2CError(
            message="This video is too short to cut highlight clips from.",
            hint="Upload a video longer than the target clip length (default 30s).",
            log="no scoring windows",
        )
    (d / "windows.json").write_text(json.dumps([w.__dict__ for w in windows]))
    session.commit()
    set_stage(session, job, "score", stage_progress("score", 1.0),
              f"{len(windows)} candidate windows scored")

    # ---- 7. clips -------------------------------------------------------------
    set_stage(session, job, "clips", stage_progress("clips", 0.1), "Picking the top clips…")
    _materialize_clips(session, project, windows, segments, take=settings.clip_count,
                       d=d, video=video, existing=[])
    set_stage(session, job, "clips", stage_progress("clips", 1.0))

    # ---- 8. finalize: facecam + cleanup ---------------------------------------
    set_stage(session, job, "finalize", stage_progress("finalize", 0.2),
              "Detecting facecam / gameplay layout…")
    try:
        facecam = detect_facecam(video, settings)
    except Exception as exc:  # noqa: BLE001 — detection must never kill the job
        facecam = {"detected": False, "confidence": 0.0, "box": None, "face_track": [],
                   "method": "none", "note": f"Layout detection failed: {exc}"}
        log.warning("facecam detection failed: %s", exc)
    project.facecam = facecam
    project.warnings = warnings
    session.commit()
    set_stage(session, job, "finalize", stage_progress("finalize", 0.8),
              "Finalizing…")

    # free the 16k working audio (transcript is cached on the project row)
    if wav and Path(wav).exists():
        try:
            Path(wav).unlink()
        except OSError:
            pass

    job.status = "ready"
    job.progress = 100.0
    job.stage = "finalize"
    job.detail = "Analysis complete"
    job.updated_at = db.utcnow()
    session.commit()
    log.info("analysis job %s ready (%d clips)", job.id, len(project.clips))


def clamp_clip_len(target: int, duration: float) -> float:
    lo = 8
    hi = min(60, duration * 0.5) if duration else target
    return max(lo, min(target, hi))


def analyze_speech(segments: list[dict], energy: dict) -> dict:
    voiced = 0.0
    words = 0
    gaps: list[float] = []
    last_end: float | None = None
    for seg in segments:
        voiced += seg["end"] - seg["start"]
        words += len(seg.get("text", "").split())
        if last_end is not None and seg["start"] - last_end > 0.8:
            gaps.append(round(seg["start"] - last_end, 3))
        last_end = seg["end"]
    rate = (words / voiced) if voiced > 1 else 0.0
    return {
        "voiced_seconds": round(voiced, 2),
        "words": words,
        "speech_rate": round(rate, 3),
        "pauses": gaps,
        "coverage": energy.get("coverage", 0.0),
        "note": ("Diarization (per-speaker labels) is not enabled — configure a "
                 "diarization provider to identify who is speaking."),
    }


def _materialize_clips(session, project, windows, segments, take: int,
                       d: Path, video: str, existing: list[db.Clip]) -> list[db.Clip]:
    from ..features.selection import pick_top

    chosen = pick_top(windows, take, existing_clips=existing)
    if not chosen and windows:
        # never leave a valid video with an empty top list — relax the floor
        chosen = pick_top(windows, take, existing_clips=existing, min_score=0)
    thumbs = d / "thumbs"
    previews = d / "previews"
    thumbs.mkdir(exist_ok=True)
    previews.mkdir(exist_ok=True)

    created: list[db.Clip] = []
    base_index = len(project.clips)
    for i, w in enumerate(chosen):
        idx = base_index + i
        clip = db.Clip(
            project_id=project.id,
            index=idx,
            start=w.start,
            end=w.end,
            score=w.score,
            virality=w.virality,
            title=w.title,
            reason=w.reason,
            candidate_json=w.factors,
        )
        session.add(clip)
        session.flush()
        try:
            make_thumbnail(video, w.start + 0.4, str(thumbs / f"clip_{idx}.jpg"))
            clip.thumbnail_path = str(thumbs / f"clip_{idx}.jpg")
        except FfmpegError as exc:
            log.warning("thumbnail failed for clip %s: %s", clip.id, exc.stderr_tail[-300:])
        try:
            make_clip_preview(video, w.start, w.end, str(previews / f"clip_{idx}.mp4"))
            clip.preview_path = str(previews / f"clip_{idx}.mp4")
        except FfmpegError as exc:
            log.warning("preview failed for clip %s: %s", clip.id, exc.stderr_tail[-300:])
        created.append(clip)
    session.commit()
    return created


# ---------------------------------------------------------------------------
# Generate more clips
# ---------------------------------------------------------------------------


def run_more_clips(job_id: str, session) -> None:
    settings = get_settings()
    job = session.get(db.Job, job_id)
    project = session.get(db.Project, job.project_id)
    d = project_dir(project)
    video = project.video_path
    if not video or not Path(video).exists():
        raise NotFoundError(log="video missing for more-clips job")

    set_stage(session, job, "score", 20.0, "Re-scoring all windows…")
    energy = json.loads((d / "energy.json").read_text()) if (d / "energy.json").exists() else {"energy": []}
    scenes = (project.scenes or {}).get("changes", [])
    segments = (project.transcript or {}).get("segments", [])
    clip_len = clamp_clip_len(settings.clip_target_seconds, project.duration or 0)

    windows = score_windows(
        duration=project.duration or 0,
        energy=energy.get("energy", []),
        scenes=[s["time"] for s in scenes],
        transcript_segments=segments,
        clip_len=clip_len,
    )
    if not windows:
        raise C2CError(
            message="No new moments were found that don't overlap your existing clips.",
            hint="Try a longer source video, or reduce the clip length setting.",
            log="no fresh windows",
        )

    set_stage(session, job, "clips", 60.0, "Finding fresh, non-duplicate clips…")
    created = _materialize_clips(
        session, project, windows, segments,
        take=settings.clip_count, d=d, video=video,
        existing=list(project.clips),
    )
    if not created:
        raise C2CError(
            message="We couldn't find any new moments that don't overlap your current clips.",
            hint="Your top 10 already covers the strongest moments in this video.",
            log="dedup removed all candidates",
        )
    job.status = "ready"
    job.progress = 100.0
    job.detail = f"{len(created)} new clips added"
    job.updated_at = db.utcnow()
    session.commit()


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def run_export(job_id: str, session) -> None:
    job = session.get(db.Job, job_id)
    project = session.get(db.Project, job.project_id)
    payload = job.payload or {}
    clip = session.get(db.Clip, payload.get("clip_id"))
    if clip is None or clip.project_id != project.id:
        raise NotFoundError(log="clip not found for export")

    opts = dict(payload.get("options") or {})
    d = project_dir(project)
    exports = d / "exports"
    exports.mkdir(exist_ok=True)
    out = str(exports / f"{job.id}.mp4")

    # editor trim (optional) — always clamped inside the clip window
    start, end = float(clip.start), float(clip.end)
    try:
        s = float(opts.get("start"))
        e = float(opts.get("end"))
        s = max(s, clip.start)
        e = min(e, clip.end)
        if e - s >= 2.0:
            start, end = s, e
    except (TypeError, ValueError):
        pass
    trim_offset = start - clip.start

    set_stage(session, job, "metadata", 5.0, "Preparing export…")

    # captions?
    ass_path = None
    if (opts.get("captions") or {}).get("enabled"):
        from ..features.export import _target_size  # noqa: PLC0415

        caps = get_caption_set(session, clip, opts["captions"].get("mode", "en"))
        segments = _trim_segments(caps["segments"], trim_offset, end - start)
        style = opts["captions"].get("style") or {}
        tw, th = _target_size(opts.get("aspect", "16:9"),
                              opts.get("quality", "1080"),
                              project.width or 0, project.height or 0)
        ass = d / "exports" / f"{job.id}.ass"
        ass.write_text(to_ass(segments, style, tw, th))
        ass_path = str(ass)

    set_stage(session, job, "clips", 15.0, "Rendering video…")
    try:
        render_export(
            video=project.video_path,
            start=start, end=end, out=out,
            src_w=project.width or 0, src_h=project.height or 0,
            has_audio=bool(project.has_audio),
            opts=opts,
            ass_path=ass_path,
        )
    except FfmpegError as exc:
        raise ExportFailedError(log=exc.stderr_tail[-1500:] or str(exc)) from exc
    except C2CError:
        raise

    set_stage(session, job, "finalize", 90.0, "Finalizing file…")
    job.result_path = out
    job.status = "ready"
    job.progress = 100.0
    job.detail = f"Export ready ({Path(out).stat().st_size // 1024} KB)"
    job.updated_at = db.utcnow()
    session.commit()
    log.info("export job %s ready → %s", job.id, out)


# ---------------------------------------------------------------------------
# Caption sets (cached per clip+mode)
# ---------------------------------------------------------------------------


def get_caption_set(session, clip: db.Clip, mode: str) -> dict:
    row = session.get(db.CaptionSet, (clip.id, mode))
    if row:
        return {"segments": row.segments, "provider": row.provider, "mode": mode,
                "note": ""}
    project = session.get(db.Project, clip.project_id)
    base = build_clip_captions(project.transcript, clip.start, clip.end, clip.id)
    segments, provider, note = convert_mode(base, mode)
    row = db.CaptionSet(clip_id=clip.id, mode=mode, provider=provider, segments=segments)
    session.add(row)
    session.commit()
    return {"segments": segments, "provider": provider, "mode": mode, "note": note}


def _trim_segments(segments: list[dict], offset: float, limit: float) -> list[dict]:
    """Shift clip-relative caption times for a trimmed window and clip the range."""
    if offset <= 0.01:
        return segments
    out: list[dict] = []
    for seg in segments:
        a = max(seg["start"] - offset, 0.0)
        b = min(seg["end"] - offset, limit)
        if b - a < 0.15:
            continue
        words = [
            {"w": w["w"],
             "start": round(max(w["start"] - offset, 0.0), 3),
             "end": round(min(w["end"] - offset, limit), 3)}
            for w in seg.get("words", [])
            if w["end"] - offset > 0.05 and w["start"] - offset < limit
        ]
        if not words:
            continue
        out.append({**seg, "start": round(a, 3), "end": round(b, 3), "words": words})
    return out


def fmt_dur(seconds: float) -> str:
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"
