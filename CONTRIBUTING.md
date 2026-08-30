# Contributing to Click to Clip

Thanks for your interest! Click to Clip is a community project — PRs, bug
reports and documentation fixes are all welcome.

## Ground rules

1. **Real functionality only.** Progress, scores and detections must reflect
   what actually happened — no faked states, placeholder data or "demo mode"
   pretending to be production.
2. **Privacy by default.** Anything that phones home must be opt-in via an
   environment variable and documented in the README + `.env.example`. No
   API keys in code, ever.
3. **Authorized content only.** We do not implement features that bypass
   YouTube's access controls, DRM or paywalls. PRs that add such features
   will be closed.
4. Be kind. Follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Development setup

```bash
git clone https://github.com/macvolz/click-to-clip.git
cd click-to-clip
make setup     # python venv + npm install
make models    # fetch the local speech model (~40 MB)
make run       # API :8000 + web :3000
```

### Quality gates (run all before opening a PR)

```bash
make test        # API test suite (unit + API + pipeline) — must pass
make lint        # ruff (API) + eslint (web)
make typecheck   # tsc --noEmit (web)
make build       # web production build
```

The API test suite includes a real end-to-end pipeline test (synthetic video
→ upload → analysis → clips → captions → export), so pipeline regressions are
caught automatically.

## Repository layout

- `apps/api` — FastAPI service. Provider interfaces live in `app/ai/`;
  pipeline stages in `app/services/pipeline.py`; the ffmpeg/ASS rendering in
  `app/features/export.py`.
- `apps/web` — Next.js 14 App Router. The API client is in `src/lib/api.ts`;
  page flows in `src/app/`; editor components in `src/components/editor/`.
- `assets/fonts` — bundled caption fonts (Inter, Noto Sans Devanagari).
- `scripts/` — model fetching and other maintenance scripts.

## Adding an AI provider

1. Implement the small provider interface in `apps/api/app/ai/`
   (see `transcription.py` for the pattern: `name` + capability methods).
2. Register it in the corresponding `resolve_*_provider` function.
3. Add config keys to `app/config.py` (env-only, documented in
   `.env.example`) and unit tests.
4. Prefer local/open-source; if the provider is remote, it must be opt-in
   via env vars and must degrade gracefully when unconfigured.

## Commit style

Small, focused commits with imperative messages ("Fix export offset for
pre-cropped layouts", "Add split-ratio slider to editor"). Keep generated
artifacts (media, models, databases, `node_modules`, `.next`) out of commits
— they are git-ignored on purpose.
