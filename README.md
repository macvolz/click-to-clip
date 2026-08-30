<div align="center">

# Click to Clip

**Turn long videos into clips worth watching.**

Paste your video, let the pipeline find the best moments, and turn them into
ready-to-post clips — auto captions (English · Hinglish · Hindi), vertical
Shorts layouts, facecam-aware reframing, and downloads in MP4 + SRT/VTT/JSON.

Open source · Self-hostable · Your files stay on your server.

[Features](#features) · [Quickstart](#quickstart) · [Docker](#docker) ·
[API](#api-reference) · [Architecture](#architecture) ·
[Deployment modes](#deployment-modes-light--full) ·
[Hardware & limits](#hardware--limits) · [Privacy](#privacy) ·
[Contributing](CONTRIBUTING.md)

</div>

---

## Features

- **AI clip detection** — deterministic multi-signal scoring (audio energy,
  scene changes, transcript salience, hook strength) blended with an optional
  LLM semantic review. Every clip ships with a score (0–100) and a human-readable
  reason.
- **Top 10 highlights** — non-overlapping clip windows with virality scores,
  timestamps, titles, preview video and thumbnail per clip.
- **Generate more (deduped)** — re-scan the video for fresh, non-duplicate
  moments that don't overlap existing clips.
- **Clip editor** — trim in/out, aspect ratios (16:9, 9:16, 1:1, 4:5),
  layouts (*original, smart face-tracking, facecam-top, gameplay-top, split*),
  manual crop/zoom/pan, and a draggable manual facecam region.
- **Facecam detection** — small, stable facecam detection via local OpenCV
  Haar cascades with a confidence score. Confirm the detection, or drag your
  own region — you're always in control.
- **Automatic captions** — word-timed captions from the transcript. Three
  modes: **English**, **Hinglish** (creator-style), **Hindi (हिंदी)**.
  A full style editor (font, size, weight, colors, outline, shadow, box,
  word-by-word highlight, position) plus presets. Captions are **never burned
  in until you export**.
- **Downloads** — MP4 at 720p / 1080p / original resolution, caption files
  (SRT, VTT, JSON), and a portable project JSON. No watermarks, no accounts.
- **Real progress, real jobs** — a DB-backed async job queue with per-stage
  progress (metadata → audio → transcript → speech → scenes → scoring →
  clips → finalize) and meaningful, retryable errors. The UI polls the job,
  it never fakes progress.
- **Modular AI providers** — Transcription / Translation / Vision providers
  behind small interfaces. Local, open-source implementations by default;
  any OpenAI-compatible API can be switched in with env vars (no keys in code).

### Content policy

Click to Clip only processes content you own or are authorized to use.
YouTube links are **validated for metadata only** — the workflow then routes
you to upload a file you own. We deliberately do not implement (and refuse to
add) features that bypass YouTube's access controls, DRM, or paywalls.

## Quickstart

### Prerequisites

- Python 3.10+
- Node.js 18+ (for the web app)
- FFmpeg **or** nothing — the API ships a static FFmpeg fallback via
  [`imageio-ffmpeg`](https://github.com/imageio/imageio-ffmpeg), so a bare
  Python install just works.
- ~40 MB disk for the default small English speech model — fetched once with
  `make models` into `apps/api/models/` (see [LIGHT mode](#deployment-modes-light--full)).

### Run locally

```bash
git clone https://github.com/macvolz/click-to-clip.git
cd click-to-clip
make setup          # creates venvs + installs API & web dependencies
make models         # fetches the local speech model (~40 MB, one time)
make run            # starts the API (:8000) and the web app (:3000)
```

Open **http://localhost:3000**, paste a link or upload a file, and wait for
the top clips.

<details>
<summary>Manual setup (no make)</summary>

```bash
# API
cd apps/api
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

# Web
cd ../../apps/web
npm install
npm run dev   # http://localhost:3000, proxies /api → http://127.0.0.1:8000
```
</details>

### Docker

```bash
docker compose up --build
# web → http://localhost:3000   api → http://localhost:8000
```

All `C2C_*` variables from a local `.env` are passed through to the API
container (see [`.env.example`](.env.example)).

## Configuration

Copy `.env.example` to `.env` and edit. Every setting is optional and has a
sensible default. The most useful ones:

| Variable | Default | Purpose |
| --- | --- | --- |
| `C2C_TRANSCRIPTION_PROVIDER` | `auto` | `auto` / `vosk` / `faster-whisper` / `openai-compatible` / `none` |
| `C2C_VOSK_MODEL_PATH` | `apps/api/models/vosk-model-small-en-us-0.15` | local ASR model dir |
| `C2C_TRANSLATION_PROVIDER` | `auto` | `auto` / `rule-based` / `openai-compatible` |
| `C2C_LLM_API_BASE` / `C2C_LLM_API_KEY` / `C2C_LLM_MODEL` | — | any OpenAI-compatible endpoint for Hinglish/Hindi translation and optional highlight refinement |
| `C2C_LLM_HIGHLIGHTS` | `false` | blend LLM semantic scores into clip scoring |
| `C2C_MAX_UPLOAD_MB` | `2048` | upload size limit |
| `C2C_MAX_DURATION_HOURS` | `12` | max source length |
| `C2C_CLIP_COUNT` / `C2C_CLIP_TARGET_SECONDS` | `10` / `30` | how many clips, target length |
| `C2C_FFMPEG_PATH` | auto | point at a specific ffmpeg binary |
| `C2C_DATABASE_URL` | sqlite under data dir | e.g. Postgres for production |

**Never** commit your `.env`. The repo contains no API keys; any remote model
is enabled purely through environment variables.

## API reference

The API is prefixed with `/api`. Base flow:

```
POST /api/projects                          → { id }
POST /api/projects/{id}/upload              → { project, job }   (multipart "file")
POST /api/projects/{id}/source-url          → attach a validated URL (metadata only)
GET  /api/projects/{id}                     → { project, job, clips[] }
POST /api/sources/validate                  → provider metadata + policy note
GET  /api/jobs/{id}                         → { status, stage, progress, detail, error, stages[] }
POST /api/jobs/{id}/retry                   → re-run a failed job
POST /api/clips/generate                    → { job }   (deduped "more clips")
GET  /api/clips/{id}                        → clip detail
POST /api/clips/{id}/captions               → { mode, provider, note, segments[] }
GET  /api/clips/{id}/captions.srt|vtt|json?mode=...
POST /api/clips/{id}/export                 → { job }   (editor options)
GET  /api/clips/{id}/download?job_id=       → MP4 (202 until ready)
GET  /api/projects/{id}/export.json         → portable project data
GET  /api/presets/captions                  → caption style presets
GET  /api/medias/{pid}/(thumbs|previews|exports|media)/{name}
```

Export options (all optional, validated server-side):

```json
{
  "aspect": "9:16",
  "layout": "facecam_top",
  "quality": "1080",
  "start": 12.0, "end": 38.0,
  "zoom": 1.0, "pan": { "x": 0.5, "y": 0.5 },
  "facecam_box": { "x": 0.02, "y": 0.02, "w": 0.22, "h": 0.3 },
  "split_ratio": 0.4,
  "face_track": [{ "t": 0.0, "cx": 0.5 }],
  "captions": { "enabled": true, "mode": "hinglish", "style": { "…": "…" } }
}
```

Errors are structured: `{ "error": { "code", "message", "hint", "retryable" } }`
so the UI can show actionable, human-readable failures (rate limit, invalid
media, too large, no audio, …) and offer retry where it makes sense.

## Architecture

```
apps/
├── api/                      # FastAPI service (Python 3.10+)
│   └── app/
│       ├── main.py           # app factory, worker startup, CORS, error mapping
│       ├── config.py         # C2C_* settings (pydantic-settings)
│       ├── db.py             # SQLAlchemy models + session
│       ├── errors.py         # typed, user-facing error model
│       ├── ffmpegx.py        # ffmpeg/ffprobe wrapper (imageio-ffmpeg fallback)
│       ├── api/routes.py     # REST API
│       ├── services/
│       │   ├── jobs.py       # DB-backed job queue (QUEUED→RUNNING→READY/FAILED)
│       │   └── pipeline.py   # stage orchestration + caching
│       ├── features/
│       │   ├── audio_analysis.py   # energy / pauses (librosa-free, numpy)
│       │   ├── captions.py         # word-timed captions, ASS/SRT/VTT/JSON
│       │   ├── export.py           # single -filter_complex graph for all layouts
│       │   └── selection.py        # non-overlapping top-N picker
│       └── ai/                     # provider layers (replaceable)
│           ├── transcription.py    # auto|vosk|faster-whisper|openai-compatible
│           ├── translation.py      # auto|rule-based|openai-compatible
│           ├── highlights.py       # deterministic scoring + optional LLM blend
│           └── vision.py           # facecam detection (OpenCV Haar, local)
└── web/                      # Next.js 14 (App Router) + Tailwind
    └── src/
        ├── app/              # landing, studio flow, clip editor
        ├── components/       # ui kit, studio steps, editor panels, timeline
        └── lib/              # typed API client + contracts
```

Pipeline: **video → metadata → audio (16 kHz) → transcript → speech metrics →
scene changes → window scoring → top-N selection → previews → captions →
export**. Results are cached under `storage/projects/<id>/`, so re-exports and
"generate more" never redo the expensive analysis.

### Honest limitations

- Scoring is **deterministic signals + optional LLM refinement** — it's a
  strong heuristic, not a guarantee of "viral" content.
- The rule-based Hinglish/Hindi tier is a good offline approximation; for
  natural creator-style translations, point `C2C_LLM_API_BASE`/`KEY` at any
  OpenAI-compatible model (we make no "free forever" claims about any API).
- Facecam detection uses lightweight Haar cascades: good for a small, fairly
  static facecam; low-light or heavily moving cams may need a manual region.
- No per-speaker diarization yet (speech metrics are aggregate).
- YouTube ingestion is metadata-only by design (see [content policy](#content-policy)).

## Deployment modes: LIGHT vs FULL

**LIGHT (default, fully offline)** — everything runs locally:

- ASR: [Vosk](https://alphacephei.com/vosk/) small English model (~40 MB,
  Apache-2.0). Fetch it once with `make models` (or `scripts/fetch-models.sh`).
  No audio track → no captions, everything else still works.
- Translation: rule-based offline tier.
- Vision: local OpenCV facecam detection.
- Requires: CPU only, ~1 GB RAM, the model directory.
- This is the mode the test suite ships with (the Docker image expects the
  model to be mounted or fetched inside the container).

**FULL (best quality, optional)** — set env vars only:

- `C2C_TRANSLATION_PROVIDER=openai-compatible` + `C2C_LLM_API_BASE`/`KEY` →
  natural Hinglish/Hindi captions from any compatible endpoint
  (OpenAI, Groq, Together, a local Ollama with an OpenAI-compatible server, …).
- `C2C_LLM_HIGHLIGHTS=true` → semantic review blended into highlight scores.
- `C2C_TRANSCRIPTION_PROVIDER=openai-compatible` (or `faster-whisper` for a
  strong local model) for better transcription.

No keys are ever stored in code or the repo — only in your environment.

## Hardware & limits

| Task | LIGHT mode needs |
| --- | --- |
| Transcription (Vosk small) | ~2–6× realtime on a modern CPU (a 10-min video ≈ 20–60 s) |
| Scene detection | ~0.5–2× realtime (ffmpeg `select` scene score) |
| Facecam detection | a few seconds (sampled frames) |
| Export | ~0.5–3× realtime for 1080p (`-preset medium`) |

Defaults: uploads up to **2 GB** and **12 hours** (both configurable).
Mutating endpoints are rate-limited (default 60/min/IP). All storage paths are
project-scoped and traversal-safe; temp files are cleaned up after jobs.

## Privacy

- Files are processed on **your** server and served from **your** disk.
- Nothing is sent to any third party in LIGHT mode.
- In FULL mode, only the audio/text you explicitly opt into (transcript,
  translation prompts) is sent to the provider you configure.
- No accounts, no analytics, no telemetry.

## Development

```bash
make setup      # venvs + deps
make test       # API test suite (47 tests: units, API, pipeline)
make lint       # ruff (API) + eslint/typecheck (web)
make typecheck  # web: tsc --noEmit
make build      # web production build
make run        # API + web in dev mode
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow and
[SECURITY.md](SECURITY.md) for the security model and vulnerability reporting.

## License

MIT — see [LICENSE](LICENSE). Fonts (Inter, Noto Sans Devanagari) and the Vosk
model are used under their own open-source licenses (SIL OFL / Apache-2.0).
