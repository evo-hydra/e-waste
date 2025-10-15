"""
Halcyon Core Service package.

This package hosts the long-running Halcyon service that coordinates
agent orchestration, policy enforcement, and project attachments.
"""

from typing import TYPE_CHECKING

from .config import HalcyonSettings  # noqa: F401
from .todo_tracker import TodoTracker, TodoItem  # noqa: F401
from .sprint_parser import parse_sprint_cards  # noqa: F401
from .execution_loop import ExecutionLoop, planned_phases  # noqa: F401

__all__ = [
    "HalcyonSettings",
    "HalcyonCoreService",
    "TodoTracker",
    "TodoItem",
    "parse_sprint_cards",
    "ExecutionLoop",
    "planned_phases",
]

if TYPE_CHECKING:  # pragma: no cover - import only for type checkers
    from .service import HalcyonCoreService


def __getattr__(name: str):
    if name == "HalcyonCoreService":
        from .service import HalcyonCoreService as _HalcyonCoreService

        return _HalcyonCoreService
    raise AttributeError(f"module 'halcyon_core' has no attribute {name!r}")
