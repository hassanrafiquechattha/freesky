---
name: freesky
description: Drive the user's desktop through FreeSky's safety-gated MCP server (observe, click, type) with envelope fencing and local-only Confirm.
---

# FreeSky desktop control (MCP)

FreeSky is a free, local-first desktop agent. Its MCP server lets you see and
act on the user's screen while the user stays in charge.

## Setup (one paste)

```bash
freesky mcp --print-config          # Claude Code / Codex / Cursor / OpenCode snippets
freesky mcp --print-config claude   # just one client
```

Add the printed block to your client's MCP config, then restart the client.
No API key or account is needed for the MCP server itself.

## Tools

- `desktop_observe` — screenshot + numbered controls (Windows) + `envelope_id`.
- `desktop_act` — one action (`click`, `type_text`, `press_keys`, `press`,
  `scroll`, `drag`, `open`, `wait`) with the newest `envelope_id`.
  Coordinates are screenshot pixels. Mark `sensitive: true` in args for
  anything that sends, pays, deletes or submits.
- `overlay_annotate` — circle/box/arrow/text annotation on the newest envelope.
- `session_status` / `session_resume` / `session_stop`.

## Rules you must follow

1. **Observe before every act.** Envelopes expire in 30s, are invalidated by
   a new observation, and are consumed by one action. Never reuse coordinates
   from an old screenshot — re-observe instead.
2. **Confirm is local-only.** Risky actions block on a dialog on the user's
   machine. There is no tool to approve it; do not try to click it, and do
   not retry a refused action without telling the user.
3. **Takeover means stop.** If an act returns "paused", the user grabbed the
   mouse/keyboard. Wait for quiet, call `session_resume`, then re-observe.
   Double-Escape stops the session entirely.
4. Prefer numbered `press` controls over raw coordinates when listed.
5. Never type passwords, OTPs or payment details. Ask the user to do that.
