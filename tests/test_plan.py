import json
from types import SimpleNamespace

from opensky.agent import Agent
from opensky.cli import _emit_plan
from opensky.plan import DryRunPlan, render_plan
from opensky.tools import ToolBox


def test_plan_exports_redact_secrets():
    plan = DryRunPlan(task="mail a@example.com password=hunter2")
    plan.add(
        "type_text",
        "type_text(text='password=hunter2')",
        {"text": "password=hunter2", "api_key": "abc123", "url": "https://x.test/?token=abc"},
        needs_review=True,
    )
    plan.answer = "Done for a@example.com"
    for rendered in (plan.numbered(), plan.to_json(), plan.to_markdown()):
        assert "hunter2" not in rendered
        assert "a@example.com" not in rendered
        assert "abc123" not in rendered
        assert "token=abc" not in rendered
    data = json.loads(plan.to_json())
    assert data["steps"][0]["index"] == 1
    assert data["steps"][0]["needs_review"] is True
    assert "1. `type_text`" in plan.to_markdown()


class _Executor:
    def __init__(self):
        self.calls = []

    def click(self, *args, **kwargs):
        self.calls.append(("click", args, kwargs))

    def type_text(self, text):
        self.calls.append(("type", text))

    def open(self, target):
        self.calls.append(("open", target))


def test_agent_dry_run_collects_numbered_plan_without_executing():
    executor = _Executor()
    toolbox = ToolBox(executor, capture=lambda: (_ for _ in ()).throw(AssertionError("no capture")))
    agent = Agent(object(), "m", toolbox, dry_run=True)
    agent.plan = DryRunPlan(task="test")
    for name, args in [
        ("click", '{"x": 1, "y": 2}'),
        ("type_text", '{"text": "password=hunter2", "sensitive": true}'),
        ("open", '{"target": "https://example.test/setup.exe?token=abc"}'),
        ("wait", '{"seconds": 5}'),
    ]:
        result = agent._run_call(SimpleNamespace(function=SimpleNamespace(name=name, arguments=args)))
        assert result.ok
    assert executor.calls == []
    assert [step.index for step in agent.plan.steps] == [1, 2, 3, 4]
    assert agent.plan.steps[1].needs_review is True
    assert agent.plan.steps[2].needs_review is True
    assert "hunter2" not in agent.plan.to_json()


def test_cli_plan_export_writes_markdown_and_json(tmp_path, capsys):
    agent = SimpleNamespace(plan=DryRunPlan(task="open settings"))
    agent.plan.add("open", "open(target='settings')", {"target": "settings"})
    md = tmp_path / "nested" / "plan.md"
    _emit_plan(agent, "Planned.", "auto", str(md))
    assert "# FreeSky dry-run plan" in md.read_text()
    assert "dry-run plan" in capsys.readouterr().out

    js = tmp_path / "plan.json"
    _emit_plan(agent, "Planned.", "auto", str(js))
    assert json.loads(js.read_text())["steps"][0]["tool"] == "open"
    assert render_plan(agent.plan, "text").startswith("Planned.")
