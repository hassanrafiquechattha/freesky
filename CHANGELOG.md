# Changelog

## 0.5.0 — 2026-12-18

- Added `freesky setup --local` and `freesky models recommend`: RAM/GPU-aware
  Ollama and LM Studio guidance, local-server checks, exact next commands,
  optional config writing with `--apply`, and JSON output. FreeSky never
  downloads a model automatically.
- Dry-run now collects a numbered plan, marks review-required steps, redacts
  secrets from arguments, and exports text, Markdown or JSON with
  `--plan-format` / `--plan-out`.
- Added deterministic media commands (play/pause, next/previous track, stop)
  with platform guards, plus folder commands for Downloads, Documents,
  Desktop, Pictures, Music, Videos and Home.
- Release workflow now includes a source archive, checksum verification and
  explicit unsigned-installer notes. CI also builds the Python wheel.

FreeSky remains based on the MIT-licensed OpenSky project; see `NOTICE.md`.

## 0.4.0 — 2026-12-18

- Launched FreeSky as a free, local-first desktop agent based on OpenSky.
- Ollama became the default provider; LM Studio setup and local-server doctor
  checks were added.
- Added dry-run mode, secret redaction, expanded safety review, deterministic
  desktop commands, Windows/POSIX setup scripts and FreeSky branding/docs.
