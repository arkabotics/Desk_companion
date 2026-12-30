"""Exact wire versions, independent of the Python package version."""

from typing import Final, Literal, TypeAlias

WireSchemaV1: TypeAlias = Literal["1.0.0"]
WireSchemaV2: TypeAlias = Literal["2.0.0"]

WIRE_SCHEMA_VERSION_V1: Final[WireSchemaV1] = "1.0.0"
WIRE_SCHEMA_VERSION_V2: Final[WireSchemaV2] = "2.0.0"
