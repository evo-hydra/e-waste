import asyncio
from pathlib import Path

import pytest

from halcyon_adapter.actions import document_run


class _Ctx:
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.runtime_dir = project_root / ".halcyon"
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.adapter_id = "adapter-test"


@pytest.mark.asyncio
async def test_document_action_writes_run_file(tmp_path: Path):
    ctx = _Ctx(tmp_path)
    payload = {
        "parameters": {
            "run_id": "run-123",
            "summary": "All good",
            "status": "SUCCESS",
            "notes": "documented",
        }
    }
    result = await document_run.run(ctx, payload, intent=None)
    assert result.status == "SUCCESS"
    doc_path = tmp_path / ".halcyon" / "runs" / "run-123.md"
    assert doc_path.exists()
    content = doc_path.read_text(encoding="utf-8")
    assert "All good" in content
