"""MCP server: envelope fencing, local-only Confirm, takeover/kill switch."""

import json

from PIL import Image

from opensky.mcp_server import ENVELOPE_TTL, McpSession, handle, print_config
from opensky.screen import Screenshot
from opensky.tools import NullOverlay, ToolBox, ToolResult


class FakeExecutor:
    last_pos = None
    busy_until = 0.0

    def __init__(self):
        self.calls = []
        self.released = False

    def cursor(self):
        return (0, 0)

    def agent_is_busy(self):
        return False

    def click(self, x, y, button="left", clicks=1):
        self.calls.append(("click", x, y))

    def release_all(self):
        self.released = True


def make_session(confirm=lambda desc: False, confirm_all=False):
    clock = [1000.0]
    executor = FakeExecutor()
    shot = Screenshot(image=Image.new("RGB", (200, 100), "white"), scale=1.0, left=0, top=0)
    toolbox = ToolBox(executor, capture=lambda: shot, overlay=NullOverlay(), reader=None)
    session = McpSession(toolbox, confirm=confirm, confirm_all=confirm_all,
                         clock=lambda: clock[0], takeover=False)
    return session, executor, clock


def observe(session):
    result = session.call_tool("desktop_observe", {})
    meta = json.loads(result["content"][1]["text"])
    assert result["content"][0]["type"] == "image"
    return meta["envelope_id"]


def test_act_requires_newest_envelope_and_consumes_it():
    session, executor, _ = make_session()
    env = observe(session)
    bad = session.call_tool("desktop_act", {"envelope_id": "nope", "action": "click",
                                            "args": {"x": 10, "y": 10}})
    assert bad["isError"] and executor.calls == []
    ok = session.call_tool("desktop_act", {"envelope_id": env, "action": "click",
                                           "args": {"x": 10, "y": 10}})
    assert not ok["isError"] and executor.calls == [("click", 10, 10)]
    replay = session.call_tool("desktop_act", {"envelope_id": env, "action": "click",
                                               "args": {"x": 10, "y": 10}})
    assert replay["isError"] and len(executor.calls) == 1  # consumed: no replay


def test_new_observation_invalidates_old_envelope():
    session, executor, _ = make_session()
    old = observe(session)
    observe(session)
    result = session.call_tool("desktop_act", {"envelope_id": old, "action": "click",
                                               "args": {"x": 1, "y": 1}})
    assert result["isError"] and executor.calls == []


def test_envelope_expires():
    session, executor, clock = make_session()
    env = observe(session)
    clock[0] += ENVELOPE_TTL + 1
    result = session.call_tool("desktop_act", {"envelope_id": env, "action": "click",
                                               "args": {"x": 1, "y": 1}})
    assert result["isError"] and "expired" in result["content"][0]["text"]
    assert executor.calls == []


def test_sensitive_action_needs_local_confirm_and_no_tool_can_approve():
    asked = []
    session, executor, _ = make_session(confirm=lambda desc: asked.append(desc) or False)
    env = observe(session)
    result = session.call_tool("desktop_act", {"envelope_id": env, "action": "click",
                                               "args": {"x": 5, "y": 5, "sensitive": True,
                                                        "reason": "send the message"}})
    assert result["isError"] and "not approved locally" in result["content"][0]["text"]
    assert asked and executor.calls == []
    # There is deliberately no approve/confirm tool for the agent to call.
    for name in ("confirm", "approve", "desktop_confirm", "session_approve"):
        assert session.call_tool(name, {})["isError"]


def test_sensitive_action_runs_after_local_approval():
    session, executor, _ = make_session(confirm=lambda desc: True)
    env = observe(session)
    result = session.call_tool("desktop_act", {"envelope_id": env, "action": "click",
                                               "args": {"x": 5, "y": 5, "sensitive": True}})
    assert not result["isError"] and executor.calls == [("click", 5, 5)]


def test_takeover_pauses_and_resume_needs_quiet():
    session, executor, clock = make_session()
    env = observe(session)
    session._on_takeover(1.5)  # physical mouse/keyboard
    result = session.call_tool("desktop_act", {"envelope_id": env, "action": "click",
                                               "args": {"x": 1, "y": 1}})
    assert result["isError"] and "paused" in result["content"][0]["text"]
    assert session.call_tool("session_resume", {})["isError"]  # user still active
    clock[0] += 2.0
    assert not session.call_tool("session_resume", {})["isError"]
    # Envelope from before the takeover stays dead after resume.
    assert session.call_tool("desktop_act", {"envelope_id": env, "action": "click",
                                             "args": {"x": 1, "y": 1}})["isError"]
    assert executor.calls == []


def test_stop_releases_input_and_reports_measured_ack():
    session, executor, _ = make_session()
    env = observe(session)
    result = session.call_tool("session_stop", {})
    payload = json.loads(result["content"][0]["text"])
    assert payload["stopped"] and payload["ack_ms"] >= 0
    assert executor.released
    assert session.call_tool("desktop_act", {"envelope_id": env, "action": "click",
                                             "args": {"x": 1, "y": 1}})["isError"]
    status = json.loads(session.call_tool("session_status", {})["content"][0]["text"])
    assert status["state"] == "stopped" and status["last_stop_ack_ms"] == payload["ack_ms"]


def test_jsonrpc_initialize_tools_and_unknown_method():
    session, _, _ = make_session()
    init = handle(session, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "freesky"
    tools = handle(session, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = {t["name"] for t in tools["result"]["tools"]}
    assert {"desktop_observe", "desktop_act", "overlay_annotate",
            "session_status", "session_resume", "session_stop"} <= names
    assert handle(session, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    unknown = handle(session, {"jsonrpc": "2.0", "id": 3, "method": "nope"})
    assert unknown["error"]["code"] == -32601


def test_print_config_covers_clients():
    for client in ("claude", "codex", "cursor", "opencode"):
        assert "freesky" in print_config(client)
    assert "mcp_servers.freesky" in print_config("codex")
    assert json.loads(print_config("claude").split("\n", 1)[1])["mcpServers"]["freesky"]["args"] == ["mcp"]
