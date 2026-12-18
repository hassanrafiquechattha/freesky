"""Which actions need the user's review before they run.

Skydive pauses for review before actions like sending a message or deleting
files. We do the same: the model flags actions as `sensitive`, and a small set
of rules catch the obvious cases even when it forgets.
"""

from __future__ import annotations

import re

from opensky.actions import normalize_keys

ACTION_TOOLS = {"press", "click", "double_click", "right_click", "drag", "type_text", "press_keys", "scroll", "open"}

_RISKY_COMBOS = [
    {"shift", "delete"},
    {"alt", "f4"},
    {"command", "q"},
    {"command", "backspace"},
    {"command", "delete"},
    {"ctrl", "shift", "delete"},
]

_RISKY_OPEN_SUFFIXES = (".exe", ".msi", ".bat", ".cmd", ".ps1", ".sh", ".command", ".app", ".scr", ".vbs")

_RISKY_WORDS = ("rm -rf", "del /", "format ", "drop table", "shutdown", "mkfs", "curl ", "wget ",
                "invoke-expression", "iex ", "powershell -enc", "chmod +x", "sudo ")

# A control with one of these words in its name sends, pays, deletes or is otherwise hard to undo.
_RISKY_CONTROL = re.compile(r"\b(?:send|delete|remove|erase|discard|pay|buy|purchase|order|checkout|submit|post|publish|"
                            r"transfer|uninstall|reset|sign out|log out|authorize|grant access|allow access|install|enable|disable|confirm payment)\b", re.I)


_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_URL_QUERY = re.compile(r'(https?://[^\s?#]+)\?[^\s\'"]+')
_SECRET_ASSIGNMENT = re.compile(r"\b(password|passwd|api[_-]?key|token|secret|otp|pin)\b\s*[:=]\s*[^\s,;]+", re.I)
_LONG_TOKEN = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")


def redact(text: object) -> str:
    """Make an action description safe for logs, overlays and bug reports."""
    out = str(text)
    out = _EMAIL.sub("[email]", out)
    out = _URL_QUERY.sub(r"\1?[redacted]", out)
    out = _SECRET_ASSIGNMENT.sub(lambda m: f"{m.group(1)}=[redacted]", out)
    out = _CARD.sub("[card]", out)
    return _LONG_TOKEN.sub("[token]", out)


def redact_value(value):
    """Recursively redact strings in JSON-like tool arguments."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {str(k): ("[redacted]" if re.search(r"password|passwd|api[_-]?key|token|secret|otp|pin", str(k), re.I) else redact_value(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_value(v) for v in value]
    return value


def risky_control(control: str) -> bool:
    return bool(_RISKY_CONTROL.search(control))


def is_action(name: str) -> bool:
    return name in ACTION_TOOLS


def needs_review(name: str, args: dict, confirm_all: bool = False, control: str | None = None) -> bool:
    """`control` names the listed control the action is on, such as 'button "Send"'."""
    if not is_action(name):
        return False
    if confirm_all or args.get("sensitive"):
        return True
    if name == "press" and control and risky_control(control):
        return True
    if name == "press_keys":
        keys = set(normalize_keys(list(args.get("keys", []))))
        return any(combo <= keys for combo in _RISKY_COMBOS)
    if name == "open":
        target = str(args.get("target", "")).lower().split("?", 1)[0]
        return target.endswith(_RISKY_OPEN_SUFFIXES)
    if name == "type_text":
        text = str(args.get("text", "")).lower()
        return any(w in text for w in _RISKY_WORDS)
    return False


def describe(name: str, args: dict, control: str | None = None) -> str:
    shown = {k: v for k, v in args.items() if k not in ("sensitive", "reason")}
    reason = args.get("reason")
    text = f"{name}({', '.join(f'{k}={v!r}' for k, v in shown.items())})"
    if control:
        text += f" on {control}"
    return redact(f"{text} — {reason}" if reason else text)
