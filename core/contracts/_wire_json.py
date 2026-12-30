"""Syntax and duplicate-key checks shared by the v1 and v2 JSON boundaries."""

import json
from typing import NoReturn


class InvalidWireJson(ValueError):
    """The input is not valid UTF-8 JSON within the parser's limits."""


class DuplicateJsonKey(InvalidWireJson):
    """An object would have ambiguous values at a JSON boundary."""


def _read_object_version(pairs: list[tuple[str, object]]) -> dict[str, object]:
    # Keys are already unescaped here. A collision shortens the object.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise DuplicateJsonKey("JSON objects cannot contain duplicate keys")
    if "schema_version" in fields:
        return {"schema_version": fields["schema_version"]}
    return {}


def _discard_number(_value: str) -> None:
    """Leave numeric conversion and range checks to typed validation."""


def _reject_constant(_value: str) -> NoReturn:
    raise InvalidWireJson("JSON cannot contain nonstandard numeric constants")


# Reuse the scanner configuration. No per-message state lives in the hooks.
_HEADER_DECODER = json.JSONDecoder(
    object_pairs_hook=_read_object_version,
    parse_int=_discard_number,
    parse_float=_discard_number,
    parse_constant=_reject_constant,
)


def read_json_header(data: str | bytes) -> dict[str, object]:
    """Check JSON and keep only the top-level version for version-first dispatch."""
    try:
        if isinstance(data, bytes | bytearray):
            data = data.decode("utf-8")
        elif not isinstance(data, str):
            raise InvalidWireJson("JSON input must be text or bytes")
        header = _HEADER_DECODER.decode(data)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise InvalidWireJson("Expected valid UTF-8 JSON") from None
    return header if isinstance(header, dict) else {}
