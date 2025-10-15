"""TODO injection action."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from halcyon_core.intents import Intent

from .base import ActionResult, resolve_project_path


def _infer_comment_prefix(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in {".py", ".sh", ".rb"}:
        return "#"
    if ext in {".js", ".ts", ".java", ".c", ".cpp", ".go", ".swift", ".rs"}:
        return "//"
    return "#"


async def run(
    ctx: Any,
    payload: Dict[str, Any],
    intent: Optional[Intent],
) -> ActionResult:
    params = payload.get("parameters") or {}
    todo_text = params.get("todo") or params.get("text")
    rel_path = params.get("file") or params.get("path")
    line_number = params.get("line")

    if not todo_text or not rel_path:
        return ActionResult(
            status="FAILED",
            summary="TODO_INJECT missing required parameters 'todo' and/or 'file'.",
            outputs={},
            metrics={"runtime_sec": 0.0, "token_estimate": 0},
            intent=intent,
        )

    target_path = resolve_project_path(Path(ctx.project_root), str(rel_path))
    if not target_path:
        return ActionResult(
            status="FAILED",
            summary="Target path escapes project root.",
            outputs={},
            metrics={"runtime_sec": 0.0, "token_estimate": 0},
            intent=intent,
        )

    comment_prefix = _infer_comment_prefix(target_path)
    todo_line = f"{comment_prefix} TODO: {todo_text}".rstrip() + "\n"

    try:
        content = target_path.read_text(encoding="utf-8").splitlines(keepends=True)
    except FileNotFoundError:
        return ActionResult(
            status="FAILED",
            summary=f"File '{rel_path}' not found.",
            outputs={},
            metrics={"runtime_sec": 0.0, "token_estimate": 0},
            intent=intent,
        )

    insert_index = len(content)
    if line_number:
        try:
            line_idx = max(0, int(line_number) - 1)
        except ValueError:
            line_idx = insert_index
        insert_index = min(line_idx, len(content))

    content.insert(insert_index, todo_line)
    target_path.write_text("".join(content), encoding="utf-8")

    outputs = {
        "files_changed": [
            {
                "path": rel_path,
                "diff_summary": f"Inserted TODO at line {insert_index + 1}",
            }
        ]
    }
    return ActionResult(
        status="SUCCESS",
        summary=f"Inserted TODO into {rel_path}",
        outputs=outputs,
        metrics={"runtime_sec": 0.0, "token_estimate": 0},
        intent=intent,
    )
