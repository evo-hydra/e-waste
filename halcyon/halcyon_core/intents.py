"""
Structured intent schema and parsing utilities for Halcyon.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union


class IntentParseError(ValueError):
    """Raised when an intent payload cannot be interpreted."""


# Canonical verbs Halcyon knows how to execute.
SUPPORTED_VERBS: Tuple[str, ...] = (
    "analyze",
    "inject",
    "scaffold",
    "test",
    "harden",
    "document",
    "review",
    "dispatch",
)

# Targets allow granular routing of verbs.
SUPPORTED_TARGETS: Tuple[str, ...] = (
    "repo",
    "file",
    "directory",
    "function",
    "module",
    "asset",
    "model",
    "playbook",
)


@dataclass(frozen=True)
class IntentTarget:
    """Represents the target Halcyon should act upon."""

    type: str
    identifier: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"type": self.type}
        if self.identifier is not None:
            payload["id"] = self.identifier
        if self.metadata:
            payload["metadata"] = self.metadata
        return payload


@dataclass(frozen=True)
class Intent:
    """Structured representation of an executable intent."""

    verb: str
    target: IntentTarget
    arguments: Dict[str, Any] = field(default_factory=dict)
    annotations: Dict[str, Any] = field(default_factory=dict)
    raw_source: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "verb": self.verb,
            "target": self.target.to_dict(),
            "arguments": self.arguments,
            "annotations": self.annotations,
        }


def load_intent(source: Union[str, Path, Mapping[str, Any]]) -> Intent:
    """
    Load an intent definition from JSON string, path to JSON, or mapping.
    """

    if isinstance(source, Mapping):
        data = dict(source)
        raw_source = None
    elif isinstance(source, (str, Path)):
        raw_source = str(source)
        data = _coerce_to_mapping(source)
    else:
        raise IntentParseError(f"Unsupported intent payload type: {type(source)!r}")

    intent = _parse_intent_dict(data, raw_source=raw_source)
    _validate_intent(intent)
    return intent


def _coerce_to_mapping(value: Union[str, Path]) -> Dict[str, Any]:
    """
    Interpret string input as JSON document or filesystem path.
    """

    if isinstance(value, Path):
        text = value.read_text(encoding="utf-8")
        return _parse_json(text)

    text = value.strip()
    path = Path(text)
    if path.exists():
        return _parse_json(path.read_text(encoding="utf-8"))
    return _parse_json(text)


def _parse_json(text: str) -> Dict[str, Any]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise IntentParseError(f"Intent JSON could not be parsed: {exc}") from exc
    if not isinstance(payload, dict):
        raise IntentParseError("Intent JSON must decode to an object.")
    return payload


def _parse_intent_dict(data: Mapping[str, Any], raw_source: Optional[str]) -> Intent:
    verb = str(data.get("verb", "")).strip().lower()
    target_payload = data.get("target", {})
    if not isinstance(target_payload, Mapping):
        raise IntentParseError("Intent 'target' must be an object.")
    target_type = str(target_payload.get("type", "")).strip().lower()
    identifier = target_payload.get("id")
    metadata = target_payload.get("metadata") or {}
    if not isinstance(metadata, Mapping):
        raise IntentParseError("Intent target metadata must be an object.")
    arguments = data.get("arguments") or {}
    annotations = data.get("annotations") or {}
    if not isinstance(arguments, Mapping):
        raise IntentParseError("Intent 'arguments' must be an object.")
    if not isinstance(annotations, Mapping):
        raise IntentParseError("Intent 'annotations' must be an object.")

    target = IntentTarget(
        type=target_type,
        identifier=str(identifier) if identifier is not None else None,
        metadata=dict(metadata),
    )
    return Intent(
        verb=verb,
        target=target,
        arguments=dict(arguments),
        annotations=dict(annotations),
        raw_source=raw_source,
    )


def _validate_intent(intent: Intent) -> None:
    if not intent.verb:
        raise IntentParseError("Intent verb is required.")
    if intent.verb not in SUPPORTED_VERBS:
        raise IntentParseError(f"Unsupported intent verb: {intent.verb!r}")

    target_type = intent.target.type
    if not target_type:
        raise IntentParseError("Intent target type is required.")
    if target_type not in SUPPORTED_TARGETS:
        raise IntentParseError(f"Unsupported intent target: {target_type!r}")


def format_intent_summary(intent: Intent) -> str:
    """Produce a short human-readable summary."""

    target_label = intent.target.identifier or intent.target.type
    return f"{intent.verb.upper()} → {target_label}"


def validate_intent_sequence(intents: Iterable[Intent]) -> List[Intent]:
    """
    Validate a batch of intents, returning them as a list.
    """

    parsed: List[Intent] = []
    for index, item in enumerate(intents, start=1):
        try:
            _validate_intent(item)
        except IntentParseError as exc:
            raise IntentParseError(f"Intent #{index} invalid: {exc}") from exc
        parsed.append(item)
    return parsed
