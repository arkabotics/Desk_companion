"""Generated invariant checks with repeatable, local-only inputs."""

import json
from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import TypeAdapter, ValidationError

from core.contracts import (
    BoundingBox2D,
    ProtocolError,
    ProtocolErrorCode,
    RobotActionMessage,
    Timestamp,
    decode_message,
    encode_message,
    validate_message,
)

PROPERTY_SETTINGS = settings(max_examples=64, derandomize=True, deadline=None)
TIMESTAMPS = TypeAdapter(Timestamp)


@PROPERTY_SETTINGS
@given(st.uuids(version=4), st.floats(min_value=0.001, max_value=100, allow_nan=False))
def test_generated_actions_preserve_native_values_through_wire_round_trip(
    make_message, message_id, speed
):
    wire = make_message()
    wire["message_id"] = str(message_id)
    wire["payload"]["invocation"]["parameters"]["speed_m_s"] = speed
    original = decode_message(json.dumps(wire).encode())
    assert isinstance(original, RobotActionMessage)
    assert original.message_id == message_id
    assert original.payload.invocation.parameters.speed_m_s == speed
    assert validate_message(original) == original
    assert decode_message(encode_message(original)) == original


@PROPERTY_SETTINGS
@given(
    st.one_of(
        st.booleans(), st.none(), st.integers().map(str), st.floats(max_value=0, allow_nan=False)
    )
)
def test_generated_bad_speeds_never_become_actions(make_message, speed):
    wire = make_message()
    python_values = decode_message(json.dumps(wire).encode()).model_dump()
    for message in (wire, python_values):
        message["payload"]["invocation"]["parameters"]["speed_m_s"] = speed
    with pytest.raises(ProtocolError) as failure:
        validate_message(python_values)
    assert failure.value.code is ProtocolErrorCode.INVALID_PAYLOAD

    with pytest.raises(ProtocolError) as failure:
        decode_message(json.dumps(wire).encode())
    assert failure.value.code in {
        ProtocolErrorCode.INVALID_PAYLOAD,
        ProtocolErrorCode.MALFORMED_JSON,
    }


@PROPERTY_SETTINGS
@given(
    st.integers(min_value=1, max_value=8192), st.integers(min_value=1, max_value=8192), st.data()
)
def test_generated_image_boxes_can_touch_but_not_cross_the_image_boundary(width, height, data):
    x = data.draw(st.integers(min_value=0, max_value=width - 1))
    y = data.draw(st.integers(min_value=0, max_value=height - 1))
    fitted = BoundingBox2D(
        image_width=width,
        image_height=height,
        x=x,
        y=y,
        width=width - x,
        height=height - y,
    )
    assert BoundingBox2D.model_validate_json(fitted.model_dump_json()) == fitted
    oversized = {**fitted.model_dump(), "width": fitted.width + 0.25}
    with pytest.raises(ValidationError, match="must fit"):
        BoundingBox2D.model_validate_json(json.dumps(oversized))


@PROPERTY_SETTINGS
@given(
    st.datetimes(min_value=datetime(2000, 1, 1), max_value=datetime(2100, 1, 1)),
    st.integers(min_value=-840, max_value=840),
)
def test_utc_normalization_preserves_generated_aware_instants(wall_time, offset_minutes):
    local = wall_time.replace(tzinfo=timezone(timedelta(minutes=offset_minutes)))
    expected = local.astimezone(UTC)
    from_json = TIMESTAMPS.validate_json(json.dumps(local.isoformat()))
    from_python = TIMESTAMPS.validate_python(local)
    assert from_json.tzinfo is UTC and from_python.tzinfo is UTC
    assert from_json == expected == from_python
    assert TIMESTAMPS.validate_json(TIMESTAMPS.dump_json(from_json)) == expected
