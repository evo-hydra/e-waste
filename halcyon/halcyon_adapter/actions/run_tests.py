"""Run tests action."""

from __future__ import annotations

import asyncio
import asyncio.subprocess
import os
from pathlib import Path
from typing import Any, Dict, Optional

from halcyon_core.intents import Intent

from .base import ActionResult


def is_dry_run(payload: Dict[str, Any]) -> bool:
    params = payload.get("parameters") or {}
    return bool(params.get("dry_run", False))


def build_env(payload: Dict[str, Any]) -> Dict[str, str]:
    params = payload.get("parameters") or {}
    env = params.get("env") or {}
    combined = dict(os.environ)
    for key, value in env.items():
        combined[str(key)] = str(value)
    return combined


async def run(
    ctx: Any,
    payload: Dict[str, Any],
    intent: Optional[Intent],
) -> ActionResult:
    if is_dry_run(payload):
        return ActionResult(
            status="SKIPPED",
            summary="Dry-run: tests not executed (dry_run=true).",
            outputs={"dry_run": True},
            metrics={"runtime_sec": 0.0, "token_estimate": 0},
            intent=intent,
        )

    project_root = Path(ctx.project_root)
    venv_python = project_root / ".venv" / "bin" / "python"
    python_executable = venv_python if venv_python.exists() else Path("python3")
    pytest_command = [str(python_executable), "-m", "pytest"]

    process = await asyncio.create_subprocess_exec(
        *pytest_command,
        cwd=str(project_root),
        env=build_env(payload),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    status = "SUCCESS" if process.returncode == 0 else "FAILED"
    summary = "Tests ran successfully." if status == "SUCCESS" else "Tests failed."
    outputs = {
        "stdout": stdout.decode("utf-8"),
        "stderr": stderr.decode("utf-8"),
        "command": " ".join(pytest_command),
    }
    return ActionResult(
        status=status,
        summary=summary,
        outputs=outputs,
        metrics={"runtime_sec": 0.0, "token_estimate": 0},
        intent=intent,
    )
