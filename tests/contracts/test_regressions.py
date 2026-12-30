"""Previously observed defects at the JSON and Python boundaries."""

import json
from datetime import datetime, timedelta, tzinfo
from pathlib import Path

import pytest
from pydantic import ValidationError

from core.contracts import (
    ActionRequest,
    ObjectObservation,
    ProtocolError,
    ProtocolErrorCode,
    decode_message,
    encode_message,
    parse_message_json,
)

FIXTURES = Path(__file__).with_name("fixtures")
LEGACY = {
    msg["kind"]: msg
    for msg in json.loads((FIXTURES / "v1_messages.json").read_text(encoding="utf-8"))
}


@pytest.mark.parametrize("as_bytes", [False, True])
@pytest.mark.parametrize("nested", [False, True])
def test_legacy_rejects_duplicate_action_fields(as_bytes, nested):
    action = LEGACY["action_request"]
    if nested:
        # JSON escapes in member names must be decoded before detecting duplicates.
        wire = json.dumps({**action, "parameters": {}}).replace(
            '"parameters": {}', r'"parameters": {"speed":false,"sp\u0065ed":1}'
        )
    else:
        wire = '{"mode":"invalid",' + json.dumps(action)[1:]
    with pytest.raises(ValidationError, match="duplicate"):
        parse_message_json(wire.encode("utf-8") if as_bytes else wire)


def test_missing_version_on_a_bypassed_frozen_message_is_a_protocol_error(make_message):
    message = decode_message(json.dumps(make_message()).encode())
    # Simulate in-process code bypassing the frozen model.
    object.__delattr__(message, "schema_version")
    with pytest.raises(ProtocolError) as failure:
        encode_message(message)
    assert failure.value.code is ProtocolErrorCode.MISSING_FIELD
    assert failure.value.issue.field_path == ("schema_version",)


def test_legacy_mutable_parameters_are_revalidated_after_nested_mutation():
    record = {**LEGACY["action_request"], "parameters": {"nested": {"speeds": [0.2]}}}
    action = parse_message_json(json.dumps(record))
    assert isinstance(action, ActionRequest)
    action.parameters["nested"]["speeds"].append(float("inf"))
    with pytest.raises(ValidationError, match="finite") as failure:
        ActionRequest.model_validate(action)
    assert failure.value.errors()[0]["loc"][0] == "parameters"


class _RepeatedHour(tzinfo):
    """Two UTC offsets for the same local hour, without a system zone database."""

    def utcoffset(self, value):
        return timedelta(hours=-4 - (value.fold if value else 0))

    def dst(self, value):
        return timedelta(hours=1 - (value.fold if value else 0))


def test_legacy_freshness_compares_actual_instants_through_repeated_hour():
    tz = _RepeatedHour()
    observed = datetime(2026, 11, 1, 1, 45, tzinfo=tz)
    expiry = datetime(2026, 11, 1, 1, 15, tzinfo=tz, fold=1)
    stored = parse_message_json(json.dumps(LEGACY["object_observation"]))
    observation = ObjectObservation.model_validate(
        {
            **stored.model_dump(),
            "observed_at": observed,
            "emitted_at": observed,
            "valid_until": expiry,
        }
    )
    assert observation.is_fresh(at=datetime(2026, 11, 1, 1, 0, tzinfo=tz, fold=1))
    assert not observation.is_fresh(at=expiry)


def test_legacy_action_deadline_rejects_an_earlier_instant_with_later_wall_time():
    tz = _RepeatedHour()
    sent_at = datetime(2026, 11, 1, 1, 15, tzinfo=tz, fold=1)
    past_deadline = datetime(2026, 11, 1, 1, 45, tzinfo=tz)
    stored = parse_message_json(json.dumps(LEGACY["action_request"]))
    with pytest.raises(ValidationError, match="deadline must follow"):
        ActionRequest.model_validate(
            {
                **stored.model_dump(),
                "emitted_at": sent_at,
                "deadline": past_deadline,
            }
        )


def test_reused_json_scanner_isolates_bad_packets_and_nested_versions(make_message):
    valid = json.dumps(make_message()).encode()
    invalid = [
        (b'{"schema_version":"3.0.0"}', ProtocolErrorCode.UNSUPPORTED_SCHEMA_VERSION),
        (b'{"nested":{"schema_version":"3.0.0"}}', ProtocolErrorCode.MISSING_FIELD),
        (rb'{"list":[{"a":1,"\u0061":2}]}', ProtocolErrorCode.DUPLICATE_KEY),
        (b"\xef\xbb\xbf" + valid, ProtocolErrorCode.MALFORMED_JSON),
        (valid + b"{}", ProtocolErrorCode.MALFORMED_JSON),
    ]
    expected = decode_message(valid)
    for wire, code in invalid:
        with pytest.raises(ProtocolError) as failure:
            decode_message(wire)
        assert failure.value.code is code
        assert decode_message(valid) == expected
