"""Action execution and telemetry helpers."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, Optional

from halcyon_core.intents import Intent

from . import ActionContext
from .apply_patch import run as apply_patch_run
from .run_tests import run as run_tests_run
from .todo_inject import run as todo_inject_run
from .document_run import run as document_run
from .base import ActionResult

ActionCallable = Callable[[ActionContext, Dict[str, Any], Optional[Intent]], Awaitable[ActionResult]]


@dataclass
class RegisteredAction:
    name: str
    handler: ActionCallable


class ActionExecutor:
    """Dispatch table for adapter actions."""

    def __init__(self) -> None:
        self._actions: Dict[str, RegisteredAction] = {
            "TODO_INJECT": RegisteredAction("TODO_INJECT", todo_inject_run),
            "RUN_TESTS": RegisteredAction("RUN_TESTS", run_tests_run),
            "APPLY_PATCH": RegisteredAction("APPLY_PATCH", apply_patch_run),
            "DOCUMENT_RUN": RegisteredAction("DOCUMENT_RUN", document_run),
        }

    async def execute(
        self,
        command: str,
        ctx: ActionContext,
        payload: Dict[str, Any],
        intent: Optional[Intent],
    ) -> Optional[ActionResult]:
        action = self._actions.get(command)
        if not action:
            return None
        return await action.handler(ctx, payload, intent)

    def supports(self, command: str) -> bool:
        return command in self._actions
