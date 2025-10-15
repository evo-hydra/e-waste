"""
Shared utilities for adapter actions.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from halcyon_core.intents import Intent


@dataclass(frozen=True)
class ActionResult:
    """Normalized result structure for adapter actions."""

    status: str
    summary: str
    outputs: Dict[str, Any]
    metrics: Dict[str, Any]
    intent: Optional[Intent] = None

    def to_payload(self) -> Dict[str, Any]:
        data = {
            "status": self.status,
            "summary": self.summary,
            "outputs": self.outputs,
            "metrics": self.metrics,
        }
        if self.intent:
            data["intent"] = self.intent.to_dict()
        return data


def resolve_project_path(project_root: Path, rel_path: str) -> Optional[Path]:
    """Return resolved path if it stays within the project root."""
    target = (project_root / rel_path).resolve()
    if not str(target).startswith(str(project_root.resolve())):
        return None
    return target
