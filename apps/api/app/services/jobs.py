"""DB-backed job queue.

A small, honest queue: jobs live in SQLite/Postgres, a worker pool (threads)
picks them up in order, and every stage transition is persisted so the UI
can show *real* progress by polling. Swap the dispatcher for Redis/RQ/Celery
by re-implementing ``_loop`` — the rest of the app only talks to job rows.
"""
from __future__ import annotations

import logging
import threading
import time
import traceback

from sqlalchemy import select

from .. import db
from ..config import get_settings
from ..errors import C2CError

log = logging.getLogger("c2c.jobs")

# stage → progress ceiling (0..100) used to map stage work to overall progress
STAGES: list[tuple[str, str, float]] = [
    ("metadata", "Reading video metadata", 8),
    ("audio", "Extracting audio", 18),
    ("transcribe", "Generating transcript", 40),
    ("speech", "Analyzing speech & pauses", 48),
    ("scenes", "Detecting interesting moments", 60),
    ("score", "Scoring highlights", 72),
    ("clips", "Generating clips", 88),
    ("finalize", "Creating previews & captions", 100),
]

STAGE_LABELS = {k: label for k, label, _ in STAGES}
STAGE_ORDER = {k: i for i, (k, _, _) in enumerate(STAGES)}


def set_stage(session, job: db.Job, stage: str, progress: float | None = None,
              detail: str | None = None) -> None:
    job.stage = stage
    job.updated_at = db.utcnow()
    if progress is not None:
        job.progress = round(max(job.progress, min(100.0, progress)), 1)
    if detail:
        job.detail = detail[:480]
    session.commit()


def stage_progress(stage: str, fraction: float = 0.0) -> float:
    """Progress value for a stage: its ceiling, minus a little headroom."""
    for i, (key, _, ceiling) in enumerate(STAGES):
        if key == stage:
            prev = STAGES[i - 1][2] if i > 0 else 0.0
            return round(prev + (ceiling - prev) * max(0.0, min(1.0, fraction)), 1)
    return 100.0


class JobWorker:
    def __init__(self):
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        settings = get_settings()
        n = max(1, int(settings.max_workers))
        for i in range(n):
            t = threading.Thread(target=self._loop, name=f"c2c-worker-{i}", daemon=True)
            t.start()
            self._threads.append(t)
        log.info("job worker started (%d thread(s))", n)

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            job = self._claim()
            if job is None:
                time.sleep(0.6)
                continue
            self._run(job)

    def _claim(self) -> db.Job | None:
        session = db.get_session()
        try:
            row = session.execute(
                select(db.Job)
                .where(db.Job.status == "queued")
                .order_by(db.Job.created_at)
                .limit(1)
                .with_for_update()
            ).scalar_one_or_none()
            if row:
                row.status = "running"
                row.updated_at = db.utcnow()
                session.commit()
                session.refresh(row)
            return row
        finally:
            session.close()

    def _run(self, job: db.Job) -> None:
        from . import pipeline  # local import to avoid cycles

        session = db.get_session()
        try:
            if job.kind == "analysis":
                pipeline.run_analysis(job.id, session)
            elif job.kind == "more_clips":
                pipeline.run_more_clips(job.id, session)
            elif job.kind == "export":
                pipeline.run_export(job.id, session)
            else:
                raise C2CError(f"Unknown job kind: {job.kind}")
        except C2CError as exc:
            # re-fetch: `job` was loaded in the (now closed) claim session
            j = session.get(db.Job, job.id)
            j.status = "failed"
            j.error = exc.message
            j.error_code = exc.code
            j.detail = exc.hint
            j.updated_at = db.utcnow()
            session.commit()
            log.error("job %s failed (%s): %s | %s", job.id, exc.code, exc.message, exc.log)
        except Exception:  # noqa: BLE001 — surface anything, keep worker alive
            j = session.get(db.Job, job.id)
            j.status = "failed"
            j.error = "Processing hit an unexpected error."
            j.error_code = "internal_error"
            j.detail = "Check the server logs for details. You can retry the job."
            j.updated_at = db.utcnow()
            session.commit()
            log.error("job %s crashed:\n%s", job.id, traceback.format_exc())
        finally:
            session.close()


_worker: JobWorker | None = None


def get_worker() -> JobWorker:
    global _worker
    if _worker is None:
        _worker = JobWorker()
    return _worker
