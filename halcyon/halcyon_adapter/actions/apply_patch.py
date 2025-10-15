"""Apply patch action."""

from __future__ import annotations

import asyncio
import asyncio.subprocess
from typing import Any, Dict, Optional

from halcyon_core.intents import Intent

from .base import ActionResult


FORBIDDEN_PATTERNS = ("eval(", "exec(")


async def run(
    ctx: Any,
    payload: Dict[str, Any],
    intent: Optional[Intent],
) -> ActionResult:
    params = payload.get("parameters") or {}
    patch_text = params.get("patch")
    if not patch_text:
        return ActionResult(
            status="FAILED",
            summary="APPLY_PATCH missing 'patch' parameter.",
            outputs={},
            metrics={"runtime_sec": 0.0, "token_estimate": 0},
            intent=intent,
        )

    for forbidden in FORBIDDEN_PATTERNS:
        if forbidden in patch_text:
            return ActionResult(
                status="FAILED",
                summary="Patch contains forbidden pattern.",
                outputs={},
                metrics={"runtime_sec": 0.0, "token_estimate": 0},
                intent=intent,
            )

    process = await asyncio.create_subprocess_exec(
        "patch",
        "-p1",
        cwd=str(ctx.project_root),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate(input=patch_text.encode("utf-8"))
    status = "SUCCESS" if process.returncode == 0 else "FAILED"
    summary = "Patch applied successfully." if status == "SUCCESS" else "Failed to apply patch."
    outputs = {
        "stdout": stdout.decode("utf-8"),
        "stderr": stderr.decode("utf-8"),
    }
    return ActionResult(
        status=status,
        summary=summary,
        outputs=outputs,
        metrics={"runtime_sec": 0.0, "token_estimate": 0},
        intent=intent,
    )
