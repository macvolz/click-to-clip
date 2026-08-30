# Security

## Reporting a vulnerability

If you believe you have found a security vulnerability in Click to Clip,
please report it **privately** by opening a security advisory on this
repository (GitHub → Security → "Report a vulnerability"). Do not open a
public issue for security problems.

We aim to acknowledge reports within 48 hours and to ship a fix within 14
days where feasible.

## Security model

### Input validation

- **Uploads** — size-limited (`C2C_MAX_UPLOAD_MB`, default 2 GB), the file
  must probe as a decodable video (`ffprobe`), duration-limited
  (`C2C_MAX_DURATION_HOURS`, default 12 h). Non-media or truncated files
  fail with a structured, user-facing error.
- **URLs** — parsed and validated by the SourceProvider layer. Only YouTube
  watch/shorts/embed URLs are accepted today, and **only for metadata
  resolution** — the user then uploads an authorized file. No streaming,
  downloading or format extraction is performed, and there is no support
  for bypassing access controls, DRM or paywalls.
- **Paths** — all artifact reads (thumbnails, previews, exports, media) go
  through project-scoped resolvers that reject `..` traversal and any path
  outside the project's storage directory. Job/clip ids are validated
  against the database before use.
- **Filtergraphs** — user-controlled values that reach ffmpeg (caption text,
  font names, colors) are escaped for ASS and filtergraph embedding.

### Storage & temp files

- Everything lands under `C2C_DATA_DIR/projects/<id>/` (default
  `apps/api/storage`). Working files (16 kHz audio, ASS files) are cleaned
  up after the job; failed jobs leave no orphan temp files behind.
- The SQLite database lives under the data dir by default; point
  `C2C_DATABASE_URL` at Postgres for multi-instance deployments.

### Rate limiting & abuse

- Mutating endpoints (`upload`, `source-url`, `generate`, `export`, `retry`)
  are rate-limited per IP (`C2C_RATE_LIMIT_PER_MINUTE`, default 60).
- Export jobs are deduplicated by identical options, so hammering the
  endpoint does not re-render the same file.

### Secrets

- No API keys in code, config files or the repository. Remote providers are
  enabled exclusively through environment variables (`C2C_LLM_API_KEY`,
  `C2C_TRANSCRIPTION_API_KEY`, …).
- `.env` is git-ignored; `.env.example` documents every variable without
  values.

### Deployment notes

- Run behind a TLS-terminating proxy (Caddy/Nginx) in production and set
  `C2C_CORS_ORIGINS` to your real origin(s).
- Keep `C2C_MAX_WORKERS` conservative — jobs are CPU/IO heavy.
- Back up `C2C_DATA_DIR` (database + artifacts) if you need persistence.

## Known limitations (by design)

- YouTube ingestion is metadata-only. By design we will not add features to
  download or re-serve content behind YouTube's access controls.
- Rule-based Hinglish/Hindi translation is a heuristic; it is not
  cryptographic, not medical/legal-grade, and may produce imperfect text.
