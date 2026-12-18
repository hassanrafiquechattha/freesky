"""Everyday commands that need no model: "make it bigger", "scroll down", "write who are you".

Each one is a fixed list of key presses, typing or scrolling, so it runs at once
instead of waiting seconds for a model turn. Anything that doesn't match a
command exactly goes to the model as usual.
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path
from dataclasses import dataclass, replace

Step = tuple  # ("press", [keys]) | ("type", text) | ("scroll", clicks) | ("open_path", folder)

SCROLL = 5
SCROLL_A_LOT = 15
VOLUME_STEPS = 5  # each volume key press moves it about 2%

POLITE = re.compile(r"^(?:please|can you|could you|would you|ok(?:ay)?|now|and|then)[\s,]+", re.I)
TRAILING = re.compile(r",?\s(?:please|for me|now)$", re.I)
MAX_COMMAND = 200  # longer than any command; also keeps the matching cheap
OBJECT = r"(?:\s+(?:it|this|that|the (?:page|text|file|window|tab|screen|document)))?"


@dataclass(frozen=True)
class Command:
    done: str  # what to tell the user afterwards
    steps: list[Step]
    platforms: tuple[str, ...] | None = None  # None: every platform
    supported: bool = True
    confirm: bool = False  # destructive deterministic command: visual confirmation first


def _keys(*keys: str) -> list[Step]:
    return [("press", list(keys))]


# (phrase, what was done, steps); phrases are matched against the whole sentence.
TABLE: list[tuple[str, str, list[Step]]] = [
    (rf"(?:zoom in|make{OBJECT} (?:bigger|larger)|bigger|enlarge{OBJECT})", "Zoomed in.", _keys("ctrl", "add")),
    (rf"(?:zoom out|make{OBJECT} smaller|smaller)", "Zoomed out.", _keys("ctrl", "subtract")),
    (r"(?:reset (?:the )?zoom|normal size|actual size)", "Zoom reset.", _keys("ctrl", "0")),
    (r"scroll (?:down )?a lot|scroll way down", "Scrolled down.", [("scroll", -SCROLL_A_LOT)]),
    (r"scroll up a lot|scroll way up", "Scrolled up.", [("scroll", SCROLL_A_LOT)]),
    (r"scroll(?: down)?|down a bit", "Scrolled down.", [("scroll", -SCROLL)]),
    (r"scroll up|up a bit", "Scrolled up.", [("scroll", SCROLL)]),
    (r"(?:scroll |go )?(?:to )?the top", "At the top.", _keys("ctrl", "home")),
    (r"(?:scroll |go )?(?:to )?the bottom", "At the bottom.", _keys("ctrl", "end")),
    (r"(?:open )?find(?: on| in)?(?: the| this)? page|find|open find|find bar|search this page", "Opened find.", _keys("ctrl", "f")),
    (r"print", "Opened the print dialog.", _keys("ctrl", "p")),
    (r"(?:toggle )?full ?screen", "Toggled full screen.", _keys("f11")),
    (r"(?:go to (?:the )?)?address bar", "Focused the address bar.", _keys("ctrl", "l")),
    (r"page down", "Paged down.", _keys("pagedown")),
    (r"page up", "Paged up.", _keys("pageup")),
    (r"go back|back", "Went back.", _keys("alt", "left")),
    (r"go forward|forward", "Went forward.", _keys("alt", "right")),
    (r"(?:open )?(?:a )?new tab", "Opened a new tab.", _keys("ctrl", "t")),
    (r"close (?:the |this )?tab", "Closed the tab.", _keys("ctrl", "w")),
    (r"(?:go to )?(?:the )?next tab", "Next tab.", _keys("ctrl", "tab")),
    (r"(?:go to )?(?:the )?previous tab|last tab", "Previous tab.", _keys("ctrl", "shift", "tab")),
    (r"reopen (?:the )?(?:closed )?tab", "Reopened the tab.", _keys("ctrl", "shift", "t")),
    (r"(?:open )?(?:a )?new window", "Opened a new window.", _keys("ctrl", "n")),
    (r"(?:refresh|reload)(?: the page| it| this)?", "Reloaded.", _keys("f5")),
    (rf"copy{OBJECT}", "Copied.", _keys("ctrl", "c")),
    (rf"paste{OBJECT}", "Pasted.", _keys("ctrl", "v")),
    (rf"cut{OBJECT}", "Cut.", _keys("ctrl", "x")),
    (rf"undo{OBJECT}", "Undone.", _keys("ctrl", "z")),
    (rf"redo{OBJECT}", "Redone.", _keys("ctrl", "y")),
    (r"select all|select everything", "Selected everything.", _keys("ctrl", "a")),
    (rf"save{OBJECT}", "Saved.", _keys("ctrl", "s")),
    (r"bold", "Toggled bold.", _keys("ctrl", "b")),
    (r"italic", "Toggled italic.", _keys("ctrl", "i")),
    (r"underline", "Toggled underline.", _keys("ctrl", "u")),
    (r"(?:hit |press )?(enter|escape|tab|space|delete|backspace|home|end)(?: key)?", "Pressed {0}.", []),
    (rf"minimi[sz]e{OBJECT}", "Minimized.", _keys("win", "down")),
    (rf"maximi[sz]e{OBJECT}", "Maximized.", _keys("win", "up")),
    (r"show (?:me )?(?:the )?desktop", "Showing the desktop.", _keys("win", "d")),
    (r"switch (?:windows?|apps?)", "Switched windows.", _keys("alt", "tab")),
    (r"close (?:this |the )?window", "Closed the window.", _keys("alt", "f4")),
    (r"(?:turn )?(?:the )?volume up|louder", "Volume up.", _keys("volumeup") * VOLUME_STEPS),
    (r"(?:turn )?(?:the )?volume down|quieter", "Volume down.", _keys("volumedown") * VOLUME_STEPS),
    (r"mute|unmute", "Toggled mute.", _keys("volumemute")),
    # FreeSky additions: common Windows/desktop shortcuts, still exact-match only.
    (r"(?:take )?(?:a )?screenshot|snip(?: the)? screen|screen snip", "Opened the screenshot tool.", _keys("win", "shift", "s")),
    (r"(?:open )?(?:the )?emoji(?: panel| picker)?|emojis", "Opened the emoji panel.", _keys("win", "period")),
    (r"(?:open )?(?:the )?clipboard(?: history)?|clipboard history", "Opened clipboard history.", _keys("win", "v")),
    (r"(?:start )?dictation|voice typing", "Started dictation.", _keys("win", "h")),
    (r"(?:open )?task view|show (?:all )?windows", "Opened task view.", _keys("win", "tab")),
    (r"snap (?:the )?(?:window )?left|move (?:the )?window left", "Snapped the window left.", _keys("win", "left")),
    (r"snap (?:the )?(?:window )?right|move (?:the )?window right", "Snapped the window right.", _keys("win", "right")),
    (r"(?:open )?(?:the )?quick settings|wifi and sound|wi-fi and sound", "Opened quick settings.", _keys("win", "a")),
    (r"(?:open )?(?:the )?notifications|notification cent(?:er|re)", "Opened notifications.", _keys("win", "n")),
    (r"lock (?:the )?(?:pc|computer|screen)", "Locked the computer.", _keys("win", "l")),
]

# Media keys are reliable through pyautogui on Windows/Linux; macOS needs a
# different route, so those commands explain themselves instead of guessing.
MEDIA_PLATFORMS = ("win32", "linux")
MEDIA_TABLE: list[tuple[str, str, list[Step]]] = [
    (r"(?:play|pause|resume)(?: the)?(?: music| media| video| playback)?|play ?pause", "Toggled play/pause.", _keys("playpause")),
    (r"(?:next|skip)(?: the)?(?: track| song)?|next track|skip song", "Skipped to the next track.", _keys("nexttrack")),
    (r"(?:previous|prev|last)(?: track| song)|previous track|previous song", "Went to the previous track.", _keys("prevtrack")),
    (r"stop(?: the)?(?: music| media| playback)", "Stopped playback.", _keys("stop")),
]

FOLDERS = {
    "downloads": "Downloads",
    "documents": "Documents",
    "desktop": "Desktop",
    "pictures": "Pictures",
    "music": "Music",
    "videos": "Videos",
    "home": "",
}
FOLDER_RE = re.compile(r"^(?:open(?: my| the)? (?P<folder>downloads|documents|desktop|pictures|music|videos|home)(?: folder)?|show(?: my| the)? (?P<show_folder>downloads|documents|desktop|pictures|music|videos|home) folder)$", re.I)

# "Again" right after one of these does it once more: moving through a page, a zoom, the volume, tabs.
AGAIN_PRESSES = {("ctrl", "add"), ("ctrl", "subtract"), ("volumeup",), ("volumedown",), ("pagedown",), ("pageup",),
                 ("ctrl", "tab"), ("ctrl", "shift", "tab")}
AGAIN_SECONDS = 15.0
AGAIN = re.compile(r"^(?:again|once more|one more time|more|keep (?:going|scrolling)|scroll more|(?:a )?(?:little|bit) more"
                   r"|a little|a bit more)$", re.I)
LITTLE = re.compile(r"little|bit", re.I)

EXAMPLES = [
    "zoom in", "zoom out", "scroll down", "scroll up", "go to the top", "go to the bottom",
    "find", "print", "full screen", "address bar", "page down", "page up", "go back",
    "new tab", "close the tab", "next tab", "previous tab", "new window", "refresh",
    "copy", "paste", "cut", "undo", "redo", "select all", "save", "bold", "italic",
    "underline", "press enter", "minimize", "maximize", "show the desktop", "switch windows",
    "volume up", "volume down", "mute", "take a screenshot", "open emoji panel",
    "open clipboard history", "start dictation", "task view", "snap window left",
    "snap window right", "open quick settings", "open notifications", "lock the computer",
    "pause", "next track", "previous track", "stop playback", "open downloads",
    "open documents", "open desktop folder", "open pictures", "type hello world",
]

COMPILED = [(re.compile(rf"^(?:{phrase})$", re.I), done, steps, None) for phrase, done, steps in TABLE]
COMPILED += [(re.compile(rf"^(?:{phrase})$", re.I), done, steps, MEDIA_PLATFORMS) for phrase, done, steps in MEDIA_TABLE]
TYPE_RE = re.compile(r"^(?:type|write)\s*:?\s+(?P<text>.+)$", re.I | re.S)
NOT_DICTATION = re.compile(r"^(?:an?|the|my|me|some|up|down|out|about)\b", re.I)  # "write an email": a task


def _clean(text: str) -> str:
    text = text.strip()
    while True:
        stripped = POLITE.sub("", text)
        if stripped == text:
            break
        text = stripped
    return text


_CONFIRM_DONE = {"Closed the tab.", "Closed the window.", "Locked the computer.", "Cut."}
_CONFIRM_KEYS = {("alt", "f4"), ("ctrl", "w"), ("win", "l"), ("ctrl", "x"), ("delete",), ("backspace",)}


def _with_confirm(command: Command) -> Command:
    risky = command.done in _CONFIRM_DONE or any(
        step[0] == "press" and tuple(step[1]) in _CONFIRM_KEYS for step in command.steps
    )
    return replace(command, confirm=True) if risky else command


def parse(text: str, platform: str | None = None) -> Command | None:
    said = _clean(text)
    if not said or len(said) > MAX_COMMAND:
        return None
    typed = TYPE_RE.match(said)
    if typed:
        words = typed["text"].strip()
        words = words[:-1] if words.endswith(".") else words  # speech-to-text adds a full stop
        if words and not NOT_DICTATION.match(words):
            return Command(f"Typed “{words}”.", [("type", words)])
        return None
    said = TRAILING.sub("", said.rstrip(" .,!?"))
    folder = FOLDER_RE.match(said)
    if folder:
        name = (folder["folder"] or folder["show_folder"]).lower()
        label = "home folder" if name == "home" else f"{FOLDERS[name]} folder"
        return _with_confirm(Command(f"Opened the {label}.", [("open_path", FOLDERS[name])]))
    for pattern, done, steps, platforms in COMPILED:
        match = pattern.match(said)
        if match:
            if platform is not None and platforms is not None and platform not in platforms:
                return Command(
                    f"That media command is not supported on {platform} yet; use the app's own controls for now.",
                    [], platforms=platforms, supported=False,
                )
            if not steps:  # a key named in the sentence
                key = match.group(1).lower()
                return _with_confirm(Command(done.format(key), [("press", [key])], platforms=platforms))
            return _with_confirm(Command(done, list(steps), platforms=platforms))
    return None


def _repeatable(command: Command) -> bool:
    return command.supported and bool(command.steps) and all(step[0] == "scroll" or (step[0] == "press" and tuple(step[1]) in AGAIN_PRESSES) for step in command.steps)


class Recall:
    """Parses commands and remembers the last one, so "again" or "a little more" repeats it."""

    def __init__(self, platform: str | None = None) -> None:
        self.platform = sys.platform if platform is None else platform
        self.last: Command | None = None
        self.at = -math.inf

    def parse(self, text: str, now: float) -> Command | None:
        said = TRAILING.sub("", _clean(text).rstrip(" .,!?"))
        if AGAIN.match(said):
            if self.last is None or now - self.at > AGAIN_SECONDS:
                return None  # nothing to repeat: the model works out what "more" means
            self.at = now  # the command said in full stays the one repeated: "a little more" twice is two halves
            if not LITTLE.search(said):
                return self.last
            return replace(self.last, steps=[("scroll", round(s[1] / 2)) if s[0] == "scroll" else s
                                             for s in self.last.steps])  # a key press can't be halved
        command = parse(text, platform=self.platform)
        if command is not None and _repeatable(command):
            self.last, self.at = command, now
        return command


def run(command: Command, executor) -> None:
    for step in command.steps:
        kind = step[0]
        if kind == "press":
            executor.press(step[1])
        elif kind == "type":
            executor.type_text(step[1])
        elif kind == "scroll":
            executor.scroll(step[1])
        elif kind == "open_path":
            target = Path.home() / step[1] if step[1] else Path.home()
            executor.open(str(target))
