"""Document phase action."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from halcyon_core.intents import Intent

from .base import ActionResult


async def run(
    ctx: Any,
    payload: Dict[str, Any],
    intent: Optional[Intent],
) -> ActionResult:
    params = payload.get("parameters") or {}
    run_id = params.get("run_id") or payload.get("execution_run_id")
    status = params.get("status", payload.get("status", "UNKNOWN"))
    summary = params.get("summary", payload.get("summary", ""))
    notes = params.get("notes", "")

    if not run_id:
        return ActionResult(
            status="FAILED",
            summary="DOCUMENT_RUN missing 'run_id'.",
            outputs={},
            metrics={"runtime_sec": 0.0, "token_estimate": 0},
            intent=intent,
        )

    runs_dir = Path(ctx.runtime_dir) / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    doc_path = runs_dir / f"{run_id}.md"
    lines = [
        f"# FDMC Run {run_id}",
        "",
        f"Status: {status}",
    ]
    if summary:
        lines.extend(["", f"Summary: {summary}"])
    if notes:
        lines.extend(["", f"Notes: {notes}"])
    doc_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    project_root = Path(ctx.project_root)
    try:
        rel_path = doc_path.relative_to(project_root)
    except ValueError:
        rel_path = doc_path

    return ActionResult(
        status="SUCCESS",
        summary=f"Documented FDMC run {run_id}",
        outputs={"document_path": str(rel_path)},
        metrics={"runtime_sec": 0.0, "token_estimate": 0},
        intent=intent,
    )
