# FreeSky MCP server

`freesky mcp` serves a safety-gated Model Context Protocol server over stdio,
so Claude Code, Codex, Cursor or OpenCode can observe and act on your desktop
through FreeSky. No account or API key is needed for the server itself.

```bash
freesky mcp --print-config          # all clients
freesky mcp --print-config claude   # Claude Code (.mcp.json)
freesky mcp --print-config codex    # Codex (~/.codex/config.toml)
freesky mcp --print-config cursor   # Cursor (~/.cursor/mcp.json)
freesky mcp                         # run the server (stdio)
freesky mcp --confirm-all           # every action needs local Confirm
```

A ready skill file for coding agents lives at `skills/freesky/SKILL.md`.

## Tools

| Tool | What it does |
| --- | --- |
| `desktop_observe` | Screenshot + numbered controls (Windows UIA) + `envelope_id` |
| `desktop_act` | One action against the newest envelope |
| `overlay_annotate` | Circle/box/arrow/text annotation (`overlay_available` reports headless mode) |
| `session_status` | State, envelope age, deadband, last stop ack ms |
| `session_resume` | Resume after takeover, once the user is quiet |
| `session_stop` | Stop now, release held keys/buttons, measured ack ms |

## Safety model

- **Stale-coordinate fencing.** Every observation returns an `envelope_id`.
  `desktop_act` must present the newest one within 30 seconds; a new
  observation invalidates older envelopes and each envelope allows exactly
  one action. Coordinates from an old screen cannot be replayed.
- **Local-only Confirm.** Actions that send/pay/delete/submit (flagged
  `sensitive`, or hitting a risky control) block on a native dialog on this
  machine. There is no MCP tool to approve, so the agent's synthetic input
  cannot bypass it. If no dialog can be shown, the action is refused.
- **Instant takeover.** Moving the physical mouse past a 40px deadband or
  pressing any key pauses the session and kills the envelope; resume is
  refused until 1.5s of quiet. Double-Escape stops the session and releases
  held keys/buttons. `session_stop`/`session_status` report the measured
  stop acknowledgement in milliseconds (measured on your machine, not a
  marketing number).
- `--no-takeover` disables the monitor (headless/CI); Confirm and fencing
  still apply.

## Honest limits

- Standalone `freesky mcp` has no Electron overlay, so annotations are
  recorded and reported with `overlay_available: false` instead of drawn.
- Numbered controls need Windows UI Automation; elsewhere the agent works
  from screenshot pixels, and risky-control hit-testing has no list to check.
- Global input hooks need a desktop session (X11/Windows/macOS permissions);
  headless runs report `takeover_monitor: false` in `session_status`.

Feature set inspired by DeskDive's MCP and kill-switch design; implemented
clean-room in Python, no DeskDive code used. See `NOTICE.md`.
