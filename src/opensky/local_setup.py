"""Free/local model setup guidance.

This module only inspects the machine and, when asked, a local model server.
It never downloads a model: the exact pull/load command is printed for the
user to run themselves.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import asdict, dataclass
from typing import Callable

from opensky.config import PRESETS

GIB = 1024**3


@dataclass(frozen=True)
class Hardware:
    os_name: str
    architecture: str
    cpu_count: int | None = None
    ram_gb: float | None = None
    gpu_name: str | None = None
    vram_gb: float | None = None
    unified_memory: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Recommendation:
    tier: str
    model: str
    summary: str
    tradeoff: str
    alternatives: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        data = asdict(self)
        data["alternatives"] = list(self.alternatives)
        return data


def _ram_gb() -> float | None:
    try:
        if sys.platform == "win32":
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
                return round(status.ullTotalPhys / GIB, 1)
            return None
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        return round((pages * page_size) / GIB, 1)
    except (AttributeError, OSError, ValueError):
        return None


def _nvidia_gpu(run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> tuple[str | None, float | None]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None, None
    try:
        result = run(
            [exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    if result.returncode != 0:
        return None, None
    first = (result.stdout or "").strip().splitlines()
    if not first:
        return None, None
    name, sep, memory = first[0].rpartition(",")
    if not sep:
        return first[0].strip() or None, None
    try:
        return name.strip() or None, round(float(memory.strip()) / 1024, 1)
    except ValueError:
        return name.strip() or None, None


def detect_hardware() -> Hardware:
    """Best-effort hardware summary using only the standard library."""
    gpu_name, vram_gb = _nvidia_gpu()
    architecture = platform.machine() or "unknown"
    unified = sys.platform == "darwin" and architecture.lower() in ("arm64", "aarch64")
    if unified and gpu_name is None:
        gpu_name = "Apple silicon (unified memory)"
    return Hardware(
        os_name=platform.system() or sys.platform,
        architecture=architecture,
        cpu_count=os.cpu_count(),
        ram_gb=_ram_gb(),
        gpu_name=gpu_name,
        vram_gb=vram_gb,
        unified_memory=unified,
    )


def recommend(hardware: Hardware) -> Recommendation:
    """Conservative vision-model tier for FreeSky's screenshot/tool loop."""
    ram = hardware.ram_gb or 0
    vram = hardware.vram_gb or 0
    effective = max(ram, vram)
    if effective >= 15.5 or vram >= 8:
        return Recommendation(
            tier="balanced",
            model="qwen3-vl:8b-instruct",
            summary="Best default for most desktop tasks on this machine.",
            tradeoff="Uses more memory and downloads more than the smaller tiers, but should read screens more reliably.",
            alternatives=("qwen3-vl:4b-instruct",),
        )
    if effective >= 7.5 or vram >= 4:
        return Recommendation(
            tier="light",
            model="qwen3-vl:4b-instruct",
            summary="A safer fit for this machine's memory.",
            tradeoff="Faster and lighter than 8B, with weaker screen understanding on dense apps.",
            alternatives=("qwen3-vl:2b-instruct", "qwen3-vl:8b-instruct"),
        )
    if hardware.ram_gb is None and hardware.vram_gb is None:
        return Recommendation(
            tier="unknown-hardware",
            model="qwen3-vl:4b-instruct",
            summary="Hardware could not be measured, so this is the conservative middle tier.",
            tradeoff="If replies are slow or memory fills up, drop to the 2B tier; if it feels easy, try 8B.",
            alternatives=("qwen3-vl:2b-instruct", "qwen3-vl:8b-instruct"),
        )
    return Recommendation(
        tier="tiny",
        model="qwen3-vl:2b-instruct",
        summary="The lightest tier, chosen to avoid swapping or running out of memory.",
        tradeoff="Expect slower, less reliable control on complex screens; dry-run first and keep tasks small.",
        alternatives=("qwen3-vl:4b-instruct",),
    )


def fetch_models(base_url: str, opener: Callable = urllib.request.urlopen, timeout: float = 2.0) -> list[str]:
    """List model ids from an OpenAI-compatible local server."""
    url = base_url.rstrip("/") + "/models"
    with opener(url, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    return [str(item["id"]) for item in data.get("data", []) if isinstance(item, dict) and item.get("id")]


def setup_report(
    provider: str = "ollama",
    *,
    hardware: Hardware | None = None,
    base_url: str | None = None,
    check_server: bool = True,
    opener: Callable = urllib.request.urlopen,
) -> dict:
    if provider not in ("ollama", "lmstudio"):
        raise ValueError(f"local setup supports ollama or lmstudio, not {provider!r}")
    hardware = hardware or detect_hardware()
    recommendation = recommend(hardware)
    endpoint = base_url or PRESETS[provider][0]
    models: list[str] | None = None
    server_error: str | None = None
    if check_server:
        try:
            models = fetch_models(endpoint, opener=opener)
        except Exception as e:  # local server simply may not be running yet
            server_error = f"{type(e).__name__}: {e}"
    ready = bool(models and recommendation.model in models)
    if provider == "ollama":
        next_commands = [
            f"ollama pull {recommendation.model}",
            f"freesky init --local ollama --model {recommendation.model}",
            "freesky doctor",
            'freesky run --dry-run "open the Wi-Fi settings"',
        ]
    else:
        next_commands = [
            f"In LM Studio, download/load a vision model such as {recommendation.model} and start the local server.",
            f"freesky init --local lmstudio --model {recommendation.model}",
            "freesky doctor",
            'freesky run --dry-run "open the Wi-Fi settings"',
        ]
    return {
        "provider": provider,
        "endpoint": endpoint,
        "hardware": hardware.to_dict(),
        "recommendation": recommendation.to_dict(),
        "server": {
            "checked": check_server,
            "reachable": models is not None,
            "models": models or [],
            "recommended_model_ready": ready,
            "error": server_error,
        },
        "next_commands": next_commands,
        "downloads_started": False,
    }


def format_setup_report(report: dict) -> str:
    hw = report["hardware"]
    rec = report["recommendation"]
    server = report["server"]
    ram = f"{hw['ram_gb']} GB RAM" if hw.get("ram_gb") else "RAM unknown"
    gpu = hw.get("gpu_name") or "GPU unknown"
    if hw.get("vram_gb"):
        gpu += f" ({hw['vram_gb']} GB VRAM)"
    lines = [
        "FreeSky local setup",
        f"  System: {hw['os_name']} {hw['architecture']}, {ram}, {gpu}",
        f"  Provider: {report['provider']} ({report['endpoint']})",
        f"  Recommended model: {rec['model']} [{rec['tier']}]",
        f"  Why: {rec['summary']}",
        f"  Tradeoff: {rec['tradeoff']}",
    ]
    if rec.get("alternatives"):
        lines.append(f"  Alternatives: {', '.join(rec['alternatives'])}")
    if server["checked"]:
        if server["reachable"]:
            state = "ready" if server["recommended_model_ready"] else "reachable, recommended model not listed yet"
            lines.append(f"  Local server: {state} ({len(server['models'])} model(s) listed)")
        else:
            lines.append(f"  Local server: not reachable yet ({server['error']})")
    lines.append("  Next commands (nothing was downloaded):")
    lines.extend(f"    {command}" for command in report["next_commands"])
    return "\n".join(lines)
