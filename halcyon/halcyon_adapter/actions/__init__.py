"""
Action modules executed by the Halcyon adapter.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Protocol

from halcyon_core.intents import Intent
from .base import ActionResult


class ActionContext(Protocol):
    """Protocol for adapter context passed to actions."""

    project_root: Any
    system_log_path: Any
    adapter_id: str


class Action(Protocol):
    """Interface implemented by adapter actions."""

    async def execute(
        self,
        ctx: ActionContext,
        payload: Dict[str, Any],
        intent: Optional[Intent],
    ) -> ActionResult:
        """
        Execute the action and return a result payload.

        The returned ActionResult should include status, summary, outputs, metrics, and optional intent.
        """
