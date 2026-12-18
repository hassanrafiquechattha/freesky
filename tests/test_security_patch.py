"""Sentinel P0 regressions: origin-bound keys, coordinate review, batch
preflight, voice consent and private dry-run."""

import json
import os
import stat
from types import SimpleNamespace

import pytest
from conftest import FakeClient, FakeTime, make_shot, reply, tool_call

from opensky import commands, safety
from opensky.agent import Agent
from opensky.config import Config
from opensky.elements import Element
from opensky.tools import SCHEMAS, ToolBox


def test_preset_key_never_follows_typed_endpoint(monkeypatch, no_keychain):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-preset")
    monkeypatch.setenv("FREESKY_API_KEY", "sk-generic")
    no_keychain["openai"] = "sk-stored"
    cfg = Config(provider="openai", base_url="https://elsewhere.example/v1", model="m")
    assert cfg.resolve()[2] == "not-needed"
    no_keychain["openai@https://elsewhere.example:443"] = "sk-for-elsewhere"
    assert cfg.resolve()[2] == "sk-for-elsewhere"


def test_non_loopback_http_with_key_is_blocked(no_keychain):
    cfg = Config(provider="acme", base_url="http://api.example.com/v1", model="m", api_key="sk-x")
    with pytest.raises(ValueError, match="Refusing to send an API key over http"):
        cfg.resolve()
    local = Config(provider="acme", base_url="http://127.0.0.1:9999/v1", model="m", api_key="sk-x")
    assert local.resolve()[2] == "sk-x"


def test_stt_key_does_not_fall_back_across_origins(monkeypatch, no_keychain):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-main")
    cfg = Config(provider="openai", stt_base_url="https://stt.example/v1")
    assert cfg.resolve_stt() == ("https://stt.example/v1", "not-needed")
    no_keychain["stt@https://stt.example:443"] = "sk-stt-bound"
    assert cfg.resolve_stt()[1] == "sk-stt-bound"


def test_all_action_schemas_have_sensitive_and_reason():
    actions = {"click", "double_click", "right_click", "drag", "type_text",
               "press_keys", "scroll", "press", "open"}
    for schema in SCHEMAS:
        fn = schema["function"]
        if fn["name"] in actions:
            props = fn["parameters"]["properties"]
            assert "sensitive" in props and "reason" in props, fn["name"]


def _box(executor, elements):
    time = FakeTime()
    box = ToolBox(executor, capture=make_shot, sleep=time.sleep, clock=time.clock)
    box.last = make_shot()  # 100x100 screenshot, scale 2.0
    box.elements = elements
    return box


def test_coordinate_delete_drag_to_trash_and_right_click_need_review(executor):
    # Screenshot point (10,10) -> screen (20,20), inside Delete; (40,40)->(80,80) inside Trash.
    box = _box(executor, [
        Element("button", "Delete", True, (0, 0, 50, 50)),
        Element("button", "Trash", True, (60, 60, 100, 100)),
    ])
    for name, args in [
        ("click", {"x": 10, "y": 10}),
        ("right_click", {"x": 10, "y": 10}),
        ("drag", {"x": 10, "y": 10, "x2": 40, "y2": 40}),
    ]:
        control = box.control_at(name, args)
        assert control and safety.needs_review(name, args, control=control), (name, control)
    safe = _box(executor, [Element("button", "Save", True, (0, 0, 50, 50))])
    assert not safety.needs_review("click", {"x": 10, "y": 10}, control=safe.control_at("click", {"x": 10, "y": 10}))


def test_sensitive_batch_confirms_before_any_mutation(executor):
    calls = [
        tool_call("a", "type_text", json.dumps({"text": "hello"})),
        tool_call("b", "press_keys", json.dumps({"keys": ["enter"]})),
        tool_call("c", "click", json.dumps({"x": 5, "y": 5, "sensitive": True, "reason": "send"})),
    ]
    client = FakeClient([reply(calls=calls), reply("ok")])
    time = FakeTime()
    box = ToolBox(executor, capture=make_shot, sleep=time.sleep, clock=time.clock)
    seen_at_confirm = []
    agent = Agent(client, "m", box,
                  confirm=lambda d: seen_at_confirm.append(list(executor.calls)) or False)
    agent.run("type and send")
    assert seen_at_confirm == [[]]  # nothing typed/pressed before approval
    assert executor.calls == []


def test_wake_word_is_default_and_destructive_commands_confirm():
    assert Config().wake_word is True
    for said in ("close the window", "close the tab", "lock the computer", "press delete"):
        command = commands.parse(said, platform="win32")
        assert command is not None and command.confirm, said
    assert not commands.parse("scroll down", platform="win32").confirm


def test_visual_confirm_required_for_high_risk():
    for text in ("click Send", "pay now", "delete file", "grant access", "close the window"):
        assert safety.visual_confirm_required(text), text
    assert not safety.visual_confirm_required("click Save")


def test_private_dry_run_sends_no_screenshot_or_context(executor):
    client = FakeClient([
        reply(calls=[tool_call("s", "screenshot", "{}"),
                     tool_call("c", "click", json.dumps({"x": 1, "y": 1}))]),
        reply("planned"),
    ])
    shots = []
    time = FakeTime()
    box = ToolBox(executor, capture=lambda: shots.append(1) or make_shot(),
                  sleep=time.sleep, clock=time.clock)
    agent = Agent(client, "m", box, dry_run=True)
    agent.run("plan it", context={"window": "Bank", "selection": "secret text"})
    assert shots == []  # private dry-run captured nothing
    assert executor.calls == []
    sent = json.dumps(client.requests)
    assert "Bank" not in sent and "secret text" not in sent and "image_url" not in sent


def test_redaction_covers_bearer_userinfo_and_known_keys():
    text = ("Authorization: Bearer abcdefghijklmnop https://user:pass@example.com/x "
            "sk-abcdefghijklmnop ghp_abcdefghijklmnop")
    out = safety.redact(text)
    for secret in ("abcdefghijklmnop", "user:pass"):
        assert secret not in out


def test_plan_file_permissions_are_restrictive(tmp_path):
    from opensky.cli import _emit_plan
    from opensky.plan import DryRunPlan

    plan = DryRunPlan(task="x")
    agent = SimpleNamespace(plan=plan)
    out = tmp_path / "plan.json"
    out.write_text("old", encoding="utf-8")
    if os.name == "posix":
        out.chmod(0o644)
    _emit_plan(agent, "done", "json", str(out))
    if os.name == "posix":
        assert stat.S_IMODE(out.stat().st_mode) == 0o600


def test_list_models_stored_key_not_sent_to_typed_endpoint(monkeypatch, no_keychain):
    import opensky.llm
    from opensky.engine import Engine

    sent = []
    monkeypatch.setattr(opensky.llm, "list_models", lambda base, key: sent.append((base, key)) or ["m"])
    no_keychain["openai"] = "sk-stored"
    engine = Engine(Config(provider="openai", model="m"), lambda event: None, lambda e: None)
    engine.list_models({"provider": "openai", "base_url": "https://elsewhere.example/v1"})
    engine.list_models({"provider": "openai"})  # preset origin: stored key is bound there
    assert sent == [("https://elsewhere.example/v1", ""), ("https://api.openai.com/v1", "sk-stored")]


def test_spoken_yes_cannot_confirm_send():
    from opensky.engine import Engine

    events = []
    engine = Engine(Config(provider="openai", model="m"), events.append, lambda e: None)
    engine.transcribe = lambda wav: "yes"
    engine.asking = True
    engine.asking_text = 'click on button "Send"'
    engine._hear(b"wav")
    assert not engine._confirm.is_set()
    assert any("press Allow" in e.get("text", "") for e in events)
