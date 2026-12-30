"""Boundary, interoperability and regression checks against recorded v1 payloads."""

import copy
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from uuid import UUID

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from core.contracts import (
    ActionRequest,
    ActionResult,
    ErrorEvent,
    ObjectObservation,
    Position3D,
    Source,
    message_json_schema,
    parse_message_json,
)

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "v1_messages.json").read_text())
CLASSES = [ObjectObservation, ActionRequest, ActionResult, ErrorEvent]


@pytest.mark.parametrize("index", range(4))
def test_recorded_v1_round_trip(index):
    payload = FIXTURES[index]
    message = parse_message_json(json.dumps(payload))
    assert isinstance(message, CLASSES[index])
    assert parse_message_json(message.model_dump_json().encode()) == message
    assert message.model_dump(mode="json", exclude_unset=True) == payload


@pytest.mark.parametrize("index", range(4))
def test_schema_accepts_recorded_and_serialized_messages(index):
    schema = message_json_schema()
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    validator.validate(FIXTURES[index])
    validator.validate(parse_message_json(json.dumps(FIXTURES[index])).model_dump(mode="json"))


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", "2.0.0"),
        ("schema_version", None),
        ("kind", "actuate"),
        ("confidence", -0.01),
        ("confidence", 1.01),
        ("confidence", "0.9"),
        ("confidence", True),
        ("confidence", float("nan")),
        ("confidence", float("inf")),
        ("message_id", "invalid"),
        ("observed_at", "2026-01-01T12:00:00"),
        ("emitted_at", "yesterday"),
        ("valid_until", "2026-01-01T12:00:00Z"),
        ("emitted_at", "2026-01-01T11:59:59Z"),
        ("label", ""),
        ("unknown_field", 3),
    ],
)
def test_invalid_observations(field, value):
    payload = dict(FIXTURES[0], **{field: value})
    with pytest.raises(ValidationError):
        parse_message_json(json.dumps(payload))


@pytest.mark.parametrize("field", ["schema_version", "message_id", "source", "track"])
def test_missing_required_fields(field):
    payload = dict(FIXTURES[0])
    del payload[field]
    with pytest.raises(ValidationError):
        parse_message_json(json.dumps(payload))


@pytest.mark.parametrize("payload", ["", "{", "null", "[]", "42"])
def test_invalid_envelopes(payload):
    with pytest.raises(ValidationError):
        parse_message_json(payload)


@pytest.mark.parametrize(
    "change",
    [
        {"units": "mm"},
        {"x": "0.1"},
        {"x": True},
        {"x": float("inf")},
        {"uncertainty_m": -1},
        {"frame_id": ""},
        {"calibration_id": "missing"},
    ],
)
def test_geometry_rejects_ambiguous_or_nonfinite_data(change):
    with pytest.raises(ValidationError):
        parse_message_json(
            json.dumps(dict(FIXTURES[0], position=dict(FIXTURES[0]["position"], **change)))
        )


@pytest.mark.parametrize("confidence", [0.0, 1.0])
def test_confidence_endpoints(confidence):
    message = parse_message_json(json.dumps(dict(FIXTURES[0], confidence=confidence)))
    assert message.confidence == confidence


def test_freshness_has_exclusive_expiry_and_no_implicit_clock():
    obs = parse_message_json(json.dumps(FIXTURES[0]))
    assert obs.is_fresh(at=obs.observed_at)
    assert not obs.is_fresh(at=obs.valid_until)
    assert not obs.is_fresh(at=datetime.fromisoformat("2026-01-01T11:00:00+00:00"))
    with pytest.raises(ValueError):
        obs.is_fresh(at=datetime(2026, 1, 1))
    for change in [{"state": "last_known"}, {"validity": "invalid"}]:
        historical = parse_message_json(json.dumps(dict(FIXTURES[0], **change)))
        assert not historical.is_fresh(at=historical.observed_at)


def test_timezone_offsets_compare_as_instants():
    payload = dict(FIXTURES[0], observed_at="2026-01-01T13:00:00+01:00")
    obs = parse_message_json(json.dumps(payload))
    assert obs.is_fresh(at=datetime.fromisoformat("2026-01-01T12:00:01+00:00"))


def test_identity_and_track_scopes_are_distinct():
    obs = parse_message_json(json.dumps(FIXTURES[0]))
    assert obs.object_id is None
    assert obs.track.track_id == "17"
    payload = copy.deepcopy(FIXTURES[0])
    payload["track"]["session_id"] = "00000000-0000-4000-8000-000000000009"
    other = parse_message_json(json.dumps(payload))
    assert other.track != obs.track


@pytest.mark.parametrize(
    "change",
    [
        {"mode": "real"},
        {"deadline": "2026-01-01T12:00:01Z"},
        {"preconditions": []},
        {"parameters": {"bad": float("nan")}},
        {"parameters": {"nested": [float("inf")]}},
    ],
)
def test_invalid_proposals(change):
    with pytest.raises(ValidationError):
        parse_message_json(json.dumps(dict(FIXTURES[1], **change)))


@pytest.mark.parametrize(
    "status", ["submitted", "acknowledged", "running", "completed", "cancelled"]
)
def test_nonverified_states_need_no_evidence(status):
    payload = dict(FIXTURES[2], status=status, evidence_ids=[])
    assert parse_message_json(json.dumps(payload)).status == status


@pytest.mark.parametrize("status", ["rejected", "failed", "timed_out", "unknown"])
def test_failure_requires_structured_error(status):
    payload = dict(FIXTURES[2], status=status, evidence_ids=[])
    with pytest.raises(ValidationError):
        parse_message_json(json.dumps(payload))
    payload["error"] = FIXTURES[3]["error"]
    assert parse_message_json(json.dumps(payload)).error.code == "connection_lost"


def test_verification_and_error_invariants():
    for change in [
        {"evidence_ids": []},
        {"evidence_ids": FIXTURES[2]["evidence_ids"] * 2},
        {"error": FIXTURES[3]["error"]},
    ]:
        with pytest.raises(ValidationError):
            parse_message_json(json.dumps(dict(FIXTURES[2], **change)))
    payload = copy.deepcopy(FIXTURES[3])
    payload["error"]["retryable"] = True
    with pytest.raises(ValidationError):
        parse_message_json(json.dumps(payload))
    payload["error"]["retry_condition"] = "Reconcile effects before retry"
    assert parse_message_json(json.dumps(payload)).error.retryable


def test_nested_instances_are_revalidated_and_fields_are_frozen():
    message = parse_message_json(json.dumps(FIXTURES[0]))
    with pytest.raises(ValidationError):
        message.confidence = -1
    bad = Source.model_construct(component="", session_id=UUID(int=1), version="1")
    with pytest.raises(ValidationError):
        ObjectObservation.model_validate(dict(message.__dict__, source=bad))


def test_external_schema_rejects_bad_shape_and_version():
    validator = Draft202012Validator(message_json_schema())
    for change in [{"schema_version": "9"}, {"confidence": "0.9"}, {"units": "mm"}]:
        payload = copy.deepcopy(FIXTURES[0])
        if "units" in change:
            payload["position"].update(change)
        else:
            payload.update(change)
        assert not validator.is_valid(payload)


def test_import_has_no_optional_robot_or_vision_dependencies():
    code = """
import sys
from core.contracts import parse_message_json
assert not any(m in sys.modules for m in ['rclpy', 'cv2', 'torch', 'sqlalchemy'])
"""
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True)


def test_schema_cli():
    result = subprocess.run(
        [sys.executable, "-m", "core.contracts"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stderr == ""
    assert json.loads(result.stdout) == message_json_schema()


def test_example():
    result = subprocess.run(
        [sys.executable, "-m", "core.contracts.examples.round_trip"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Round trip verified" in result.stdout


def test_python_constructor_rejects_coercion():
    with pytest.raises(ValidationError):
        Position3D(
            frame_id="bench",
            calibration_id=UUID(int=1),
            x="0.1",
            y=0.2,
            z=0.3,
        )
