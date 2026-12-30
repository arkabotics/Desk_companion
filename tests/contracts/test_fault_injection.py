"""Check that malformed payloads fail at both public validation boundaries."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from core.contracts import (
    ActionMode,
    ProtocolError,
    ProtocolErrorCode,
    decode_message,
    encode_message,
    validate_message,
)

REPOSITORY = Path(__file__).resolve().parents[2]


def assert_payload_rejected(wire, python_values):
    for validate, data in [
        (decode_message, json.dumps(wire).encode()),
        (validate_message, python_values),
    ]:
        with pytest.raises(ProtocolError) as failure:
            validate(data)
        assert failure.value.code is ProtocolErrorCode.INVALID_PAYLOAD
        assert failure.value.issue.field_path == ("payload",)


@pytest.mark.parametrize(
    ("family", "required_field"),
    [
        ("observation", "sensor_id"),
        ("detected_object", "detection_id"),
        ("tracked_object", "track"),
        ("world_object", "location_state"),
        ("user_intent", "channel"),
        ("robot_action", "invocation"),
        ("action_result", "status"),
        ("hazard_event", "severity"),
    ],
)
@pytest.mark.parametrize("fault", ["missing", "unexpected"])
def test_every_family_rejects_missing_or_unexpected_payload_fields(
    make_message, family, required_field, fault
):
    wire = make_message(family)
    python_values = decode_message(json.dumps(wire).encode()).model_dump()
    for message in (wire, python_values):
        if fault == "missing":
            del message["payload"][required_field]
        else:
            message["payload"]["unexpected"] = "unrecognized field"
    assert_payload_rejected(wire, python_values)


@pytest.mark.parametrize(
    ("family", "field_path", "value"),
    [
        ("robot_action", ("mode",), "maintenance"),
        ("robot_action", ("invocation", "skill"), "drop"),
        ("robot_action", ("invocation", "parameters", "speed_m_s"), "0.2"),
        ("robot_action", ("world_revision",), True),
        ("robot_action", ("preconditions",), None),
        ("robot_action", ("intent_id",), 23),
        ("user_intent", ("clarification_required",), False),
        ("detected_object", ("confidence",), 2),
        ("detected_object", ("bbox", "image_height"), 0),
        ("detected_object", ("bbox", "x"), -1),
        ("world_object", ("location_state",), "lost"),
        ("world_object", ("position", "x"), "0.25"),
        ("action_result", ("evidence_ids",), None),
        ("hazard_event", ("severity",), "unsupported"),
    ],
)
def test_invalid_field_values_are_rejected_without_coercion(
    make_message, family, field_path, value
):
    wire = make_message(family)
    python_values = decode_message(json.dumps(wire).encode()).model_dump()
    for message in (wire, python_values):
        owner = message["payload"]
        for field in field_path[:-1]:
            owner = owner[field]
        owner[field_path[-1]] = value
    assert_payload_rejected(wire, python_values)


@pytest.mark.parametrize("present", [False, True], ids=["missing", "null"])
def test_metric_place_target_requires_a_frame(make_message, present):
    wire = make_message()
    position = make_message("world_object")["payload"]["position"]
    wire["payload"]["invocation"].update(
        skill="place", parameters={"speed_m_s": 0.2, "position": position}
    )
    python_values = decode_message(json.dumps(wire).encode()).model_dump()
    for data in (wire, python_values):
        place = data["payload"]["invocation"]["parameters"]["position"]
        if present:
            place["frame_id"] = None
        else:
            del place["frame_id"]
    assert_payload_rejected(wire, python_values)


@pytest.mark.parametrize("family", ["detected_object", "tracked_object"])
def test_detection_and_track_require_some_geometry(make_message, family):
    wire = make_message(family)
    python_values = decode_message(json.dumps(wire).encode()).model_dump()
    for message in (wire, python_values):
        message["payload"].update(bbox=None, position=None)
    assert_payload_rejected(wire, python_values)


def test_typed_python_action_requires_native_values_while_wire_accepts_json_representations(
    make_message,
):
    wire = make_message()
    typed = decode_message(json.dumps(wire).encode())
    assert validate_message(typed.model_dump()) == typed
    assert typed.payload.mode is ActionMode.MOCK
    with pytest.raises(ProtocolError):
        validate_message(wire)


def test_nested_action_values_are_frozen_and_exported_data_is_independent(make_message):
    message = decode_message(json.dumps(make_message()).encode())
    with pytest.raises(ValidationError, match="frozen"):
        message.payload.invocation.parameters.speed_m_s = 2
    with pytest.raises(ValidationError, match="frozen"):
        message.payload.target_object_ids += message.payload.target_object_ids
    copied = message.model_dump(mode="json")
    copied["payload"]["target_object_ids"].clear()
    copied["payload"]["invocation"]["parameters"]["speed_m_s"] = False
    assert decode_message(encode_message(message)) == message
    with pytest.raises(ProtocolError) as failure:
        decode_message(json.dumps(copied).encode())
    assert failure.value.code is ProtocolErrorCode.INVALID_PAYLOAD


def test_result_progress_with_a_failure_error_is_rejected(make_message):
    wire = make_message("action_result")
    wire["payload"].update(
        status="running",
        completed_at=None,
        error={"code": "failed", "component": "mock", "message": "Failure", "retryable": False},
    )
    with pytest.raises(ProtocolError) as failure:
        decode_message(json.dumps(wire).encode())
    assert failure.value.code is ProtocolErrorCode.INVALID_PAYLOAD


def test_imports_work_when_application_hardware_and_development_dependencies_are_blocked():
    code = """
import importlib.abc
import sys

sys.path.insert(0, sys.argv[1])
forbidden = {
    "applications", "perception", "execution", "intelligence", "infrastructure",
    "virtual_workbench", "rclpy", "cv2", "numpy", "torch", "fastapi", "sqlalchemy",
    "pytest", "hypothesis", "coverage", "jsonschema",
}
attempted = []
# Coverage may instrument this subprocess before the application import.
preloaded = forbidden.intersection(sys.modules)
assert preloaded <= {"coverage"}, preloaded

class BlockOutsideContracts(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        root = fullname.split(".")[0]
        outside_owner = root == "core" and fullname != "core" and not (
            fullname == "core.contracts" or fullname.startswith("core.contracts.")
        )
        if root in forbidden or outside_owner:
            attempted.append(fullname)
            raise ModuleNotFoundError(fullname)

sys.meta_path.insert(0, BlockOutsideContracts())
from core import contracts
from core.contracts.schema_export import generate_schemas

assert len(set(contracts.__all__)) == len(contracts.__all__)
assert all(hasattr(contracts, public) for public in contracts.__all__)
assert len(contracts.CONTRACT_REGISTRY) == 8
assert generate_schemas()
assert not attempted, attempted
assert forbidden.intersection(sys.modules) == preloaded
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(REPOSITORY)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
