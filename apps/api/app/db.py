"""Database layer — SQLAlchemy 2.0.

SQLite (WAL) by default for zero-config local development. Point
``C2C_DATABASE_URL`` at PostgreSQL (``postgresql+psycopg://…``) for
production; the schema is portable.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
    sessionmaker,
)

from .config import get_settings


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(500), default="Untitled project")
    source_type: Mapped[str] = mapped_column(String(16), default="file")  # file | url
    source_ref: Mapped[str | None] = mapped_column(String(1000), nullable=True)  # url or filename
    video_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    # metadata (filled after the metadata stage)
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_audio: Mapped[bool | None] = mapped_column(nullable=True)

    # analysis artifacts
    transcript: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {provider, segments:[...]}
    speech: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    scenes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    facecam: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    warnings: Mapped[list] = mapped_column(JSON, default=list)

    clips: Mapped[list["Clip"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", lazy="selectin"
    )


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="analysis")  # analysis | more_clips | export
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued | running | ready | failed
    stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    progress: Mapped[float] = mapped_column(Float, default=0.0)  # 0..100
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # e.g. export options
    result_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Clip(Base):
    __tablename__ = "clips"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    index: Mapped[int] = mapped_column(Integer, default=0)
    start: Mapped[float] = mapped_column(Float)
    end: Mapped[float] = mapped_column(Float)
    score: Mapped[int] = mapped_column(Integer, default=0)  # 0..100
    virality: Mapped[int] = mapped_column(Integer, default=0)  # 0..100 estimate
    title: Mapped[str] = mapped_column(String(500), default="Clip")
    reason: Mapped[str] = mapped_column(Text, default="")
    thumbnail_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    preview_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    candidate_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # raw scoring detail
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    project: Mapped[Project] = relationship(back_populates="clips")


class CaptionSet(Base):
    __tablename__ = "caption_sets"

    clip_id: Mapped[str] = mapped_column(ForeignKey("clips.id"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(16), primary_key=True)  # en | hi | hinglish
    provider: Mapped[str] = mapped_column(String(48), default="none")
    segments: Mapped[list] = mapped_column(JSON, default=list)  # [{start,end,text,words:[...]}]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


# ---------------------------------------------------------------------------


def make_engine(url: str):
    kwargs: dict = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        Path(url.split("///", 1)[-1]).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(url, **kwargs)


_engine = None
_SessionLocal = None


def init_db():
    global _engine, _SessionLocal
    settings = get_settings()
    _engine = make_engine(settings.effective_database_url)
    Base.metadata.create_all(_engine)
    _SessionLocal = sessionmaker(_engine, expire_on_commit=False)


def get_session():
    if _SessionLocal is None:
        init_db()
    return _SessionLocal()
