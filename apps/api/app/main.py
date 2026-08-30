"""Click to Clip API — FastAPI application entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import db
from .api.routes import router
from .config import get_settings
from .errors import C2CError
from .services.jobs import get_worker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    get_worker().start()
    yield
    get_worker().stop()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Click to Clip API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    settings = get_settings()
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(C2CError)
    async def c2c_error_handler(_: Request, exc: C2CError):
        return JSONResponse(status_code=422, content={"error": exc.to_dict()})

    @app.exception_handler(Exception)
    async def unhandled_handler(_: Request, exc: Exception):
        logging.getLogger("c2c").exception("unhandled error: %s", exc)
        return JSONResponse(status_code=500, content={
            "error": {
                "code": "internal_error",
                "message": "The server hit an unexpected error.",
                "hint": "Check the server logs. You can retry your request.",
                "retryable": True,
                "log": f"{type(exc).__name__}: {exc}",
            }
        })

    app.include_router(router, prefix="/api")

    @app.get("/api/health")
    def health():
        ffmpeg = None
        try:
            ffmpeg = settings.resolved_ffmpeg
        except RuntimeError:
            pass
        return {
            "ok": True,
            "service": "click-to-clip-api",
            "ffmpeg": ffmpeg is not None,
            "transcription": _transcription_status(),
        }

    return app


def _transcription_status() -> str:
    try:
        settings = get_settings()
        from .ai import transcription as asr
        provider, note = asr.resolve_transcription_provider(settings)
        return provider.name if provider else "unavailable"
    except Exception:
        return "unavailable"


app = create_app()
