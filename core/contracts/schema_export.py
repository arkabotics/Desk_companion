"""Generate and check the checked-in JSON Schema artifacts from Pydantic."""

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from .core import message_json_schema
from .domain import (
    ArtifactReference,
    HazardDiagnostic,
    LocateObjectArguments,
    ObjectReference,
    ObjectResultData,
    PickInvocation,
    PickParameters,
    PlaceInvocation,
    PlaceParameters,
    RestoreCheckpointArguments,
    ScalarMeasurement,
    SkillInvocation,
)
from .envelope import CONTRACT_REGISTRY
from .models import (
    ActionRequest,
    ActionResult,
    ErrorEvent,
    ObjectObservation,
    Position3D,
    Source,
    StructuredError,
    TrackReference,
)
from .primitives import (
    BoundingBox2D,
    ClockReference,
    Contract,
    EvidenceWindow,
    Position2D,
    ValidationIssue,
)
from .serialization import message_v2_json_schema
from .versions import WIRE_SCHEMA_VERSION_V1, WIRE_SCHEMA_VERSION_V2

_SCHEMA_DRAFT = "https://json-schema.org/draft/2020-12/schema"
_SCHEMA_BASE = "https://github.com/arkabotics/Desk_companion/schemas"
DEFAULT_SCHEMA_DIR = Path("core/contracts/schemas")
_SUFFIX = ".schema.json"

_V1_MODELS: Mapping[str, type[Contract]] = {
    "action_request": ActionRequest,
    "action_result": ActionResult,
    "error_event": ErrorEvent,
    "object_observation": ObjectObservation,
}
_SHARED_MODELS: Mapping[str, type[Contract]] = {
    "artifact_reference": ArtifactReference,
    "bounding_box_2d": BoundingBox2D,
    "clock_reference": ClockReference,
    "evidence_window": EvidenceWindow,
    "hazard_diagnostic": HazardDiagnostic,
    "locate_object_arguments": LocateObjectArguments,
    "object_reference": ObjectReference,
    "object_result_data": ObjectResultData,
    "pick_invocation": PickInvocation,
    "pick_parameters": PickParameters,
    "place_invocation": PlaceInvocation,
    "place_parameters": PlaceParameters,
    "position_2d": Position2D,
    "position_3d": Position3D,
    "restore_checkpoint_arguments": RestoreCheckpointArguments,
    "scalar_measurement": ScalarMeasurement,
    "source": Source,
    "structured_error": StructuredError,
    "track_reference": TrackReference,
    "validation_issue": ValidationIssue,
}


def _schema_bytes(
    schema: dict[str, Any], *, version: str, path: Path, title: str | None = None
) -> bytes:
    document = {
        **schema,
        "$schema": _SCHEMA_DRAFT,
        "$id": f"{_SCHEMA_BASE}/{version}/{path.as_posix()}",
        "$comment": f"Generated from Desk Companion Pydantic models for wire schema {version}.",
    }
    if title is not None:
        document["title"] = title
        document["description"] = f"Complete Desk Companion message schema for version {version}."
    return (json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def generate_schemas() -> dict[Path, bytes]:
    """Return all relative artifact paths and canonical UTF-8 JSON bytes."""
    artifacts: dict[Path, bytes] = {}
    for version, directory, schema in (
        (WIRE_SCHEMA_VERSION_V1, Path("v1"), message_json_schema()),
        (WIRE_SCHEMA_VERSION_V2, Path("v2"), message_v2_json_schema()),
    ):
        path = Path(f"message{_SUFFIX}")
        artifacts[directory / path] = _schema_bytes(
            schema, version=version, path=path, title=f"Desk Companion wire message {version}"
        )

    for name, model in _V1_MODELS.items():
        path = Path(f"{name}{_SUFFIX}")
        artifacts[Path("v1") / path] = _schema_bytes(
            model.model_json_schema(mode="validation"), version=WIRE_SCHEMA_VERSION_V1, path=path
        )

    for message_type, envelope in CONTRACT_REGISTRY.items():
        path = Path(f"{message_type.value}{_SUFFIX}")
        payload = envelope.model_fields["payload"].annotation
        assert isinstance(payload, type) and issubclass(payload, Contract)
        artifacts[Path("v2") / path] = _schema_bytes(
            payload.model_json_schema(mode="validation"), version=WIRE_SCHEMA_VERSION_V2, path=path
        )

    for name, model in _SHARED_MODELS.items():
        path = Path("types") / f"{name}{_SUFFIX}"
        artifacts[Path("v2") / path] = _schema_bytes(
            model.model_json_schema(mode="validation"), version=WIRE_SCHEMA_VERSION_V2, path=path
        )

    path = Path("types") / f"skill_invocation{_SUFFIX}"
    artifacts[Path("v2") / path] = _schema_bytes(
        TypeAdapter(SkillInvocation).json_schema(mode="validation"),
        version=WIRE_SCHEMA_VERSION_V2,
        path=path,
    )
    return dict(sorted(artifacts.items(), key=lambda item: item[0].as_posix()))


def find_schema_drift(root: Path, expected: Mapping[Path, bytes]) -> tuple[str, ...]:
    """Report missing, changed and unexpected schema files without writing."""
    issues = []
    for path, data in expected.items():
        destination = root / path
        if not destination.is_file():
            issues.append(f"missing {path.as_posix()}")
        elif destination.read_bytes() != data:
            issues.append(f"stale {path.as_posix()}")
    for destination in sorted(root.rglob(f"*{_SUFFIX}")):
        path = destination.relative_to(root)
        if destination.is_file() and path not in expected:
            issues.append(f"unexpected {path.as_posix()}")
    return tuple(issues)


def main() -> int:
    """Write artifacts or check them, using the repository root by default."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_SCHEMA_DIR)
    parser.add_argument("--check", action="store_true", help="report drift without writing files")
    args = parser.parse_args()
    root: Path = args.output_dir
    artifacts = generate_schemas()
    if args.check:
        issues = find_schema_drift(root, artifacts)
        for issue in issues:
            print(issue)
        if issues:
            return 1
        print(f"Verified {len(artifacts)} schemas in {root}")
        return 0

    for path, data in artifacts.items():
        destination = root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.is_file() or destination.read_bytes() != data:
            destination.write_bytes(data)
    print(f"Exported {len(artifacts)} schemas to {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
