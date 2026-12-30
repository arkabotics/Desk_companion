"""Bounded JSON encoding and decoding for the v2 message registry."""

from enum import StrEnum
from typing import Any

from pydantic import TypeAdapter, ValidationError

from ._wire_json import DuplicateJsonKey, InvalidWireJson, read_json_header
from .envelope import ContractMessageV2, _MessageEnvelope
from .primitives import ValidationIssue
from .versions import WIRE_SCHEMA_VERSION_V2

MAX_MESSAGE_BYTES = 64 * 1024
_ADAPTER: TypeAdapter[ContractMessageV2] = TypeAdapter(ContractMessageV2)


class ProtocolErrorCode(StrEnum):
    MALFORMED_JSON = "malformed_json"
    DUPLICATE_KEY = "duplicate_key"
    UNKNOWN_MESSAGE_TYPE = "unknown_message_type"
    UNSUPPORTED_SCHEMA_VERSION = "unsupported_schema_version"
    MISSING_FIELD = "missing_field"
    INVALID_ENVELOPE = "invalid_envelope"
    INVALID_PAYLOAD = "invalid_payload"
    MESSAGE_TOO_LARGE = "message_too_large"


_ERROR_MESSAGES = {
    ProtocolErrorCode.MALFORMED_JSON: "Expected valid UTF-8 JSON",
    ProtocolErrorCode.DUPLICATE_KEY: "JSON objects cannot contain duplicate keys",
    ProtocolErrorCode.UNKNOWN_MESSAGE_TYPE: "Message type is not registered",
    ProtocolErrorCode.UNSUPPORTED_SCHEMA_VERSION: "Schema version is not supported",
    ProtocolErrorCode.MISSING_FIELD: "A required field is missing",
    ProtocolErrorCode.INVALID_ENVELOPE: "Message envelope failed validation",
    ProtocolErrorCode.INVALID_PAYLOAD: "Payload failed validation for this message type",
    ProtocolErrorCode.MESSAGE_TOO_LARGE: f"Message exceeds the {MAX_MESSAGE_BYTES}-byte limit",
}


class ProtocolError(ValueError):
    """Structured protocol failure with a redacted, serializable issue."""

    def __init__(self, code: ProtocolErrorCode, *, field: str | None = None) -> None:
        self.code = code
        self.issue = ValidationIssue(
            code=code.value,
            field_path=() if field is None else (field,),
            message=_ERROR_MESSAGES[code],
        )
        super().__init__(self.issue.message)


def _check_size(data: bytes) -> None:
    if len(data) > MAX_MESSAGE_BYTES:
        raise ProtocolError(ProtocolErrorCode.MESSAGE_TOO_LARGE)


def _check_version(version: object) -> None:
    if not isinstance(version, str) or version != WIRE_SCHEMA_VERSION_V2:
        raise ProtocolError(ProtocolErrorCode.UNSUPPORTED_SCHEMA_VERSION, field="schema_version")


def _check_json(data: bytes) -> None:
    try:
        header = read_json_header(data)
    except DuplicateJsonKey:
        raise ProtocolError(ProtocolErrorCode.DUPLICATE_KEY) from None
    except InvalidWireJson:
        raise ProtocolError(ProtocolErrorCode.MALFORMED_JSON) from None
    if "schema_version" in header:
        _check_version(header["schema_version"])


def _validation_error(error: ValidationError) -> ProtocolError:
    errors = error.errors(include_input=False, include_context=False, include_url=False)
    first = errors[0]
    if first["type"] == "json_invalid":
        return ProtocolError(ProtocolErrorCode.MALFORMED_JSON)
    if not first["loc"]:
        if first["type"] == "union_tag_invalid":
            return ProtocolError(ProtocolErrorCode.UNKNOWN_MESSAGE_TYPE, field="message_type")
        if first["type"] == "union_tag_not_found":
            return ProtocolError(ProtocolErrorCode.MISSING_FIELD, field="message_type")
    for item in errors:
        location = item["loc"]
        if len(location) != 2:
            continue
        segment = location[1]
        if item["type"] == "missing" and isinstance(segment, str):
            if segment in _MessageEnvelope.model_fields:
                return ProtocolError(ProtocolErrorCode.MISSING_FIELD, field=segment)

    # Locations after dispatch begin with a registered union tag. Report only
    # a known top-level field and never copy unknown keys or values.
    first_segment = first["loc"][1] if len(first["loc"]) > 1 else None
    field = (
        first_segment
        if isinstance(first_segment, str) and first_segment in _MessageEnvelope.model_fields
        else None
    )
    code = (
        ProtocolErrorCode.INVALID_PAYLOAD
        if field == "payload"
        else ProtocolErrorCode.INVALID_ENVELOPE
    )
    return ProtocolError(code, field=field)


def validate_message(message: ContractMessageV2 | dict[str, object]) -> ContractMessageV2:
    """Validate an envelope or strict Python values, raising ProtocolError on failure."""
    if isinstance(message, _MessageEnvelope) and hasattr(message, "schema_version"):
        _check_version(message.schema_version)
    elif isinstance(message, dict) and "schema_version" in message:
        _check_version(message["schema_version"])
    try:
        return _ADAPTER.validate_python(message, strict=True)
    except ValidationError as error:
        raise _validation_error(error) from None


def encode_message(message: ContractMessageV2) -> bytes:
    """Validate and encode a v2 envelope as bounded UTF-8 JSON."""
    validated = validate_message(message)
    try:
        data = _ADAPTER.dump_json(validated)
    except ValueError:
        raise ProtocolError(ProtocolErrorCode.INVALID_ENVELOPE) from None
    _check_size(data)
    return data


def decode_message(data: bytes) -> ContractMessageV2:
    """Decode bounded UTF-8 JSON to a registered envelope, with strict validation."""
    if not isinstance(data, bytes):
        raise TypeError("decode_message expects bytes")
    _check_size(data)
    _check_json(data)
    try:
        return _ADAPTER.validate_json(data, strict=True)
    except ValidationError as error:
        raise _validation_error(error) from None


def parse_message_v2_json(payload: str | bytes) -> ContractMessageV2:
    """Validate v2 JSON supplied as text or bytes, using the wire size limit."""
    if isinstance(payload, str) and len(payload) > MAX_MESSAGE_BYTES:
        raise ProtocolError(ProtocolErrorCode.MESSAGE_TOO_LARGE)
    try:
        data = payload.encode("utf-8") if isinstance(payload, str) else payload
    except UnicodeEncodeError:
        raise ProtocolError(ProtocolErrorCode.MALFORMED_JSON) from None
    return decode_message(data)


def message_v2_json_schema() -> dict[str, Any]:
    """Return the Draft 2020-12 schema for all registered v2 message types."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **_ADAPTER.json_schema(mode="validation"),
    }
