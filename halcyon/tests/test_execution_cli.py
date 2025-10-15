import json
from pathlib import Path

from typer.testing import CliRunner

from halcyon_cli import app

runner = CliRunner()


def test_execution_history(monkeypatch, tmp_path: Path):
    storage_root = tmp_path / "storage"
    logs_dir = storage_root / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / "fdmc_runs.jsonl"
    events = [
        {
            "type": "run_started",
            "run_id": "run-1",
            "created_at": "2025-10-15T12:00:00Z",
        },
        {
            "type": "phase_recorded",
            "run_id": "run-1",
            "phase": "develop",
            "status": "SUCCESS",
            "timestamp": "2025-10-15T12:00:10Z",
        },
        {
            "type": "run_completed",
            "run_id": "run-1",
            "status": "SUCCESS",
            "timestamp": "2025-10-15T12:00:30Z",
        },
    ]
    log_path.write_text("\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8")

    monkeypatch.setenv("HALCYON_STORAGE_ROOT", str(storage_root))
    result = runner.invoke(app, ["execution", "history", "--limit", "1"])
    assert result.exit_code == 0, result.stdout
    assert "run-1" in result.stdout
    assert "SUCCESS" in result.stdout


def test_execution_watch_once(monkeypatch, tmp_path: Path):
    storage_root = tmp_path / "storage"
    logs_dir = storage_root / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / "fdmc_runs.jsonl"
    log_path.write_text(
        json.dumps({"type": "run_started", "run_id": "run-2", "created_at": "now"}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HALCYON_STORAGE_ROOT", str(storage_root))
    result = runner.invoke(app, ["execution", "watch", "--run-id", "run-2", "--no-follow"])
    assert result.exit_code == 0, result.stdout
    assert "run=run-2" in result.stdout
