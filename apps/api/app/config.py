"""Runtime configuration.

Every setting can be overridden with an environment variable prefixed
``C2C_`` (e.g. ``C2C_TRANSCRIPTION_PROVIDER=vosk``). See ``.env.example``
at the repository root for the full, documented list.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
API_ROOT = Path(__file__).resolve().parents[1]


def _resolve_ffmpeg() -> str | None:
    """Find an FFmpeg binary: explicit env > system PATH > bundled imageio-ffmpeg."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # noqa: PLC0415

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="C2C_", env_file=".env", extra="ignore")

    # --- core -----------------------------------------------------------
    data_dir: Path = Field(default=API_ROOT / "storage")
    database_url: str | None = None  # defaults to sqlite under data_dir
    host: str = "127.0.0.1"
    port: int = 8000
    ffmpeg_path: str | None = None
    ffmpeg_preset: str = "medium"  # libx264 preset; use ultrafast in tests
    fonts_dir: Path = Field(default=REPO_ROOT / "assets" / "fonts")
    models_dir: Path = Field(default=API_ROOT / "models")

    # --- limits / security ----------------------------------------------
    max_upload_mb: int = 2048
    max_duration_hours: float = 12.0
    max_workers: int = 1
    rate_limit_per_minute: int = 60  # mutating API calls per IP
    cors_origins: str = "*"

    # --- AI providers ------------------------------------------------------
    transcription_provider: str = "auto"  # auto|vosk|faster-whisper|openai-compatible|none
    vosk_model_path: str | None = None  # defaults to models_dir/vosk-model-small-en-us-0.15
    transcription_api_base: str | None = None  # OpenAI-compatible /v1 base
    transcription_api_key: str | None = None
    transcription_model: str = "whisper-1"

    translation_provider: str = "auto"  # auto|rule-based|openai-compatible
    llm_api_base: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_highlights: bool = False  # blend LLM semantic scores into deterministic scoring

    vision_provider: str = "auto"  # auto|opencv|none

    # --- clip generation ----------------------------------------------------
    clip_target_seconds: int = 30
    clip_min_seconds: int = 15
    clip_max_seconds: int = 60
    clip_count: int = 10
    clip_gap_seconds: float = 2.0

    @property
    def resolved_ffmpeg(self) -> str:
        if self.ffmpeg_path:
            return self.ffmpeg_path
        found = _resolve_ffmpeg()
        if not found:
            raise RuntimeError(
                "FFmpeg not found. Install ffmpeg or `pip install imageio-ffmpeg`. "
                "Set C2C_FFMPEG_PATH to override."
            )
        return found

    @property
    def effective_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{self.data_dir / 'clicktoclip.db'}"


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
        _settings.data_dir.mkdir(parents=True, exist_ok=True)
    return _settings


def override_settings(settings: Settings) -> None:
    """Used by tests to swap in isolated settings."""
    global _settings
    _settings = settings
