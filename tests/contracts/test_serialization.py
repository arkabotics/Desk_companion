"""Tests for the public v2 message boundary and its v1 coexistence."""

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from core.contracts import (
    CONTRACT_REGISTRY,
    MAX_MESSAGE_BYTES,
    ClockDomain,
    ClockReference,
    MessageType,
    Observation,
    ObservationMessage,
    ProtocolError,
    ProtocolErrorCode,
    RobotAction,
    Source,
    decode_message,
    encode_message,
    message_v2_json_schema,
    parse_message_json,
    parse_message_v2_json,
    validate_message,
)

FIXTURES = Path(__file__).with_name("fixtures")
PAYLOADS = json.loads((FIXTURES / "domain_valid.json").read_text(encoding="utf-8"))
INVALID_PAYLOADS = json.loads((FIXTURES / "domain_invalid.json").read_text(encoding="utf-8"))


def wire(message_type: str = "observation") -> dict:
    """Combine independent payload fixtures with the registered v2 metadata."""
    return {
        "schema_version": "2.0.0",
        "message_id": str(UUID(int=101)),
        "message_type": message_type,
        "source": {"component": "publisher", "session_id": str(UUID(int=102)), "version": "1"},
        "timestamp": "2026-01-01T12:00:01Z",
        "clock": {"domain": "scenario", "clock_id": str(UUID(int=103))},
        "correlation_id": str(UUID(int=104)),
        "causation_id": str(UUID(int=105)),
        "payload": PAYLOADS[message_type],
    }


def to_bytes(value: object) -> bytes:
    return json.dumps(value).encode("utf-8")


@pytest.mark.parametrize("message_type", MessageType)
def test_registered_messages_round_trip_without_semantic_loss(message_type):
    original = wire(message_type.value)
    producer_message = decode_message(to_bytes(original))
    encoded = encode_message(producer_message)
    consumer_message = decode_message(encoded)
    assert isinstance(encoded, bytes)
    assert type(producer_message) is CONTRACT_REGISTRY[message_type]
    assert type(consumer_message) is type(producer_message)
    assert consumer_message.message_type is message_type
    assert consumer_message == producer_message
    assert (
        producer_message.payload.model_dump(mode="json", exclude_unset=True) == original["payload"]
    )
    assert validate_message(consumer_message.model_dump()) == consumer_message
    assert consumer_message.source.component == "publisher"
    assert consumer_message.causation_id == UUID(int=105)


def test_python_construction_and_optional_correlation():
    payload = Observation.model_validate_json(to_bytes(PAYLOADS["observation"]))
    message = ObservationMessage(
        schema_version="2.0.0",
        message_id=UUID(int=101),
        message_type=MessageType.OBSERVATION,
        source=Source(component="publisher", session_id=UUID(int=102), version="1"),
        timestamp=datetime(2026, 1, 1, 12, 0, 1, tzinfo=UTC),
        clock=ClockReference(domain=ClockDomain.SCENARIO, clock_id=UUID(int=103)),
        payload=payload,
    )
    assert decode_message(encode_message(message)) == message
    assert message.correlation_id is None and message.causation_id is None
    assert message.payload.source.component != message.source.component
    with pytest.raises(ValidationError, match="literal_error"):
        ObservationMessage.model_validate(
            {
                **message.model_dump(),
                "message_type": MessageType.ROBOT_ACTION,
            }
        )


def test_registry_and_exported_schema_cover_the_same_message_types():
    assert set(CONTRACT_REGISTRY) == set(MessageType)
    with pytest.raises(TypeError):
        CONTRACT_REGISTRY[MessageType.OBSERVATION] = ObservationMessage
    schema = message_v2_json_schema()
    assert schema["discriminator"]["propertyName"] == "message_type"
    assert set(schema["discriminator"]["mapping"]) == {item.value for item in MessageType}
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    for message_type in MessageType:
        data = wire(message_type.value)
        validator.validate(data)
        validator.validate(json.loads(encode_message(decode_message(to_bytes(data)))))
    assert not validator.is_valid({**wire(), "message_type": "robot_action"})


@pytest.mark.parametrize("family", MessageType)
def test_invalid_domain_examples_are_rejected_by_decode(family):
    data = {**wire(family.value), "payload": INVALID_PAYLOADS[family.value]}
    with pytest.raises(ProtocolError) as failure:
        decode_message(to_bytes(data))
    assert failure.value.code is ProtocolErrorCode.INVALID_PAYLOAD
    assert failure.value.issue.field_path == ("payload",)


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"{",
        b'{"x": NaN}',
        b'{"x": Infinity}',
        b"{} trailing",
        b'"\xff"',
        b"[" * 2000 + b"]" * 2000,
    ],
)
def test_malformed_json_returns_protocol_error(data):
    with pytest.raises(ProtocolError) as failure:
        decode_message(data)
    assert failure.value.code is ProtocolErrorCode.MALFORMED_JSON


@pytest.mark.parametrize(
    "data",
    [
        b'{"message_type":"observation","message_type":"robot_action"}',
        rb'{"payload":{"confidenc\u0065":0,"confidence":1}}',
        b'{"payload":[{"x":1,"x":1}]}',
    ],
)
def test_duplicate_keys_are_rejected_even_when_escaped_or_nested(data):
    with pytest.raises(ProtocolError) as failure:
        decode_message(data)
    assert failure.value.code is ProtocolErrorCode.DUPLICATE_KEY
    assert failure.value.issue.field_path == ()


@pytest.mark.parametrize(
    "field",
    ["message_type", "schema_version", "message_id", "timestamp", "source", "clock", "payload"],
)
def test_missing_envelope_fields_have_a_safe_field_path(field):
    data = wire()
    del data[field]
    with pytest.raises(ProtocolError) as failure:
        decode_message(to_bytes(data))
    assert failure.value.code is ProtocolErrorCode.MISSING_FIELD
    assert failure.value.issue.field_path == (field,)


@pytest.mark.parametrize(
    "override,code,field_path",
    [
        (
            {"schema_version": "77.0.0"},
            ProtocolErrorCode.UNSUPPORTED_SCHEMA_VERSION,
            ("schema_version",),
        ),
        (
            {"message_type": "arbitrary.module.Observation"},
            ProtocolErrorCode.UNKNOWN_MESSAGE_TYPE,
            ("message_type",),
        ),
        ({"message_type": "robot_action"}, ProtocolErrorCode.INVALID_PAYLOAD, ("payload",)),
        ({"payload": None}, ProtocolErrorCode.INVALID_PAYLOAD, ("payload",)),
        ({"timestamp": "2026-01-01T12:00:01"}, ProtocolErrorCode.INVALID_ENVELOPE, ("timestamp",)),
        ({"private_input": "sample text"}, ProtocolErrorCode.INVALID_ENVELOPE, ()),
    ],
)
def test_invalid_envelopes_have_structured_errors(override, code, field_path):
    with pytest.raises(ProtocolError) as failure:
        decode_message(to_bytes({**wire(), **override}))
    error = failure.value
    assert error.code is code
    assert error.issue.field_path == field_path
    assert error.issue.model_dump(mode="json")["code"] == code.value
    assert "arbitrary.module.Observation" not in error.issue.model_dump_json()
    assert "private_input" not in error.issue.model_dump_json()
    assert "sample text" not in str(error)


@pytest.mark.parametrize("data", [b"null", b"[]", b"0"])
def test_json_value_must_be_an_envelope_object(data):
    with pytest.raises(ProtocolError) as failure:
        decode_message(data)
    assert failure.value.code is ProtocolErrorCode.INVALID_ENVELOPE


@pytest.mark.parametrize(
    "message_type,timestamp",
    [
        ("observation", "2026-01-01T11:59:59Z"),
        ("world_object", "2026-01-01T12:00:00Z"),
        ("action_result", "2026-01-01T12:00:00Z"),
        ("robot_action", "2026-01-01T12:00:03Z"),
    ],
)
def test_payload_times_are_checked_against_publication(message_type, timestamp):
    with pytest.raises(ProtocolError) as failure:
        decode_message(to_bytes({**wire(message_type), "timestamp": timestamp}))
    assert failure.value.code is ProtocolErrorCode.INVALID_PAYLOAD


def test_size_limit_checked_before_parsing_and_accepts_exact_boundary():
    raw = to_bytes(wire())
    padded = raw.ljust(MAX_MESSAGE_BYTES, b" ")
    assert len(padded) == MAX_MESSAGE_BYTES
    assert decode_message(padded) == decode_message(raw)
    for data in (padded + b" ", b"x" * (MAX_MESSAGE_BYTES + 1)):
        with pytest.raises(ProtocolError) as failure:
            decode_message(data)
        assert failure.value.code is ProtocolErrorCode.MESSAGE_TOO_LARGE


def test_encoder_rejects_oversized_valid_model():
    original = decode_message(to_bytes(wire("robot_action")))
    assert isinstance(original.payload, RobotAction)
    fields = original.model_dump()
    fields["payload"]["preconditions"] = ("x" * 2048,) * 40
    validated = validate_message(fields)
    with pytest.raises(ProtocolError) as failure:
        encode_message(validated)
    assert failure.value.code is ProtocolErrorCode.MESSAGE_TOO_LARGE


def test_encoder_revalidates_payload_even_for_an_envelope_instance():
    message = decode_message(to_bytes(wire()))
    assert isinstance(message, ObservationMessage)
    # Simulate a caller bypassing the frozen model. The boundary still validates.
    object.__setattr__(message.payload, "sensor_id", "")
    with pytest.raises(ProtocolError) as failure:
        encode_message(message)
    assert failure.value.code is ProtocolErrorCode.INVALID_PAYLOAD


def test_text_parser_and_decoder_have_explicit_input_rules():
    raw = to_bytes(wire())
    assert parse_message_v2_json(raw.decode()) == decode_message(raw)
    with pytest.raises(TypeError, match="expects bytes"):
        decode_message(raw.decode())
    with pytest.raises(ProtocolError) as failure:
        parse_message_v2_json("\ud800")
    assert failure.value.code is ProtocolErrorCode.MALFORMED_JSON


def test_version_specific_entry_points_leave_v1_readable():
    legacy_records = json.loads((FIXTURES / "v1_messages.json").read_text(encoding="utf-8"))
    for record in legacy_records:
        assert parse_message_json(to_bytes(record)).schema_version == "1.0.0"
        with pytest.raises(ProtocolError):
            decode_message(to_bytes(record))
    with pytest.raises(ValidationError):
        parse_message_json(to_bytes(wire()))
