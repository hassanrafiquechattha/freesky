import json

from opensky.cli import main
from opensky.local_setup import Hardware, format_setup_report, recommend, setup_report


def hw(ram=None, vram=None):
    return Hardware(os_name="TestOS", architecture="x86_64", cpu_count=4, ram_gb=ram, vram_gb=vram)


def test_recommendation_tiers_are_conservative():
    assert recommend(hw(ram=4)).model == "qwen3-vl:2b-instruct"
    assert recommend(hw(ram=7.8)).model == "qwen3-vl:4b-instruct"
    assert recommend(hw(ram=16)).model == "qwen3-vl:8b-instruct"
    assert recommend(hw(ram=8, vram=12)).model == "qwen3-vl:8b-instruct"
    assert recommend(hw()).tier == "unknown-hardware"


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps({"data": [{"id": "qwen3-vl:8b-instruct"}, {"id": "other"}]}).encode()


def test_setup_report_checks_server_without_downloading():
    seen = []

    def opener(url, timeout):
        seen.append((url, timeout))
        return _Response()

    report = setup_report("ollama", hardware=hw(ram=32), opener=opener)
    assert seen == [("http://localhost:11434/v1/models", 2.0)]
    assert report["server"]["reachable"] is True
    assert report["server"]["recommended_model_ready"] is True
    assert report["downloads_started"] is False
    assert "ollama pull qwen3-vl:8b-instruct" in report["next_commands"]
    assert "nothing was downloaded" in format_setup_report(report)


def test_setup_report_handles_missing_server():
    def opener(_url, timeout):
        raise OSError("connection refused")

    report = setup_report("lmstudio", hardware=hw(ram=8), opener=opener)
    assert report["server"]["reachable"] is False
    assert "connection refused" in report["server"]["error"]
    assert any("LM Studio" in command for command in report["next_commands"])


def test_cli_setup_apply_writes_config_only(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FREESKY_HOME", str(tmp_path))
    monkeypatch.setattr(
        "opensky.local_setup.detect_hardware",
        lambda: hw(ram=16),
    )
    assert main(["setup", "--local", "ollama", "--no-check", "--apply"]) == 0
    out = capsys.readouterr().out
    assert "Recommended model: qwen3-vl:8b-instruct" in out
    assert "no model was downloaded" in out
    saved = json.loads((tmp_path / "config.json").read_text())
    assert saved["provider"] == "ollama"
    assert saved["model"] == "qwen3-vl:8b-instruct"


def test_cli_models_recommend_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FREESKY_HOME", str(tmp_path))
    monkeypatch.setattr("opensky.local_setup.detect_hardware", lambda: hw(ram=8))
    assert main(["models", "recommend", "--provider", "lmstudio", "--no-check", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["provider"] == "lmstudio"
    assert report["recommendation"]["model"] == "qwen3-vl:4b-instruct"
