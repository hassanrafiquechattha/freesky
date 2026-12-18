<p align="center">
  <img src="docs/assets/logo.svg" width="112" alt="FreeSky logo">
</p>

<h1 align="center">FreeSky</h1>

<p align="center">
  <b>Tell your computer what to do. Watch it happen — free and local-first.</b><br>
  An open-source desktop agent that sees your screen, clicks, types, points and annotates.<br>
  Windows · macOS · Linux · Ollama / LM Studio by default · any vision model
</p>

<p align="center">
  <a href="https://github.com/hassanrafiquechattha/freesky/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/hassanrafiquechattha/freesky/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-2563eb"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-2563eb">
  <img alt="Local first" src="https://img.shields.io/badge/local--first-no%20API%20key-16a34a">
</p>

FreeSky is an independent open-source desktop agent inspired by the idea behind
OpenAI's Skydive: speak or type a task, and an agent watches the screen and
acts in your apps while you stay in charge.

The difference is the starting point. **FreeSky defaults to a free model on
your own computer** through Ollama, with LM Studio also supported. No account,
no API key and no paid plan are required. Cloud providers remain optional if
you already use them.

> FreeSky is not affiliated with, endorsed by, or connected to OpenAI.

## Why FreeSky?

| | FreeSky | Typical Skydive-style alternatives |
| --- | --- | --- |
| Default model | **Local Ollama** — free, private, no key | Often a paid cloud plan or API key |
| Platforms | Windows, macOS and Linux engine; Electron desktop shell | Frequently Mac-first or Windows-only |
| Safety | Review for sensitive actions, **dry-run mode**, redacted action descriptions/logs | Review varies; dry-run is uncommon |
| Fast commands | Exact local commands run with **no model call** (`freesky commands`) | Most requests wait for the model |
| Privacy | Screenshots go only to the provider you choose; local mode keeps them on your PC | Depends on the provider |
| Compatibility | Reads legacy OpenSky config/env/keychain entries | Usually a clean break |
| Source | MIT, readable and forkable | Mixed |

This is a positioning comparison, not a benchmark claim. Model quality still
depends heavily on the vision model and hardware you choose.

## Quick start — Windows, free local mode

You need Python 3.10+ and [Ollama](https://ollama.com/) with a vision model.

```powershell
git clone https://github.com/hassanrafiquechattha/freesky.git
cd freesky
powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1
.venv\Scripts\freesky.exe setup --local ollama
# Run the exact ollama pull command FreeSky recommends for your RAM/GPU.
# FreeSky itself never downloads a model for you.
.venv\Scripts\freesky.exe doctor
.venv\Scripts\freesky.exe run --dry-run "open the Wi-Fi settings"  # private: sends no screenshot
```

When the dry run looks right, remove `--dry-run` to let FreeSky act. It will
still ask before sensitive actions such as sending, deleting, paying or
granting access.

For voice input during setup:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1 -Voice
```

## Quick start — macOS / Linux

```bash
git clone https://github.com/hassanrafiquechattha/freesky.git
cd freesky
./scripts/setup.sh ollama
.venv/bin/freesky setup --local ollama
# Run the exact ollama pull command FreeSky recommends for your RAM/GPU.
.venv/bin/freesky doctor
.venv/bin/freesky run --dry-run "open example.com and scroll to the bottom"  # private: sends no screenshot
```

Linux screen capture/input works best in an X11 session. macOS needs Screen
Recording and Accessibility permission for the terminal/Python process.

## Desktop app

The Electron shell in `desktop/` provides the floating bar, overlay, settings,
tray icon and voice flow. It talks to the Python engine over JSON lines.

```bash
cd desktop
npm ci
npm run typecheck
npm start
```

The desktop shell expects the project `.venv` from the setup step. Set
`FREESKY_PYTHON` to use a different Python interpreter
(`OPENSKY_PYTHON` is still accepted).

## What it can do

- **Act in apps:** click, double-click, right-click, drag, scroll, type and
  press shortcuts.
- **Use real controls:** on Windows, UI Automation lists foreground-window
  buttons, fields, links and menus so the model can press a numbered control
  instead of guessing pixels. Password fields are excluded.
- **Show, don't just tell:** point at controls and draw circles, boxes, arrows
  and labels on a transparent overlay.
- **Talk or type:** voice flow in the desktop app, or `freesky run "..."` in a
  terminal.
- **Skip the model for everyday commands:** zoom, scroll, tabs, copy/paste,
  screenshot, clipboard history, emoji panel, dictation, task view, snap
  left/right, media play/pause/next/previous, and opening Downloads,
  Documents, Desktop, Pictures, Music, Videos or Home. Run
  `freesky commands` for the list.
- **Stay interruptible:** stop from the bar/hotkey, take over the mouse or
  keyboard, or steer the task while it works.

## Safety model

FreeSky controls a real mouse and keyboard, so the defaults matter:

- Sensitive actions require review: sending, posting, deleting, paying,
  submitting, publishing, transferring, uninstalling, authorizing or granting
  access. A whole model turn is preflighted, so review happens before any
  setup typing/clicking in the same batch runs.
- Risky controls are caught by name even if the model forgets to flag them,
  including coordinate clicks/drags hit-tested against the Windows UI
  Automation control list. On platforms without that list, coordinate
  targets cannot be named this way — a known limitation.
- Voice consent: the wake word ("Sky") is on by default (the hotkey/mic
  button wakes FreeSky for one sentence), destructive local commands ask
  first, a spoken "yes" cannot confirm send/pay/delete/grant actions (press
  Allow on screen), and Start with Windows is opt-in from the tray.
- Executable/installer/script targets require review.
- **Dry-run mode** plans actions without moving the mouse, typing, opening
  apps or drawing overlays: `freesky run --dry-run "..."`, or enable it in
  Settings. Dry-run is **private by default**: no screenshot, window title
  or selected text is sent to the provider, and the screenshot tool captures
  nothing; add `--look` only if you want the model to plan from your screen
  (with a cloud provider that screenshot leaves your PC). The CLI prints a
  numbered plan and can export it with `--plan-out plan.md` or
  `--plan-out plan.json` (`--plan-format` forces text, Markdown or JSON).
  Exported arguments are secret-redacted and plan files are owner-only
  where the OS supports it.
- Action descriptions and optional word logs redact emails, URL query strings,
  password/token assignments, long tokens and card-like numbers.
- API keys, when you choose a cloud provider, live in the OS credential store,
  never in `config.json`, and are bound to one endpoint origin: a stored key
  is never sent to a different typed endpoint, and real keys over
  non-loopback `http://` are refused.
- Screenshots and microphone audio are not stored by FreeSky. Logs omit what
  you said unless you explicitly enable `FREESKY_LOG_WORDS=1`; even then,
  common secrets are redacted.

Read [SECURITY.md](SECURITY.md) before using FreeSky on a machine with
sensitive work open. On-screen content can attempt prompt injection; the
review step and dry-run mode reduce risk but do not eliminate it.

## Models

FreeSky speaks the OpenAI-compatible Chat Completions API. The model needs
**vision + tool calling**.

### Free/local first

Start with hardware guidance. FreeSky checks RAM and, when `nvidia-smi` is
available, GPU VRAM; recommends a conservative Qwen3-VL tier; checks whether
the local server is reachable; and prints exact next commands. It downloads
nothing.

```bash
freesky setup --local ollama
freesky models recommend --provider lmstudio
freesky setup --local ollama --apply  # writes config only, still no download
freesky doctor
```

Manual equivalent:

```bash
freesky init --local ollama --model qwen3-vl:8b-instruct
freesky doctor
```

or:

```bash
freesky init --local lmstudio --model local-model
freesky doctor
```

`freesky doctor` checks that the local server is reachable and that the chosen
model is listed. Use `freesky doctor --no-screen` in headless/CI environments,
and `freesky doctor --ping` to send one tiny model request.

### Optional providers

Settings and `freesky init --provider ...` also support OpenAI, Anthropic,
Google Gemini, xAI, Groq, Mistral, Together, OpenRouter, Fireworks, DeepInfra,
GitHub Models, custom OpenAI-compatible endpoints, and signed-in vendor CLIs
where upstream support exists. These are optional; FreeSky's default path is
local and free.

Environment overrides:

- `FREESKY_PROVIDER`, `FREESKY_MODEL`, `FREESKY_BASE_URL`
- `FREESKY_API_KEY`, `FREESKY_HOME`, `FREESKY_PYTHON`
- Legacy `OPENSKY_*` equivalents are still read.

## Configuration

`freesky init` writes `~/.freesky/config.json`. If that file does not exist
yet, FreeSky reads a legacy `~/.opensky/config.json` until it saves its own.
Keys saved in the old OpenSky keychain service are also read as a fallback;
new keys are saved under FreeSky.

Useful settings include `confirm_all_actions`, `dry_run_actions`,
`mouse_speed`, `max_steps`, `screenshot_max_width`, `wake_word`, custom
`instructions`, microphone choice and caption speech.

## Architecture

```text
Voice / text
    │
    ▼
Electron shell (desktop/) ──JSON lines──► Python engine (src/opensky/engine.py)
    │                                      │
    │                                      ├─ local commands (no model)
    │                                      ├─ agent loop + safety review
    │                                      ├─ screenshot + UI Automation controls
    │                                      └─ mouse/keyboard executor
    ▼
Overlay, bar, settings, tray
```

The implementation package intentionally keeps the internal `opensky` import
name for compatibility with upstream code and tests. The public distribution,
CLI and desktop app are FreeSky; `from freesky import __version__`,
`python -m freesky`, and the legacy `opensky` CLI alias all work.

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Development

```bash
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest -q

cd desktop
npm ci
npm run typecheck
npx oxlint
```

On headless Linux, run Python tests under Xvfb because `pynput` connects to X
when imported:

```bash
xvfb-run -a .venv/bin/python -m pytest -q
```

## Releases

Tagged releases build the Windows desktop installer/portable zip and a source
archive in GitHub Actions, publish `SHA256SUMS.txt`, and verify those
checksums before upload. The Windows installer is **not code-signed yet**, so
SmartScreen may warn on first run; verify the checksum from the release page
before opening it.

## MCP server for coding agents

Claude Code, Codex, Cursor or OpenCode can drive your desktop through
FreeSky's safety-gated MCP server — no account or API key needed:

```bash
freesky mcp --print-config   # ready-to-paste config for each client
freesky mcp                  # stdio server: observe / act / annotate / stop
```

Safety the agent cannot bypass: **stale-coordinate fencing** (each
observation's envelope allows one action, expires in 30s), **local-only
Confirm** for send/pay/delete actions (a native dialog only a person at
this machine can approve — there is no approve tool), and **instant
takeover** (mouse past a 40px deadband or any keypress pauses; double-Esc
stops and releases held keys, with measured stop-ack ms). Details:
[docs/MCP.md](docs/MCP.md) · agent skill: `skills/freesky/SKILL.md`.
Feature set inspired by DeskDive; clean-room implementation, no code copied.

## Roadmap

1. Windows release polish and demo: signed installer, hero GIF, screenshots,
   a 60-second demo and honest proof points from real use.
2. Guide mode (show, don't act) and Private App modes.
3. ~~Safety-gated MCP server~~ — shipped in v0.6.0 (`freesky mcp`).
4. Saved workflows.
5. Per-app policies.
6. Roman Urdu / Urdu commands.

Also planned: first-run local-model picker in the desktop app (CLI guidance
shipped in v0.5.0), better dry-run plan view in the desktop bar, macOS
packaging polish and Wayland support investigation.

## Attribution

FreeSky is built on the MIT-licensed
[OpenSky](https://github.com/Abhishek764/opensky) project by Abhishek and
OpenSky contributors. Their copyright and license notice are preserved in
[LICENSE](LICENSE), with additional attribution in [NOTICE.md](NOTICE.md).
FreeSky's local-first defaults, hardware-aware local-model guidance, dry-run
plans/exports, redaction, setup scripts, expanded local commands, branding
and documentation are maintained in this
repository by Hassan Rafique Chattha and contributors.

## License

MIT. See [LICENSE](LICENSE).
