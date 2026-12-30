"""Verify checked-in artifacts and exact-version compatibility."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Literal
from uuid import UUID

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from core.contracts import (
    WIRE_SCHEMA_VERSION_V1,
    WIRE_SCHEMA_VERSION_V2,
    Observation,
    ObservationMessage,
    ProtocolError,
    ProtocolErrorCode,
    decode_message,
    parse_message_json,
    validate_message,
)
from core.contracts.schema_export import find_schema_drift, generate_schemas

REPOSITORY = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).with_name("fixtures")
SCHEMAS = REPOSITORY / "core" / "contracts" / "schemas"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validator(relative_path):
    return Draft202012Validator(
        load_json(SCHEMAS / relative_path), format_checker=Draft202012Validator.FORMAT_CHECKER
    )


def v2_wire(message_type="observation"):
    payloads = load_json(FIXTURES / "domain_valid.json")
    return {
        "schema_version": WIRE_SCHEMA_VERSION_V2,
        "message_id": str(UUID(int=101)),
        "message_type": message_type,
        "source": payloads["observation"]["source"],
        "timestamp": "2026-01-01T12:00:01Z",
        "clock": {"domain": "scenario", "clock_id": str(UUID(int=102))},
        "payload": payloads[message_type],
    }


def wire_bytes(record):
    return json.dumps(record).encode("utf-8")


def test_all_checked_in_schemas_are_valid_current_and_have_unique_identifiers():
    expected = generate_schemas()
    assert find_schema_drift(SCHEMAS, expected) == ()
    identifiers = set()
    for path, data in expected.items():
        # Read the checked-in file to validate the artifact external consumers see.
        schema = load_json(SCHEMAS / path)
        Draft202012Validator.check_schema(schema)
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        version = WIRE_SCHEMA_VERSION_V1 if path.parts[0] == "v1" else WIRE_SCHEMA_VERSION_V2
        identifier = schema["$id"]
        assert identifier.endswith(f"/{version}/{Path(*path.parts[1:]).as_posix()}")
        assert identifier not in identifiers
        assert schema["$comment"].endswith(f"{version}.")
        assert data.endswith(b"\n") and b"\r" not in data
        identifiers.add(identifier)


def run_export(root, *, check=False, seed="0"):
    command = [sys.executable, "-m", "core.contracts.schema_export", "--output-dir", str(root)]
    if check:
        command.append("--check")
    return subprocess.run(
        command,
        cwd=REPOSITORY,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONHASHSEED": seed},
        check=False,
    )


def test_cli_output_reproducible_across_processes(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    result = run_export(first, seed="31")
    assert result.returncode == 0, result.stderr
    result = run_export(second, seed="97")
    assert result.returncode == 0, result.stderr
    assert {p.relative_to(first): p.read_bytes() for p in first.rglob("*.schema.json")} == {
        p.relative_to(second): p.read_bytes() for p in second.rglob("*.schema.json")
    }
    assert find_schema_drift(first, generate_schemas()) == ()
    assert run_export(first, check=True).returncode == 0


def test_check_reports_stale_missing_and_unexpected_files_without_rewriting(tmp_path):
    result = run_export(tmp_path)
    assert result.returncode == 0, result.stderr
    changed = tmp_path / "v2" / "observation.schema.json"
    missing = tmp_path / "v1" / "message.schema.json"
    leftover = tmp_path / "retired" / "message.schema.json"
    changed.write_bytes(b"{}\n")
    missing.unlink()
    leftover.parent.mkdir()
    leftover.write_bytes(b"{}\n")
    result = run_export(tmp_path, check=True)
    assert result.returncode == 1
    assert "stale v2/observation.schema.json" in result.stdout
    assert "missing v1/message.schema.json" in result.stdout
    assert "unexpected retired/message.schema.json" in result.stdout
    assert changed.read_bytes() == b"{}\n"
    assert not missing.exists()
    assert leftover.read_bytes() == b"{}\n"


def test_legacy_fixtures_match_v1_wire_and_standalone_schemas_only():
    v1 = validator("v1/message.schema.json")
    v2 = validator("v2/message.schema.json")
    for record in load_json(FIXTURES / "v1_messages.json"):
        v1.validate(record)
        validator(f"v1/{record['kind']}.schema.json").validate(record)
        assert not v2.is_valid(record)
        assert parse_message_json(wire_bytes(record)).schema_version == WIRE_SCHEMA_VERSION_V1
        with pytest.raises(ProtocolError) as failure:
            decode_message(wire_bytes(record))
        assert failure.value.code is ProtocolErrorCode.UNSUPPORTED_SCHEMA_VERSION


def test_v2_fixtures_match_wire_and_all_standalone_payload_schemas():
    v1 = validator("v1/message.schema.json")
    v2 = validator("v2/message.schema.json")
    for family, payload in load_json(FIXTURES / "domain_valid.json").items():
        validator(f"v2/{family}.schema.json").validate(payload)
        record = v2_wire(family)
        v2.validate(record)
        assert not v1.is_valid(record)
        with pytest.raises(ValidationError):
            parse_message_json(wire_bytes(record))
        assert decode_message(wire_bytes(record)).schema_version == WIRE_SCHEMA_VERSION_V2


def test_exported_schemas_reject_representative_structural_errors():
    invalid = load_json(FIXTURES / "domain_invalid.json")
    # A string speed is a structural violation as well as a codec violation.
    payload = invalid["robot_action"]
    assert not validator("v2/robot_action.schema.json").is_valid(payload)
    assert not validator("v2/message.schema.json").is_valid(
        {**v2_wire("robot_action"), "payload": payload}
    )
    incorrect_tag = {**v2_wire(), "message_type": "robot_action"}
    assert not validator("v2/message.schema.json").is_valid(incorrect_tag)


@pytest.mark.parametrize("version", ["3.0.0", "2.0.1", "1.0.0", None, 2])
def test_unsupported_version_is_explicit_even_with_an_unknown_type(version):
    record = {**v2_wire(), "schema_version": version, "message_type": "new_message_type"}
    for validate, data in [(decode_message, wire_bytes(record)), (validate_message, record)]:
        with pytest.raises(ProtocolError) as failure:
            validate(data)
        assert failure.value.code is ProtocolErrorCode.UNSUPPORTED_SCHEMA_VERSION
        assert failure.value.issue.field_path == ("schema_version",)


class _FutureObservation(Observation):
    """A hypothetical optional addition used only to test compatibility."""

    annotation: str | None = None


class _FutureObservationMessage(ObservationMessage):
    schema_version: Literal["2.1.0"]
    payload: _FutureObservation


@pytest.mark.parametrize("addition", [None, "future annotation"])
def test_optional_field_compatibility_depends_on_direction(addition):
    old = v2_wire()
    newer_payload = {**old["payload"], "annotation": addition}
    old_payload_schema = validator("v2/observation.schema.json")
    new_payload_schema = Draft202012Validator(_FutureObservation.model_json_schema())
    new_payload_schema.validate(old["payload"])
    _FutureObservation.model_validate_json(wire_bytes(old["payload"]))
    new_payload_schema.validate(newer_payload)
    assert not old_payload_schema.is_valid(newer_payload)
    with pytest.raises(ValidationError, match="extra_forbidden"):
        Observation.model_validate_json(wire_bytes(newer_payload))

    future_wire = {**old, "schema_version": "2.1.0", "payload": newer_payload}
    future_schema = Draft202012Validator(_FutureObservationMessage.model_json_schema())
    future_schema.validate(future_wire)
    future_schema.validate({**future_wire, "payload": old["payload"]})
    assert not future_schema.is_valid(old)
    assert not validator("v2/message.schema.json").is_valid(future_wire)
    with pytest.raises(ProtocolError) as failure:
        decode_message(wire_bytes(future_wire))
    assert failure.value.code is ProtocolErrorCode.UNSUPPORTED_SCHEMA_VERSION
    with pytest.raises(ValidationError, match="literal_error"):
        _FutureObservationMessage.model_validate_json(wire_bytes(old))

    # Reusing the earlier version tag cannot make the new field acceptable.
    mislabeled_wire = {**future_wire, "schema_version": WIRE_SCHEMA_VERSION_V2}
    assert not validator("v2/message.schema.json").is_valid(mislabeled_wire)
    with pytest.raises(ProtocolError) as failure:
        decode_message(wire_bytes(mislabeled_wire))
    assert failure.value.code is ProtocolErrorCode.INVALID_PAYLOAD


@pytest.mark.parametrize("family", ["detected_object", "action_result", "hazard_event"])
def test_runtime_invariants_can_reject_schema_valid_payloads(family):
    payload = load_json(FIXTURES / "domain_invalid.json")[family]
    record = {**v2_wire(family), "payload": payload}
    # Rectangle fit, evidence for verification and hazard-clearance evidence
    # are checked by Python validators rather than the generated schema.
    validator(f"v2/{family}.schema.json").validate(payload)
    validator("v2/message.schema.json").validate(record)
    with pytest.raises(ProtocolError) as failure:
        decode_message(wire_bytes(record))
    assert failure.value.code is ProtocolErrorCode.INVALID_PAYLOAD
