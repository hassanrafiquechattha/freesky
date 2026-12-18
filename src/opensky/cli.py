"""Command line entry point.

    freesky run "task"   run one task from the terminal
    freesky engine       serve the desktop app (desktop/) over stdin and stdout
    freesky init         write a default config file
    freesky setup        recommend a free local model for this machine
    freesky models       local model recommendations
    freesky doctor       check that everything FreeSky needs works
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from opensky import __version__
from opensky.bridges import BACKENDS
from opensky.config import LOCAL_PROVIDERS, PRESETS, config_file, load_config, save_config


def _emit_plan(agent, answer: str, fmt: str, out: str | None) -> None:
    from opensky.plan import render_plan

    plan = agent.plan
    plan.answer = answer
    chosen = fmt
    if chosen == "auto":
        suffix = Path(out).suffix.lower() if out else ""
        chosen = "json" if suffix == ".json" else "markdown" if suffix in (".md", ".markdown") else "text"
    rendered = render_plan(plan, chosen)
    if out:
        path = Path(out).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            os.write(fd, rendered.encode("utf-8"))
        finally:
            os.close(fd)
        print(f"Wrote dry-run plan to {path}", file=sys.stderr)
    print(rendered, end="" if rendered.endswith("\n") else "\n")


def _cmd_run(args) -> int:
    from opensky.actions import Executor
    from opensky.agent import Agent
    from opensky.elements import make_reader
    from opensky.llm import make_client
    from opensky.screen import capture, enable_dpi_awareness
    from opensky.tools import ToolBox

    from opensky.logs import setup_logging

    enable_dpi_awareness()
    setup_logging()
    cfg = load_config()
    dry_run = args.dry_run or cfg.dry_run_actions
    if args.plan_out and not dry_run:
        print("freesky: --plan-out only applies with --dry-run", file=sys.stderr)
        return 2
    if dry_run and args.look:
        print("freesky: dry-run --look sends a screenshot/context to the configured provider; "
              "actions still do not run.", file=sys.stderr)
    _, model, _ = cfg.resolve()

    def on_event(kind: str, text: str) -> None:
        if kind != "answer":
            print(f"  [{kind}] {text}", file=sys.stderr)

    def confirm(desc: str) -> bool:
        if args.yes:
            return True
        return input(f"Allow {desc}? [y/N] ").strip().lower() in ("y", "yes")

    toolbox = ToolBox(Executor(cfg.mouse_speed),
                      capture=lambda: capture(cfg.screenshot_max_width, cfg.grid and not toolbox.relative),
                      reader=make_reader())
    toolbox.relative = cfg.relative_coordinates()
    agent = Agent(
        make_client(cfg),
        model,
        toolbox,
        max_steps=cfg.max_steps,
        keep_screenshots=cfg.keep_screenshots,
        settle_seconds=cfg.settle_seconds,
        confirm=confirm,
        confirm_all=cfg.confirm_all_actions,
        dry_run=dry_run,
        dry_run_look=bool(args.look),
        on_event=on_event,
    )
    try:
        answer = agent.run(" ".join(args.task), look=(not dry_run or args.look) and not args.no_look)
        if dry_run:
            _emit_plan(agent, answer, args.plan_format, args.plan_out)
        else:
            print(answer)
    except KeyboardInterrupt:
        print("Stopped.")
        return 130
    return 0


def _cmd_init(args) -> int:
    cfg = load_config()
    if args.local:
        cfg.provider = args.local
        cfg.base_url = None
        cfg.model = args.model or PRESETS[args.local][1]
    if args.provider:
        cfg.provider = args.provider
    if args.model:
        cfg.model = args.model
    if args.base_url:
        cfg.base_url = args.base_url
    path = save_config(cfg)
    try:
        base, model, _ = cfg.resolve()
    except ValueError as e:
        print(f"Wrote {path}\n{e}")
        return 1
    print(f"Wrote {path}")
    if cfg.provider in BACKENDS:
        backend = BACKENDS[cfg.provider]
        print(f"Provider: {cfg.provider}  Model: {model or 'its own default'}")
        print(f"No API key needed. Install {backend.exe} and sign in once: {backend.sign_in}")
        return 0
    print(f"Provider: {cfg.provider}  Model: {model}  Endpoint: {base}")
    if cfg.provider in LOCAL_PROVIDERS:
        print("Free local mode: no account and no API key.")
        if cfg.provider == "ollama":
            print(f"Start Ollama, pull a vision model (for example: ollama pull {model}), then run: freesky doctor")
        else:
            print("Start LM Studio's local server and load a vision model, then run: freesky doctor")
        return 0
    if cfg.provider not in PRESETS:
        print("If your endpoint needs a key, save it in Settings; it is bound to that exact endpoint origin.")
    elif env := PRESETS[cfg.provider][2]:  # None: a local server, which needs no key
        print(f"Set your API key in the {env} environment variable (or FREESKY_API_KEY; legacy OPENSKY_API_KEY also works).")
    return 0


def _cmd_setup(args) -> int:
    from opensky.local_setup import format_setup_report, setup_report

    provider = args.local or "ollama"
    report = setup_report(provider, base_url=args.base_url, check_server=not args.no_check)
    if args.apply:
        cfg = load_config()
        cfg.provider = provider
        cfg.base_url = args.base_url
        cfg.model = report["recommendation"]["model"]
        path = save_config(cfg)
        report["config_written"] = str(path)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_setup_report(report))
        if args.apply:
            print(f"  Config written: {report['config_written']} (no model was downloaded)")
    return 0


def _cmd_models(args) -> int:
    if args.models_command != "recommend":
        print("Usage: freesky models recommend [--provider ollama|lmstudio] [--json]")
        return 2
    # Reuse the setup report; models recommend is the read-only spelling.
    args.local = args.provider
    args.apply = False
    return _cmd_setup(args)


def _cmd_doctor(args) -> int:
    ok = True

    def check(label: str, fn) -> None:
        nonlocal ok
        try:
            detail = fn()
            print(f"  ok    {label}{f'  ({detail})' if detail else ''}")
        except Exception as e:
            ok = False
            print(f"  FAIL  {label}: {type(e).__name__}: {e}")

    cfg = load_config()
    try:
        base, model, key = cfg.resolve()
    except ValueError as e:
        print(f"FAIL  config: {e}")
        return 1
    print(f"FreeSky {__version__}  |  config: {config_file()}")
    backend = BACKENDS.get(cfg.provider)
    if backend:
        print(f"Provider {cfg.provider} | model {model or 'its own default'} | {backend.label}")
    else:
        print(f"Provider {cfg.provider} | model {model} | {base}")

    def screen():
        from opensky.screen import capture, enable_dpi_awareness

        enable_dpi_awareness()
        s = capture(cfg.screenshot_max_width, cfg.grid)
        return f"{s.width}x{s.height}, scale {s.scale:.2f}"

    def gui():
        import pyautogui

        return f"screen {pyautogui.size()[0]}x{pyautogui.size()[1]}"

    def api_key():
        # a custom provider is the user's own endpoint: it may not need a key
        if key == "not-needed" and cfg.provider in PRESETS and cfg.provider not in ("ollama", "lmstudio"):
            raise RuntimeError("no API key found; see `freesky init`")
        return "found"

    def plan_cli():
        path = backend.path()
        if path is None:
            raise RuntimeError(f"{backend.exe} is not installed; install it, then sign in: {backend.sign_in}")
        return path

    def local_server():
        import json
        import urllib.request

        url = base.rstrip("/") + "/models"
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                data = json.loads(response.read().decode("utf-8"))
        except Exception as e:
            hint = "start Ollama (`ollama serve`)" if cfg.provider == "ollama" else "start LM Studio's local server"
            raise RuntimeError(f"cannot reach {url}; {hint}") from e
        models = [str(item.get("id")) for item in data.get("data", []) if isinstance(item, dict) and item.get("id")]
        if model not in models:
            shown = ", ".join(models[:5]) or "none listed"
            raise RuntimeError(f"server is up, but model {model!r} is not loaded/listed (found: {shown})")
        return f"{len(models)} model(s), {model} ready"

    def voice_check():
        from opensky import voice

        return "available" if voice.available() else 'not installed (pip install "freesky[voice]")'

    if not args.no_screen:
        check("screen capture", screen)
        check("mouse and keyboard", gui)
    if backend:
        check(f"{backend.exe} command", plan_cli)
    elif cfg.provider in LOCAL_PROVIDERS:
        check("free local model server", local_server)
    else:
        check("API key", api_key)
    check("voice input", voice_check)

    if args.ping:

        def ping():
            from opensky.llm import make_client

            client = make_client(cfg)
            try:
                r = client.chat.completions.create(
                    model=model, messages=[{"role": "user", "content": "Reply with: pong"}], max_tokens=5
                )
            finally:
                getattr(client, "close", lambda: None)()  # the ChatGPT plan starts a server
            text = (r.choices[0].message.content or "").strip()
            if backend and not text:  # OpenCode exits with 0 and prints nothing when its sign-in has expired
                raise RuntimeError(f"{backend.exe} sent an empty reply; run `{backend.exe}` in a terminal to see why")
            return text

        check("model responds", ping)
    return 0 if ok else 1


def _cmd_commands(_args) -> int:
    from opensky.commands import EXAMPLES, parse

    print("FreeSky local commands (no model call):")
    for example in EXAMPLES:
        command = parse(example)
        if command is not None:
            print(f"  {example}  ->  {command.done}")
    return 0


def _cmd_engine(_args) -> int:
    from opensky.engine import serve

    return serve()


def _cmd_mcp(args) -> int:
    from opensky.mcp_server import print_config, serve

    if args.print_config is not None:
        print(print_config(args.print_config), end="")
        return 0
    return serve(confirm_all=args.confirm_all, takeover=not args.no_takeover)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="freesky", description="Tell your computer what to do.")
    parser.add_argument("--version", action="version", version=f"freesky {__version__}")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("engine", help="serve the desktop shell over stdin/stdout (JSON lines)")

    p_run = sub.add_parser("run", help="run one task from the terminal")
    p_run.add_argument("task", nargs="+")
    p_run.add_argument("-y", "--yes", action="store_true", help="approve sensitive actions without asking")
    p_run.add_argument("--dry-run", action="store_true", help="plan actions without moving the mouse, typing, or opening apps")
    p_run.add_argument("--look", action="store_true",
                       help="attach a screenshot (required to opt in during dry-run; dry-run is private/no-look by default)")
    p_run.add_argument("--no-look", action="store_true", help="don't attach a screenshot to the first message")
    p_run.add_argument("--plan-format", choices=("auto", "text", "json", "markdown"), default="auto",
                       help="dry-run plan format (default: text, or by --plan-out extension)")
    p_run.add_argument("--plan-out", help="write the dry-run plan to this .json/.md/.txt file")

    p_init = sub.add_parser("init", help="write a config file")
    p_init.add_argument("--local", choices=LOCAL_PROVIDERS, help="free local-first setup with Ollama or LM Studio (no API key)")
    p_init.add_argument("--provider", help="a preset from `freesky doctor`/Settings, or any name for a custom provider")
    p_init.add_argument("--model")
    p_init.add_argument("--base-url", help="endpoint for a custom provider, e.g. https://api.example.com/v1")

    p_setup = sub.add_parser("setup", help="recommend a free local model for this machine (downloads nothing)")
    p_setup.add_argument("--local", nargs="?", const="ollama", choices=LOCAL_PROVIDERS,
                         help="local provider to plan for (default: ollama)")
    p_setup.add_argument("--base-url", help="local server endpoint to check")
    p_setup.add_argument("--no-check", action="store_true", help="do not check whether the local server is reachable")
    p_setup.add_argument("--apply", action="store_true", help="write the recommended local provider/model to config (still downloads nothing)")
    p_setup.add_argument("--json", action="store_true", help="print the setup report as JSON")

    p_models = sub.add_parser("models", help="local model guidance")
    models_sub = p_models.add_subparsers(dest="models_command")
    p_recommend = models_sub.add_parser("recommend", help="recommend a free local vision model")
    p_recommend.add_argument("--provider", choices=LOCAL_PROVIDERS, default="ollama")
    p_recommend.add_argument("--base-url", help="local server endpoint to check")
    p_recommend.add_argument("--no-check", action="store_true", help="do not check whether the local server is reachable")
    p_recommend.add_argument("--json", action="store_true", help="print the recommendation as JSON")

    p_doc = sub.add_parser("doctor", help="check your setup")
    p_doc.add_argument("--no-screen", action="store_true", help="skip screen/mouse checks (headless or CI)")
    p_doc.add_argument("--ping", action="store_true", help="also send a tiny request to the model")

    sub.add_parser("commands", help="list deterministic local commands that need no model")

    p_mcp = sub.add_parser("mcp", help="safety-gated MCP server over stdio for Claude Code/Codex/Cursor")
    p_mcp.add_argument("--print-config", nargs="?", const="all",
                       choices=("all", "claude", "codex", "cursor", "opencode"),
                       help="print ready-to-paste MCP config and exit")
    p_mcp.add_argument("--confirm-all", action="store_true",
                       help="every action needs the local Confirm dialog, not only risky ones")
    p_mcp.add_argument("--no-takeover", action="store_true",
                       help="disable mouse/keyboard takeover pause and double-Esc stop (not recommended)")

    args = parser.parse_args(argv)
    handlers = {"run": _cmd_run, "init": _cmd_init, "setup": _cmd_setup, "models": _cmd_models, "doctor": _cmd_doctor, "engine": _cmd_engine, "commands": _cmd_commands, "mcp": _cmd_mcp}
    if args.command is None:  # the desktop app lives in desktop/ and starts the engine itself
        parser.print_help()
        return 0
    try:
        return handlers[args.command](args)
    except ValueError as e:  # configuration problems
        print(f"freesky: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
