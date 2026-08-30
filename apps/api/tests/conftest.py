"""Shared fixtures.

The sample video is generated once per test run with FFmpeg:
- 60 s, 640x360, 30 fps
- 4 hard scenes (15 s each) → scene detection has known cut points
- audio: real speech (Vosk test clip) + a loud burst + low background noise
  → energy analysis has a known loud region
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SPEECH_WAV = REPO / "tests" / "assets" / "vosk-test-speech.wav"


def _ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"


def _run(args: list[str], timeout: int = 600) -> None:
    proc = subprocess.run([_ffmpeg(), "-hide_banner", "-nostdin", *args],
                          capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-1500:]}")


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("media")

    # --- 4 scenes, 15s each ---------------------------------------------
    scenes = []
    for i, src in enumerate([
        "testsrc2=size=640x360:rate=30",
        "smptebars=size=640x360:rate=30",
        "testsrc=size=640x360:rate=30",
        "mandelbrot=size=640x360:rate=30",
    ]):
        p = d / f"scene{i}.mp4"
        _run(["-f", "lavfi", "-i", src, "-t", "15",
              "-c:v", "libx264", "-preset", "ultrafast", "-an", "-y", str(p)])
        scenes.append(p)
    concat_list = d / "concat.txt"
    concat_list.write_text("".join(f"file '{p}'\n" for p in scenes))
    vonly = d / "video_only.mp4"
    _run(["-f", "concat", "-safe", "0", "-i", str(concat_list),
          "-c", "copy", "-y", str(vonly)])

    # --- audio: speech + loud burst + faint noise --------------------------
    # speech: test clip (≈8s) looped x2, starting at 2s
    # burst:  loud 440 Hz tone 25–30s (energy spike the scorer should catch)
    audio = d / "audio.wav"
    _run([
        "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
        "-f", "lavfi", "-i", "anoisesrc=d=60:c=pink:a=0.02",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=5",
        "-stream_loop", "1", "-i", str(SPEECH_WAV),
        "-filter_complex",
        "[0:a]atrim=0:60[base];"
        "[1:a]atrim=0:60[noise];"
        "[2:a]aresample=16000,volume=1.5,adelay=25000|25000,apad,atrim=0:60[burst];"
        "[3:a]aresample=16000,volume=1.8,adelay=2000|2000,apad,atrim=0:60[speech];"
        "[base][noise]amix=inputs=2:duration=first:normalize=0[mix1];"
        "[mix1][burst]amix=inputs=2:duration=first:normalize=0[mix2];"
        "[mix2][speech]amix=inputs=2:duration=first:normalize=0,"
        "aformat=sample_rates=16000:channel_layouts=mono[out]",
        "-map", "[out]", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
        "-y", str(audio),
    ])

    out = d / "sample.mp4"
    _run(["-i", str(vonly), "-i", str(audio),
          "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
          "-c:a", "aac", "-b:a", "96k",
          "-shortest", "-movflags", "+faststart", "-y", str(out)])
    return out


@pytest.fixture(scope="session")
def api(sample_video, tmp_path_factory):
    """FastAPI TestClient with isolated settings + a started job worker."""
    import sys
    sys.path.insert(0, str(REPO / "apps" / "api"))

    from app import db
    from app.config import Settings, override_settings
    from app.main import create_app
    from app.services.jobs import get_worker

    data = tmp_path_factory.mktemp("data")
    settings = Settings(
        data_dir=data,
        ffmpeg_preset="ultrafast",
        clip_target_seconds=15,
        rate_limit_per_minute=100_000,
    )
    override_settings(settings)
    db.init_db()
    app = create_app()

    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        client._sample_video = str(sample_video)  # type: ignore[attr-defined]
        yield client
    get_worker().stop()


def wait_for_job(client, job_id: str, timeout: float = 300.0,
                 want_status: tuple[str, ...] = ("ready", "failed")) -> dict:
    import time
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        r = client.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200, r.text
        last = r.json()
        if last["status"] in want_status:
            return last
        time.sleep(1.0)
    raise AssertionError(f"job {job_id} not finished in {timeout}s: {last}")


def upload_sample(client) -> dict:
    """Create a project, upload the sample video, return (project, job)."""
    p = client.post("/api/projects", json={"title": "Sample Stream"}).json()
    with open(client._sample_video, "rb") as f:  # type: ignore[attr-defined]
        r = client.post(
            f"/api/projects/{p['id']}/upload",
            files={"file": ("sample.mp4", f, "video/mp4")},
        )
    assert r.status_code == 200, r.text
    data = r.json()
    return data["project"], data["job"]
