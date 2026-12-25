"""User configuration, stored as JSON in ~/.freesky/config.json."""

from __future__ import annotations

import json
import os
import ipaddress
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from urllib.parse import urlparse


LOCAL_PROVIDERS = ("ollama", "lmstudio")


def _env(*names: str) -> str | None:
    for name in names:
        if os.environ.get(name):
            return os.environ[name]
    return None


def config_dir() -> Path:
    return Path(_env("FREESKY_HOME", "OPENSKY_HOME") or Path.home() / ".freesky")


def legacy_config_file() -> Path:
    return Path.home() / ".opensky" / "config.json"


def config_file() -> Path:
    return config_dir() / "config.json"


# provider -> (base_url, default model, env var holding the API key)
# Every one of these speaks the OpenAI-compatible Chat Completions API, so any
# model with vision and tool calling works. Providers not listed here still work
# as custom providers: `freesky init --provider <name> --base-url <url> --model <id>`.
PRESETS: dict[str, tuple[str, str, str | None]] = {
    "openai": ("https://api.openai.com/v1", "gpt-4.1", "OPENAI_API_KEY"),
    "anthropic": ("https://api.anthropic.com/v1/", "claude-sonnet-5-5", "ANTHROPIC_API_KEY"),
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai/",
        "gemini-2.5-flash",
        "GEMINI_API_KEY",
    ),
    "xai": ("https://api.x.ai/v1", "grok-4", "XAI_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "meta-llama/llama-4-scout-17b-16e-instruct", "GROQ_API_KEY"),
    "mistral": ("https://api.mistral.ai/v1", "mistral-medium-latest", "MISTRAL_API_KEY"),
    "together": ("https://api.together.xyz/v1", "Qwen/Qwen2.5-VL-72B-Instruct", "TOGETHER_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "openai/gpt-4.1", "OPENROUTER_API_KEY"),
    "ollama": ("http://localhost:11434/v1", "qwen3-vl:8b-instruct", None),
    "lmstudio": ("http://localhost:1234/v1", "local-model", None),
    "fireworks": ("https://api.fireworks.ai/inference/v1", "accounts/fireworks/models/llama4-maverick-instruct-basic", "FIREWORKS_API_KEY"),
    "deepinfra": ("https://api.deepinfra.com/v1/openai", "meta-llama/Llama-4-Maverick-17B-128E-Instruct-FP8", "DEEPINFRA_API_KEY"),
    "github": ("https://models.github.ai/inference", "openai/gpt-4.1", "GITHUB_TOKEN"),
}


# Models that give positions from 0 to 1000 across the screenshot, whatever they are told.
RELATIVE_MODELS = re.compile(r"qwen-?3-?vl", re.I)


def origin_of(url: str) -> str:
    """Scheme + host + effective port: the boundary a stored key may cross."""
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Base URL must start with http:// or https:// and name a host")
    if parsed.username or parsed.password:
        raise ValueError("Base URL must not contain a username or password")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    host = parsed.hostname.lower()
    return f"{parsed.scheme}://{host}:{port}"


def is_loopback_url(url: str) -> bool:
    host = (urlparse(str(url or "")).hostname or "").lower()
    if host in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_endpoint(url: str, key: str | None = None) -> str:
    """Reject malformed endpoints and real keys over plaintext non-loopback HTTP."""
    origin_of(url)
    if key and key not in ("not-needed", "subscription"):
        parsed = urlparse(url)
        if parsed.scheme == "http" and not is_loopback_url(url):
            raise ValueError("Refusing to send an API key over http:// to a non-local endpoint; use https://")
    return url


def key_account(provider: str, base_url: str | None) -> str:
    """Keychain account for a key entered for this provider at this endpoint.

    Preset providers keep their plain account only at the preset origin. Any
    other origin gets its own account, so a key saved for one endpoint is
    never silently sent to another.
    """
    preset = PRESETS.get(provider)
    if not base_url:
        return provider
    if preset and origin_of(base_url) == origin_of(preset[0]):
        return provider
    return f"{provider}@{origin_of(base_url)}"


@dataclass
class Config:
    provider: str = "ollama"  # FreeSky is local-first: no account or API key by default
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None

    hotkey: str = "<ctrl>+<alt>+<space>"
    max_steps: int = 30
    screenshot_max_width: int = 1280
    grid: bool = True
    coordinates: str = "auto"  # how the model gives positions: "pixels", "relative" (0 to 1000), or by its name
    settle_seconds: float = 1.5  # most time to wait for the screen to settle after acting
    keep_screenshots: int = 2

    mouse_speed: float = 0.15  # seconds per cursor move; 0 = instant
    confirm_all_actions: bool = False
    dry_run_actions: bool = False  # plan actions without moving the mouse or typing
    mouse_interrupt: bool = True
    grab_selection: bool = True
    wake_word: bool = True  # consent default: act only on sentences that start with "Sky" (hotkey/mic wakes once)
    microphone: str = ""  # input device name; empty means the system default microphone
    instructions: str = ""  # the user's own rules, added to every task
    speak_captions: bool = True  # say on-screen captions out loud, when the speak extra is installed
    speaker_voice: str = "alba"  # a Pocket TTS voice; Settings lists them

    stt_model: str = "whisper-1"
    speech_model: str = "parakeet"  # on this PC: "parakeet", or "whisper" for Whisper base.en only
    stt_base_url: str | None = None
    stt_api_key: str | None = None

    def resolve(self) -> tuple[str, str, str]:
        """Return (base_url, model, api_key), binding stored keys to one origin.

        A preset provider's env/keychain key is used only at the preset
        origin. A custom endpoint uses only a key explicitly supplied for
        that endpoint (in memory, or saved in the keychain under its
        origin-bound account); generic env keys never follow a typed URL.
        """
        from opensky.bridges import BACKENDS

        if self.provider in BACKENDS:  # the vendor's CLI signs in; no key, its own default model
            return "", self.model or "", "subscription"
        preset = PRESETS.get(self.provider)
        if preset is None:
            base = self.base_url or ""
            model = self.model or ""
            if not base:
                raise ValueError(
                    f"Set `base_url` for custom provider {self.provider!r}: "
                    f"freesky init --provider {self.provider!r} --base-url <url>"
                )
            if not model:
                raise ValueError(
                    f"Set `model` for custom provider {self.provider!r}: "
                    f"freesky init --provider {self.provider!r} --model <id>"
                )
            key = self.api_key or _keychain(key_account(self.provider, base)) or "not-needed"
            return validate_endpoint(base, key), model, key
        preset_base, preset_model, env = preset
        base = self.base_url or preset_base
        model = self.model or preset_model
        if not model:
            raise ValueError(f"Set `model` for provider {self.provider!r}: freesky init --model <id>")
        if origin_of(base) == origin_of(preset_base):
            key = (
                self.api_key
                or _env("FREESKY_API_KEY", "OPENSKY_API_KEY")
                or (os.environ.get(env) if env else None)
                or _keychain(self.provider)
                or "not-needed"
            )
        else:
            # Typed/custom origin for a preset name: never reuse the preset key.
            key = self.api_key or _keychain(key_account(self.provider, base)) or "not-needed"
        return validate_endpoint(base, key), model, key

    def relative_coordinates(self) -> bool:
        if self.coordinates in ("pixels", "relative"):
            return self.coordinates == "relative"
        return RELATIVE_MODELS.search(self.resolve()[1]) is not None

    def resolve_stt(self) -> tuple[str, str]:
        base, _, key = self.resolve()
        stt_base = self.stt_base_url or base
        if not stt_base:
            return stt_base, self.stt_api_key or "not-needed"
        if origin_of(stt_base) == origin_of(base):
            stt_key = self.stt_api_key or _keychain(key_account("stt", stt_base)) or key
        else:
            # No cross-origin fallback to the main provider key.
            stt_key = self.stt_api_key or _keychain(key_account("stt", stt_base)) or "not-needed"
        return validate_endpoint(stt_base, stt_key), stt_key


def _keychain(name: str) -> str | None:
    from opensky.secrets import get_key

    return get_key(name)


_ENV_OVERRIDES = {
    "provider": ("FREESKY_PROVIDER", "OPENSKY_PROVIDER"),
    "model": ("FREESKY_MODEL", "OPENSKY_MODEL"),
    "base_url": ("FREESKY_BASE_URL", "OPENSKY_BASE_URL"),
}


def load_config(path: Path | None = None) -> Config:
    path = path or config_file()
    if not path.exists() and legacy_config_file().exists():
        path = legacy_config_file()  # read an OpenSky config until FreeSky saves its own
    data: dict = {}
    for candidate in (path, path.with_name(path.name + ".bak")):  # corrupt main file rolls back to the backup
        if not candidate.exists():
            continue
        try:
            parsed = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(parsed, dict):
            data = parsed
            break
    known = {f.name for f in fields(Config)}
    cfg = Config(**{k: v for k, v in data.items() if k in known})
    for attr, names in _ENV_OVERRIDES.items():
        if value := _env(*names):
            setattr(cfg, attr, value)
    return cfg


def save_config(cfg: Config, path: Path | None = None) -> Path:
    path = path or config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Secrets never get written by us; keep keys in environment variables.
    data = {k: v for k, v in asdict(cfg).items() if k not in ("api_key", "stt_api_key")}
    if path.exists():  # keep the last good config as config.json.bak
        path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
    tmp = path.with_name(path.name + ".tmp")  # atomic: a crash mid-write never truncates the real config
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path
