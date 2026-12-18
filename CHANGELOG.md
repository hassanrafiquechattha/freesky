# Changelog

## 0.6.0 — 2026-12-19

Safety-gated MCP server + instant takeover (feature set inspired by
DeskDive, clean-room implementation, no code copied):

- `freesky mcp` serves MCP over stdio for Claude Code / Codex / Cursor /
  OpenCode: `desktop_observe`, `desktop_act`, `overlay_annotate`,
  `session_status`, `session_resume`, `session_stop`.
  `freesky mcp --print-config [claude|codex|cursor|opencode]` prints
  ready-to-paste config; `skills/freesky/SKILL.md` teaches coding agents
  the rules. No account or API key needed for the server.
- Stale-coordinate fencing: each observation's envelope allows exactly one
  action, expires in 30s, and is invalidated by a newer observation or a
  physical takeover.
- Local-only Confirm: send/pay/delete/submit actions block on a native
  dialog on this machine. There is no MCP approve tool, so synthetic agent
  input cannot bypass it; no dialog available means refused (fail closed).
  `--confirm-all` extends Confirm to every action.
- Instant takeover / kill switch: physical mouse past a 40px deadband or
  any keypress pauses; resume needs 1.5s of quiet; double-Escape stops and
  releases held keys/buttons. Stop acknowledgement is measured and reported
  in ms by `session_stop`/`session_status`.
- Honest limits: standalone MCP has no Electron overlay (annotations report
  `overlay_available: false`), numbered controls need Windows UIA, and
  global input hooks need a desktop session.

## 0.5.1 — 2026-12-18

Security patch from an independent review of 0.5.0 (whose release was
cancelled before publishing; use 0.5.1):

- API keys are origin-bound: preset/env/keychain keys are never sent to a
  typed custom endpoint, custom/STT keys are saved per endpoint origin, and
  real keys over non-loopback `http://` are refused. Keys saved for custom
  endpoints before 0.5.1 may need re-entering in Settings.
- Coordinate click/double-click/right-click/drag/scroll targets are
  hit-tested against the Windows UI Automation control list, so risky
  controls (Delete, Trash, Send, Pay…) require review even without a
  numbered `press`. All action tool schemas carry `sensitive`/`reason`.
- A streamed turn is buffered and preflighted: if any step needs review,
  the whole batch is confirmed before any typing/clicking runs.
- Voice consent: wake word ("Sky") is on by default, destructive
  deterministic commands (close tab/window, lock, delete/backspace, cut)
  ask for visual confirmation, a spoken "yes" cannot confirm
  send/pay/delete/grant actions, and Start with Windows is opt-in from the
  tray (never enabled on first run).
- Dry-run is private by default: no screenshot, window title or selected
  text is sent to the provider and the screenshot tool captures nothing.
  `freesky run --dry-run --look` explicitly opts into sending a screenshot.
  Plan files are written with owner-only permissions where supported, and
  redaction also covers Authorization/Bearer values, URL userinfo, JWTs and
  common API-key prefixes.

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
