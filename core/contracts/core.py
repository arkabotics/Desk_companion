"""Validated JSON boundary and JSON Schema export."""

import json
from typing import Any

from pydantic import TypeAdapter, ValidationError

from ._wire_json import InvalidWireJson, read_json_header
from .models import ContractMessage

_ADAPTER: TypeAdapter[ContractMessage] = TypeAdapter(ContractMessage)


def parse_message_json(payload: str | bytes) -> ContractMessage:
    """Parse untrusted JSON with strict validation, including nested instances."""
    try:
        read_json_header(payload)
    except InvalidWireJson as error:
        raise ValidationError.from_exception_data(
            "ContractMessage",
            [{"type": "json_invalid", "loc": (), "input": None, "ctx": {"error": str(error)}}],
        ) from None
    return _ADAPTER.validate_json(payload, strict=True)


def message_json_schema() -> dict[str, Any]:
    """Return Draft 2020-12 validation schema for all supported message kinds.

    Cross-field temporal and lifecycle rules also require runtime validation.
    """
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **_ADAPTER.json_schema(mode="validation"),
    }


def main() -> None:
    """Write the current schema to stdout without touching the filesystem."""
    print(json.dumps(message_json_schema(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
