from pathlib import Path
import json

from halcyon_core.execution_loop import ExecutionLoop, planned_phases
from halcyon_core.intents import load_intent


def test_execution_loop_records_phases(tmp_path: Path):
    log_path = tmp_path / "runs.jsonl"
    loop = ExecutionLoop(log_path)
    intent = load_intent({"verb": "analyze", "target": {"type": "repo"}})
    run = loop.start_run(intent)
    for phase in planned_phases():
        loop.record_phase(run.run_id, phase, "SUCCESS", f"phase {phase}")
    loop.finalize(run.run_id, "SUCCESS", "complete")

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert any(json.loads(line)["type"] == "run_started" for line in lines)
    assert any(json.loads(line).get("phase") == "document" for line in lines)
    assert any(json.loads(line)["type"] == "run_completed" for line in lines)
