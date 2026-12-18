"""Safety-gated MCP server over stdio (clean-room implementation).

Lets a coding agent (Claude Code, Codex, Cursor, ...) observe and act on the
desktop through FreeSky, with three safety properties the agent cannot bypass:

1. **Stale-coordinate fencing** — every observation returns an envelope id.
   ``desktop_act`` must present the newest envelope id, unexpired, and the
   envelope is consumed by the first action. Coordinates from an old screen
   can never be replayed against a new one.
2. **Local-only Confirm** — actions that need review (send/pay/delete/...)
   block on a native dialog on this machine. There is deliberately no MCP
   tool to approve: synthetic input from the agent cannot click Allow.
   If no dialog can be shown, the action is refused (fail closed).
3. **Instant takeover / kill switch** — physical mouse movement past a
   deadband or any keypress pauses the session; double-Escape stops it and
   releases held keys/buttons. Stop acknowledgement time is measured and
   reported by ``session_status`` / ``session_stop``.

Feature set inspired by DeskDive's MCP/kill-switch design; no DeskDive code
was used. See NOTICE.md.
"""

from __future__ import annotations

import base64
import json
import sys
import threading
import time
import uuid
from typing import Callable

from opensky import __version__, safety
from opensky.monitor import MOUSE_SLACK, RESUME_AFTER, InputMonitor

ENVELOPE_TTL = 30.0  # seconds an observation stays actionable
PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "desktop_observe",
        "description": "Capture the screen. Returns a screenshot, the numbered controls (Windows), "
                       "and an envelope_id that desktop_act must present. Each new observation "
                       "invalidates older envelopes.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "desktop_act",
        "description": "Perform one desktop action against the newest observation envelope. "
                       "Actions that send/pay/delete/submit block on a local Confirm dialog "
                       "that only a person at this machine can approve.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "envelope_id": {"type": "string", "description": "from the latest desktop_observe"},
                "action": {"type": "string", "enum": ["click", "double_click", "right_click", "drag",
                                                       "type_text", "press_keys", "scroll", "press", "open", "wait"]},
                "args": {"type": "object", "description": "action arguments; coordinates in screenshot pixels"},
            },
            "required": ["envelope_id", "action"],
        },
    },
    {
        "name": "overlay_annotate",
        "description": "Record an annotation (circle/box/arrow/text) against the newest envelope. "
                       "Drawn on the desktop overlay when one is attached; headless MCP reports overlay_available=false.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "envelope_id": {"type": "string"},
                "shape": {"type": "string", "enum": ["circle", "box", "arrow", "text"]},
                "x": {"type": "number"}, "y": {"type": "number"},
                "w": {"type": "number"}, "h": {"type": "number"},
                "x2": {"type": "number"}, "y2": {"type": "number"},
                "text": {"type": "string"}, "color": {"type": "string"},
            },
            "required": ["envelope_id", "shape", "x", "y"],
        },
    },
    {
        "name": "session_status",
        "description": "Session state: active/paused/stopped, envelope age, last stop ack ms.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "session_resume",
        "description": "Resume after a physical takeover pause. Refused until the user has been "
                       "quiet for the resume window. Cannot approve a Confirm.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "session_stop",
        "description": "Stop the session now: release held keys/buttons, invalidate envelopes. "
                       "Returns measured acknowledgement time in ms.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]

TOOL_NAMES = {t["name"] for t in TOOLS}


def local_confirm(description: str) -> bool:
    """Native dialog on this machine. Fail closed when no GUI is available.

    This is the Confirm gate: the MCP client has no tool that can answer it,
    and FreeSky's own synthetic input is not used to click it.
    """
    try:
        import tkinter
        from tkinter import messagebox

        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            return bool(messagebox.askokcancel(
                "FreeSky — allow this action?",
                f"An agent connected over MCP wants to:\n\n{description}\n\n"
                "Allow only if you are sitting at this machine and expect this.",
                parent=root,
            ))
        finally:
            root.destroy()
    except Exception:
        return False


class McpSession:
    """One MCP desktop session: envelope fencing, pause/stop, measured ack."""

    def __init__(self, toolbox, confirm: Callable[[str], bool] = local_confirm,
                 confirm_all: bool = False, clock: Callable[[], float] = time.monotonic,
                 takeover: bool = True):
        self.toolbox = toolbox
        self.confirm = confirm
        self.confirm_all = confirm_all
        self.clock = clock
        self.state = "active"  # active | paused | stopped
        self._envelope: dict | None = None
        self._paused_at = 0.0
        self._stop_ack_ms: float | None = None
        self._lock = threading.Lock()
        self.monitor: InputMonitor | None = None
        if takeover:
            self.monitor = InputMonitor(
                "<ctrl>+<alt>+<space>", toolbox.executor,
                on_hotkey=lambda: None,
                on_stop=lambda why: self.stop(why),
                on_takeover=self._on_takeover,
            )

    # -- kill switch -----------------------------------------------------
    def start_monitor(self) -> None:
        if self.monitor is not None:
            try:
                self.monitor.start()
                self.monitor.arm()
            except Exception:
                self.monitor = None  # headless: no global input hooks

    def _on_takeover(self, _seconds: float) -> None:
        with self._lock:
            if self.state == "active":
                self.state = "paused"
                self._paused_at = self.clock()
                self._envelope = None  # screen may have changed under us

    def stop(self, _why: str = "session_stop") -> float:
        """Halt + release held input; returns measured ack in ms."""
        start = self.clock()
        with self._lock:
            self.state = "stopped"
            self._envelope = None
        release = getattr(self.toolbox.executor, "release_all", None)
        if release is not None:
            try:
                release()
            except Exception:
                pass
        if self.monitor is not None:
            self.monitor.disarm()
        self._stop_ack_ms = round((self.clock() - start) * 1000, 2)
        return self._stop_ack_ms

    # -- tools ------------------------------------------------------------
    def observe(self) -> dict:
        if self.state == "stopped":
            return _err("session stopped; restart freesky mcp to act again")
        shot = self.toolbox.look()
        controls = self.toolbox.observe(shot)
        envelope = {
            "id": uuid.uuid4().hex,
            "at": self.clock(),
            "width": shot.width,
            "height": shot.height,
        }
        with self._lock:
            self._envelope = envelope
        meta = {
            "envelope_id": envelope["id"],
            "width": shot.width,
            "height": shot.height,
            "scale": shot.scale,
            "expires_in_s": ENVELOPE_TTL,
            "state": self.state,
            "controls": controls or None,
        }
        return {"content": [
            {"type": "image", "data": base64.b64encode(shot.jpeg()).decode("ascii"), "mimeType": "image/jpeg"},
            {"type": "text", "text": json.dumps(meta)},
        ]}

    def _fence(self, envelope_id: str) -> str | None:
        """None when the envelope is fresh and current; else the refusal."""
        if self.state == "stopped":
            return "session stopped"
        if self.state == "paused":
            return "paused: the user took over (mouse/keyboard). Wait, then session_resume."
        env = self._envelope
        if env is None or envelope_id != env["id"]:
            return "stale envelope: observe again and act on the newest envelope_id"
        if self.clock() - env["at"] > ENVELOPE_TTL:
            return f"envelope expired (>{ENVELOPE_TTL:.0f}s): observe again"
        return None

    def act(self, envelope_id: str, action: str, args: dict) -> dict:
        refusal = self._fence(envelope_id)
        if refusal:
            return _err(refusal)
        args = dict(args or {})
        control = self.toolbox.control_at(action, args)
        if safety.needs_review(action, args, self.confirm_all, control):
            description = safety.describe(action, args, control)
            # Local physical approval only. No MCP tool can answer this, and
            # the monitor looks away so the user's click on Allow is not a takeover.
            if self.monitor is not None:
                with self.monitor.paused():
                    approved = self.confirm(description)
            else:
                approved = self.confirm(description)
            if not approved:
                with self._lock:
                    self._envelope = None
                return _err(f"not approved locally: {description}")
        with self._lock:
            self._envelope = None  # one action per envelope; screen will change
        result = self.toolbox.call(action, args)
        return _text(result.text, ok=result.ok)

    def annotate(self, params: dict) -> dict:
        refusal = self._fence(str(params.get("envelope_id", "")))
        if refusal:
            return _err(refusal)
        args = {k: params[k] for k in ("shape", "x", "y", "w", "h", "x2", "y2", "text", "color") if k in params}
        result = self.toolbox.call("annotate", args)
        overlay_available = type(self.toolbox.overlay).__name__ != "NullOverlay"
        return _text(json.dumps({"annotation": result.text, "overlay_available": overlay_available}), ok=result.ok)

    def status(self) -> dict:
        env = self._envelope
        return _text(json.dumps({
            "state": self.state,
            "envelope_age_s": round(self.clock() - env["at"], 2) if env else None,
            "mouse_deadband_px": MOUSE_SLACK,
            "resume_after_quiet_s": RESUME_AFTER,
            "takeover_monitor": self.monitor is not None,
            "last_stop_ack_ms": self._stop_ack_ms,
        }))

    def resume(self) -> dict:
        if self.state == "stopped":
            return _err("session stopped; restart freesky mcp")
        if self.state == "paused" and self.clock() - self._paused_at < RESUME_AFTER:
            return _err(f"user still active: wait {RESUME_AFTER:.1f}s of quiet before resume")
        with self._lock:
            self.state = "active"
            self._envelope = None  # must observe fresh after a takeover
        if self.monitor is not None:
            self.monitor.arm()
        return _text("resumed; observe before acting")

    def call_tool(self, name: str, params: dict) -> dict:
        if name == "desktop_observe":
            return self.observe()
        if name == "desktop_act":
            return self.act(str(params.get("envelope_id", "")), str(params.get("action", "")),
                            params.get("args") or {})
        if name == "overlay_annotate":
            return self.annotate(params)
        if name == "session_status":
            return self.status()
        if name == "session_resume":
            return self.resume()
        if name == "session_stop":
            return _text(json.dumps({"stopped": True, "ack_ms": self.stop()}))
        return _err(f"unknown tool {name!r}")


def _text(text: str, ok: bool = True) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": not ok}


def _err(text: str) -> dict:
    return _text(text, ok=False)


def handle(session: McpSession, msg: dict) -> dict | None:
    """One JSON-RPC message in, one response out (None for notifications)."""
    method = msg.get("method", "")
    msg_id = msg.get("id")
    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "freesky", "version": __version__},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params") or {}
        try:
            result = session.call_tool(str(params.get("name", "")), params.get("arguments") or {})
        except Exception as e:  # never kill the stdio loop on one bad call
            result = _err(f"{type(e).__name__}: {e}")
    else:
        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def print_config(client: str = "all") -> str:
    """Ready-to-paste MCP config for Claude Code / Codex / Cursor / OpenCode."""
    server = {"command": "freesky", "args": ["mcp"]}
    blocks = {
        "claude": ("Claude Code — .mcp.json (project) or ~/.claude.json",
                   json.dumps({"mcpServers": {"freesky": server}}, indent=2)),
        "cursor": ("Cursor — ~/.cursor/mcp.json",
                   json.dumps({"mcpServers": {"freesky": server}}, indent=2)),
        "codex": ("Codex — ~/.codex/config.toml",
                  '[mcp_servers.freesky]\ncommand = "freesky"\nargs = ["mcp"]'),
        "opencode": ("OpenCode — opencode.json",
                     json.dumps({"mcp": {"freesky": {"type": "local",
                                                      "command": ["freesky", "mcp"], "enabled": True}}}, indent=2)),
    }
    if client != "all":
        title, body = blocks[client]
        return f"# {title}\n{body}\n"
    return "\n\n".join(f"# {title}\n{body}" for title, body in blocks.values()) + "\n"


def serve(confirm_all: bool = False, takeover: bool = True) -> int:
    """Run the MCP server on stdio until the client disconnects."""
    from opensky.actions import Executor
    from opensky.config import load_config
    from opensky.elements import make_reader
    from opensky.screen import capture, enable_dpi_awareness
    from opensky.tools import ToolBox

    enable_dpi_awareness()
    cfg = load_config()
    toolbox = ToolBox(Executor(cfg.mouse_speed),
                      capture=lambda: capture(cfg.screenshot_max_width, cfg.grid),
                      reader=make_reader())
    session = McpSession(toolbox, confirm_all=confirm_all or cfg.confirm_all_actions, takeover=takeover)
    session.start_monitor()
    print(f"freesky mcp {__version__}: stdio ready; double-Esc stops, mouse/keyboard takeover pauses",
          file=sys.stderr)
    try:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            response = handle(session, msg)
            if response is not None:
                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
            if session.state == "stopped" and msg.get("method") == "tools/call":
                pass  # stay up so the client can read status; envelopes are dead
    except KeyboardInterrupt:
        session.stop("keyboard interrupt")
    return 0
