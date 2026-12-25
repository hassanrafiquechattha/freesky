"""One client for every provider: the OpenAI-compatible chat completions API, or a vendor CLI."""

from __future__ import annotations

import hashlib
import time

from opensky.config import Config

_models_cache: dict[tuple[str, str], tuple[float, list[str]]] = {}  # (base_url, key hash) -> (stamp, ids)
MODELS_TTL = 60.0  # seconds; the settings picker re-asks often, the provider rarely changes


def make_client(cfg: Config):
    from opensky.bridges import BACKENDS, CliClient

    if cfg.provider in BACKENDS:
        backend = BACKENDS[cfg.provider]
        return backend.client(backend) if backend.client else CliClient(backend)
    from openai import OpenAI

    base_url, _, key = cfg.resolve()
    return OpenAI(base_url=base_url, api_key=key, timeout=120, max_retries=1)  # bounded total wait


def list_models(base_url: str, api_key: str) -> list[str]:
    """Model ids the endpoint offers to this key, for the settings picker."""
    from openai import OpenAI

    cache_key = (base_url, hashlib.sha256((api_key or "").encode()).hexdigest()[:12])  # never store the key itself
    stamp, cached = _models_cache.get(cache_key, (0.0, []))
    if cached and time.monotonic() - stamp < MODELS_TTL:
        return list(cached)
    client = OpenAI(base_url=base_url, api_key=api_key or "not-needed", timeout=15, max_retries=1)
    models = sorted(m.id for m in client.models.list())
    _models_cache[cache_key] = (time.monotonic(), models)
    return list(models)


def make_stt_client(cfg: Config):
    from openai import OpenAI

    base_url, key = cfg.resolve_stt()
    return OpenAI(base_url=base_url, api_key=key, timeout=60, max_retries=1)
