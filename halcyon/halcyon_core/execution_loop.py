"""Minimal FDMC+ execution loop skeleton."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from halcyon_core.intents import Intent

FDMC_PHASES: tuple[str, ...] = ("develop", "test", "harden", "document")


@dataclass
class PhaseEvent:
    phase: str
    status: str
    summary: str
    timestamp: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecutionRun:
    run_id: str
    created_at: str
    intent: Optional[Intent]
    events: list[PhaseEvent] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "events": [event.__dict__ for event in self.events],
        }
        if self.intent:
            payload["intent"] = self.intent.to_dict()
        return payload


def _iso_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


class ExecutionLoop:
    """Tracks FDMC phase progression for a single intent run."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._runs: Dict[str, ExecutionRun] = {}

    def start_run(self, intent: Optional[Intent] = None) -> ExecutionRun:
        run = ExecutionRun(run_id=str(uuid.uuid4()), created_at=_iso_now(), intent=intent)
        self._runs[run.run_id] = run
        self._append_event({"type": "run_started", **run.to_dict()})
        return run

    def record_phase(
        self,
        run_id: str,
        phase: str,
        status: str,
        summary: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        run = self._ensure_run(run_id)
        phase_key = phase.lower()
        if phase_key not in FDMC_PHASES:
            raise ValueError(f"Unknown FDMC phase: {phase}")
        event = PhaseEvent(
            phase=phase_key,
            status=status,
            summary=summary,
            timestamp=_iso_now(),
            metadata=dict(metadata or {}),
        )
        run.events.append(event)
        payload = {
            "type": "phase_recorded",
            "run_id": run_id,
            "phase": event.phase,
            "status": event.status,
            "summary": summary,
            "timestamp": event.timestamp,
            "metadata": event.metadata,
        }
        if run.intent:
            payload["intent"] = run.intent.to_dict()
        self._append_event(payload)

    def finalize(self, run_id: str, status: str, summary: str = "") -> None:
        run = self._ensure_run(run_id)
        payload = {
            "type": "run_completed",
            "run_id": run_id,
            "status": status,
            "summary": summary,
            "timestamp": _iso_now(),
        }
        if run.intent:
            payload["intent"] = run.intent.to_dict()
        self._append_event(payload)

    def _append_event(self, data: Dict[str, Any]) -> None:
        line = json.dumps(data)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def _ensure_run(self, run_id: str) -> ExecutionRun:
        if run_id not in self._runs:
            raise KeyError(f"Unknown execution run id: {run_id}")
        return self._runs[run_id]


def planned_phases() -> Iterable[str]:
    """Expose the default execution sequence."""
    return FDMC_PHASES
