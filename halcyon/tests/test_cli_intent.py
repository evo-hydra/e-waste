import json
from typer.testing import CliRunner

from halcyon_core.intents import SUPPORTED_VERBS
from halcyon_cli import app

runner = CliRunner()


def test_cli_dispatch_with_structured_intent(monkeypatch, tmp_path):
    storage_root = tmp_path / "storage"
    monkeypatch.setenv("HALCYON_STORAGE_ROOT", str(storage_root))

    captured = {}

    async def fake_control_request(settings, payload):
        captured["payload"] = payload
        return {"payload": {"status": "DISPATCHED"}}

    monkeypatch.setattr("halcyon_cli._control_request", fake_control_request)

    intent_payload = {
        "verb": "analyze",
        "target": {"type": "repo", "id": "demo-project"},
        "arguments": {"focus": "fdmc_gaps"},
    }

    with runner.isolated_filesystem():
        result = runner.invoke(
            app,
            [
                "dispatch",
                "demo-project",
                "--intent",
                json.dumps(intent_payload),
            ],
        )
        assert result.exit_code == 0, result.stdout
        assert "Intent: ANALYZE" in result.stdout

    task = captured["payload"]["task"]
    assert task["project_id"] == "demo-project"
    assert task["command"] == "ANALYZE"
    assert task["intent"]["verb"] in SUPPORTED_VERBS
    assert task["parameters"]["focus"] == "fdmc_gaps"


def test_cli_dispatch_with_phase_chain(monkeypatch, tmp_path):
    storage_root = tmp_path / "storage"
    monkeypatch.setenv("HALCYON_STORAGE_ROOT", str(storage_root))

    phase_file = tmp_path / "chain.json"
    phase_file.write_text(json.dumps({"TODO_INJECT": ["run_tests", "document_run"]}), encoding="utf-8")

    captured = {}

    async def fake_control_request(settings, payload):
        captured["payload"] = payload
        return {"payload": {"status": "DISPATCHED", "execution_run_id": "run-123"}}

    monkeypatch.setattr("halcyon_cli._control_request", fake_control_request)

    intent_payload = {
        "verb": "analyze",
        "target": {"type": "repo"},
    }

    with runner.isolated_filesystem():
        result = runner.invoke(
            app,
            [
                "dispatch",
                "demo-project",
                "--intent",
                json.dumps(intent_payload),
                "--phase-chain",
                str(phase_file),
            ],
        )
        assert result.exit_code == 0, result.stdout
        assert "FDMC run ID" in result.stdout

    task = captured["payload"]["task"]
    assert task["phase_chain"] == {"TODO_INJECT": ["RUN_TESTS", "DOCUMENT_RUN"]}
