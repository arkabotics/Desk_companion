"""Exercise shared primitives at Python and JSON validation boundaries."""

import json
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import pytest
from jsonschema import Draft202012Validator
from pydantic import TypeAdapter, ValidationError

from core.contracts import (
    ActionMode,
    ActionStatus,
    BoundingBox2D,
    ClockDomain,
    ClockReference,
    Confidence,
    EvidenceState,
    EvidenceValidity,
    EvidenceWindow,
    FrameId,
    HazardSeverity,
    HazardState,
    Identifier,
    IntentChannel,
    LocationState,
    ObservationModality,
    Position2D,
    Position3D,
    StructuredError,
    Timestamp,
    ValidationIssue,
    normalize_timestamp,
)

ID = UUID("12345678-90ab-4def-8000-000000000001")
PIXEL = {"image_width": 640, "image_height": 480, "x": 0, "y": 0}
BOX = {**PIXEL, "width": 640, "height": 480}
METRIC = {"frame_id": "bench/v1", "calibration_id": ID, "x": -0.25, "y": 0, "z": 1}
START = datetime(2026, 1, 1, 12, tzinfo=UTC)
END = START + timedelta(seconds=1)
ERROR = {"code": "execution.timeout", "component": "mock", "message": "No response"}


def test_identifier_requires_uuid_in_python_and_canonical_json():
    adapter = TypeAdapter(Identifier)
    assert adapter.validate_python(ID) == ID
    assert adapter.validate_json(json.dumps(str(ID))) == ID
    assert adapter.dump_json(ID) == f'"{ID}"'.encode()
    with pytest.raises(ValidationError):
        adapter.validate_python(str(ID))
    with pytest.raises(ValidationError):
        adapter.validate_python(UUID(int=0))


@pytest.mark.parametrize("value", [str(UUID(int=0)), ID.hex, str(ID).upper(), "", 0, None])
def test_invalid_wire_identifiers(value):
    with pytest.raises(ValidationError):
        TypeAdapter(Identifier).validate_json(json.dumps(value))


@pytest.mark.parametrize("value", ["", "bench right", "/bench", "ä", "x" * 129, 1, True])
def test_invalid_frame_ids(value):
    adapter = TypeAdapter(FrameId)
    with pytest.raises(ValidationError):
        adapter.validate_python(value)
    with pytest.raises(ValidationError):
        adapter.validate_json(json.dumps(value))


def test_frame_id_length_boundary():
    frame_id = "bench/" + "a" * 122
    assert TypeAdapter(FrameId).validate_python(frame_id) == frame_id


@pytest.mark.parametrize("value", [0, 0.5, 1])
def test_confidence_accepts_inclusive_bounds(value):
    adapter = TypeAdapter(Confidence)
    assert adapter.validate_python(value) == value
    assert adapter.validate_json(json.dumps(value)) == value


@pytest.mark.parametrize("value", [-0.01, 1.01, "0.5", True, None, float("nan"), float("inf")])
def test_confidence_rejects_coercion_and_out_of_range_values(value):
    adapter = TypeAdapter(Confidence)
    with pytest.raises(ValidationError):
        adapter.validate_python(value)
    with pytest.raises(ValidationError):
        adapter.validate_json(json.dumps(value))


@pytest.mark.parametrize(
    "model,values,units",
    [
        (Position2D, {**PIXEL, "x": 639.75, "y": 479.5}, "px"),
        (Position3D, METRIC, "m"),
        (BoundingBox2D, BOX, "px"),
        (BoundingBox2D, {**BOX, "x": 639.5, "y": 479.75, "width": 0.5, "height": 0.25}, "px"),
    ],
)
def test_geometry_round_trip(model, values, units):
    point = model.model_validate(values)
    assert point.units == units
    restored = model.model_validate_json(point.model_dump_json())
    assert restored == point
    Draft202012Validator(model.model_json_schema()).validate(point.model_dump(mode="json"))
    with pytest.raises(ValidationError):
        point.x = 10


@pytest.mark.parametrize(
    "model,base,changes",
    [
        (Position2D, PIXEL, {"x": -0.25}),
        (Position2D, PIXEL, {"x": 640}),
        (Position2D, PIXEL, {"y": 480}),
        (Position2D, PIXEL, {"image_width": 1.0}),
        (Position2D, PIXEL, {"image_height": 0}),
        (Position2D, PIXEL, {"units": "m"}),
        (Position3D, METRIC, {"units": "px"}),
        (Position3D, METRIC, {"uncertainty_m": -0.01}),
        (BoundingBox2D, BOX, {"x": 0.5}),
        (BoundingBox2D, BOX, {"y": 0.5}),
        (BoundingBox2D, BOX, {"x": 640, "width": 0.1}),
        (BoundingBox2D, BOX, {"x": -0.1}),
        (BoundingBox2D, BOX, {"height": 0}),
        (BoundingBox2D, BOX, {"width": -1}),
        (BoundingBox2D, BOX, {"width": float("inf")}),
    ],
)
def test_invalid_geometry(model, base, changes):
    values = {**base, **changes}
    with pytest.raises(ValidationError):
        model.model_validate(values)
    with pytest.raises(ValidationError):
        model.model_validate_json(json.dumps(values, default=str))


@pytest.mark.parametrize(
    "model,base", [(Position2D, PIXEL), (Position3D, METRIC), (BoundingBox2D, BOX)]
)
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), "0", True, None])
def test_coordinates_reject_nonfinite_and_coerced_values(model, base, value):
    values = {**base, "x": value}
    with pytest.raises(ValidationError):
        model.model_validate(values)
    with pytest.raises(ValidationError):
        model.model_validate_json(json.dumps(values, default=str))


def test_unknown_fields_rejected_in_python_and_json():
    payload = {**PIXEL, "color": "green"}
    with pytest.raises(ValidationError, match="extra_forbidden"):
        Position2D.model_validate(payload)
    with pytest.raises(ValidationError, match="extra_forbidden"):
        Position2D.model_validate_json(json.dumps(payload))


def test_absent_position_uncertainty_is_distinct_from_zero():
    assert Position3D.model_validate(METRIC).uncertainty_m is None
    assert Position3D.model_validate({**METRIC, "uncertainty_m": 0}).uncertainty_m == 0


def test_normalize_timestamp_preserves_instant_and_serializes_utc():
    adapter = TypeAdapter(Timestamp)
    offset = timezone(timedelta(hours=5, minutes=30))
    local_time = START.astimezone(offset)
    assert normalize_timestamp(local_time).tzinfo is UTC
    assert adapter.validate_python(local_time).tzinfo is UTC
    instant = adapter.validate_json(b'"2026-01-01T17:30:00.123456+05:30"')
    assert adapter.dump_json(instant) == b'"2026-01-01T12:00:00.123456Z"'


@pytest.mark.parametrize("value", [START.replace(tzinfo=None), START.isoformat(), 0, True])
def test_timestamp_rejects_python_values_without_an_aware_datetime(value):
    with pytest.raises(ValidationError):
        TypeAdapter(Timestamp).validate_python(value)


@pytest.mark.parametrize(
    "wire",
    [
        "0",
        '"0"',
        '"2026-01-01T12:00:00"',
        '"2026-01-01T12:00Z"',
        '"2026-01-01T12:00:00.1234567Z"',
        '"2026-13-01T12:00:00Z"',
        '"2026-01-01T12:00:00+01:60"',
        '"0001-01-01T00:00:00+01:00"',
    ],
)
def test_timestamp_rejects_bad_json_forms(wire):
    with pytest.raises(ValidationError):
        TypeAdapter(Timestamp).validate_json(wire)


def test_evidence_window_expires_and_preserves_original_capture_time():
    window = EvidenceWindow(
        observed_at=START,
        valid_until=END,
        validity=EvidenceValidity.VALID,
        state=EvidenceState.CURRENT,
    )
    restored = EvidenceWindow.model_validate_json(window.model_dump_json())
    assert restored == window
    assert restored.is_fresh(at=START)
    assert not restored.is_fresh(at=START - timedelta(microseconds=1))
    assert not restored.is_fresh(at=END)
    with pytest.raises(ValueError, match="timezone"):
        restored.is_fresh(at=START.replace(tzinfo=None))


@pytest.mark.parametrize(
    "state,validity",
    [
        (EvidenceState.PREDICTED, EvidenceValidity.VALID),
        (EvidenceState.LAST_KNOWN, EvidenceValidity.VALID),
        (EvidenceState.CURRENT, EvidenceValidity.INVALID),
    ],
)
def test_noncurrent_or_invalid_evidence_is_not_fresh(state, validity):
    window = EvidenceWindow(observed_at=START, valid_until=END, validity=validity, state=state)
    assert not window.is_fresh(at=START)


def test_evidence_window_rejects_nonpositive_duration():
    with pytest.raises(ValidationError, match="valid_until"):
        EvidenceWindow(
            observed_at=START,
            valid_until=START,
            validity=EvidenceValidity.VALID,
            state=EvidenceState.CURRENT,
        )


@pytest.mark.parametrize(
    "member",
    [
        ClockDomain.SCENARIO,
        EvidenceState.PREDICTED,
        EvidenceValidity.VALID,
        ObservationModality.SENSOR,
        LocationState.LOCATED,
        IntentChannel.WEB,
        ActionMode.MOCK,
        ActionStatus.VERIFIED,
        HazardSeverity.CRITICAL,
        HazardState.CLEARED,
    ],
)
def test_enum_types_use_members_in_python_and_values_in_json(member):
    adapter = TypeAdapter(type(member))
    assert adapter.validate_python(member, strict=True) is member
    assert adapter.validate_json(json.dumps(member.value), strict=True) is member
    with pytest.raises(ValidationError):
        adapter.validate_python(member.value, strict=True)
    with pytest.raises(ValidationError):
        adapter.validate_json('"unsupported"', strict=True)


def test_clock_reference_round_trip():
    clock = ClockReference(domain=ClockDomain.SCENARIO, clock_id=ID)
    assert ClockReference.model_validate_json(clock.model_dump_json()) == clock
    with pytest.raises(ValidationError):
        ClockReference.model_validate({"domain": "scenario", "clock_id": ID})


def test_structured_error_round_trip_and_retry_condition():
    detail = StructuredError(
        **ERROR, retryable=True, retry_condition="Reconcile the action outcome first"
    )
    assert StructuredError.model_validate_json(detail.model_dump_json()) == detail
    with pytest.raises(ValidationError, match="retry_condition"):
        StructuredError.model_validate({**ERROR, "retryable": True})
    with pytest.raises(ValidationError, match="bool_type"):
        StructuredError.model_validate_json(json.dumps({**ERROR, "retryable": 1}))


def test_validation_issue_has_immutable_path_and_rejects_blank_message():
    path = ("payload", "evidence_ids", 0)
    issue = ValidationIssue(code="invalid_uuid", field_path=path, message="Expected a UUID")
    assert ValidationIssue.model_validate_json(issue.model_dump_json()).field_path == path
    with pytest.raises(ValidationError):
        ValidationIssue.model_validate({"code": "invalid", "field_path": [], "message": "Error"})
    with pytest.raises(ValidationError, match="not be blank"):
        ValidationIssue(code="invalid", field_path=(), message="   ")
