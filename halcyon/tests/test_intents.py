import json
from pathlib import Path

import pytest

from halcyon_core.intents import (
    IntentParseError,
    format_intent_summary,
    load_intent,
)


def test_load_intent_from_mapping():
    intent = load_intent(
        {
            "verb": "analyze",
            "target": {"type": "repo", "id": "sample"},
            "arguments": {"focus": "coverage"},
            "annotations": {"priority": "high"},
        }
    )
    assert intent.verb == "analyze"
    assert intent.target.type == "repo"
    assert intent.target.identifier == "sample"
    assert intent.arguments["focus"] == "coverage"
    assert format_intent_summary(intent) == "ANALYZE → sample"


def test_load_intent_from_json_string(tmp_path: Path):
    payload = {
        "verb": "test",
        "target": {"type": "repo"},
        "arguments": {"suite": "unit"},
    }
    json_path = tmp_path / "intent.json"
    json_path.write_text(json.dumps(payload), encoding="utf-8")
    intent_from_path = load_intent(json_path)
    assert intent_from_path.verb == "test"
    assert intent_from_path.target.type == "repo"
    assert intent_from_path.arguments["suite"] == "unit"


def test_load_intent_rejects_unknown(tmp_path: Path):
    with pytest.raises(IntentParseError):
        load_intent({"verb": "unknown", "target": {"type": "repo"}})
    with pytest.raises(IntentParseError):
        load_intent({"verb": "analyze", "target": {"type": "unknown"}})
