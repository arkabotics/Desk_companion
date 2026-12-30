"""Shared value types for contract construction and validation."""

import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    FiniteFloat,
    StringConstraints,
    ValidationInfo,
    WithJsonSchema,
    model_validator,
)

_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.:/-]*$"
_UUID_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
_TIMESTAMP_PATTERN = (
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-5][0-9])$"
)

_UUID_RE = re.compile(_UUID_PATTERN)
_TIMESTAMP_RE = re.compile(_TIMESTAMP_PATTERN)

Name = Annotated[
    str, StringConstraints(strict=True, min_length=1, max_length=128, pattern=_NAME_PATTERN)
]
FrameId = Name
Confidence = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
ImageDimension = Annotated[int, Field(strict=True, gt=0)]
PixelCoordinate = Annotated[FiniteFloat, Field(ge=0)]
PixelExtent = Annotated[FiniteFloat, Field(gt=0)]


def _require_canonical_uuid(value: object, info: ValidationInfo) -> object:
    if info.mode == "json" and (not isinstance(value, str) or _UUID_RE.fullmatch(value) is None):
        raise ValueError("identifier must be a canonical lowercase UUID string")
    return value


def _require_non_nil(value: UUID) -> UUID:
    if value.int == 0:
        raise ValueError("identifier must be non-nil")
    return value


Identifier = Annotated[
    UUID,
    Field(strict=True),
    BeforeValidator(_require_canonical_uuid),
    AfterValidator(_require_non_nil),
    WithJsonSchema(
        {
            "type": "string",
            "format": "uuid",
            "pattern": _UUID_PATTERN,
            "not": {"const": str(UUID(int=0))},
        }
    ),
]


def require_aware_datetime(value: datetime) -> datetime:
    """Return an aware datetime or reject missing timezone information."""
    if value.utcoffset() is None:
        raise ValueError("timezone offset is required")
    return value


def normalize_timestamp(value: datetime) -> datetime:
    """Convert an aware datetime to UTC while preserving the instant."""
    require_aware_datetime(value)
    try:
        return value.astimezone(UTC)
    except OverflowError as error:
        raise ValueError("timestamp is outside the representable UTC range") from error


def _parse_timestamp_input(value: object, info: ValidationInfo) -> object:
    if info.mode != "json":
        return value
    if not isinstance(value, str) or _TIMESTAMP_RE.fullmatch(value) is None:
        raise ValueError("timestamp must include seconds and a timezone, with up to six decimals")
    return datetime.fromisoformat(value)


Timestamp = Annotated[
    AwareDatetime,
    Field(strict=True),
    BeforeValidator(_parse_timestamp_input),
    AfterValidator(normalize_timestamp),
    WithJsonSchema(
        {"type": "string", "format": "date-time", "pattern": _TIMESTAMP_PATTERN},
        mode="validation",
    ),
]


class Contract(BaseModel):
    """Strict, frozen, closed contract with nested instance revalidation.

    Frozen fields do not freeze objects stored inside mutable containers.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
        allow_inf_nan=False,
        revalidate_instances="always",
        validate_default=True,
    )


class ClockDomain(StrEnum):
    UTC = "utc"
    SCENARIO = "scenario"


class EvidenceValidity(StrEnum):
    VALID = "valid"
    INVALID = "invalid"


class EvidenceState(StrEnum):
    CURRENT = "current"
    LAST_KNOWN = "last_known"
    PREDICTED = "predicted"


class ObservationModality(StrEnum):
    VISION = "vision"
    SENSOR = "sensor"
    VIRTUAL = "virtual"


class LocationState(StrEnum):
    LOCATED = "located"
    UNLOCATED = "unlocated"
    REMOVED = "removed"


class IntentChannel(StrEnum):
    VOICE = "voice"
    WEB = "web"
    API = "api"


class ActionMode(StrEnum):
    MOCK = "mock"
    SIMULATION = "simulation"
    PHYSICAL = "physical"


class ActionStatus(StrEnum):
    SUBMITTED = "submitted"
    ACKNOWLEDGED = "acknowledged"
    RUNNING = "running"
    COMPLETED = "completed"
    VERIFIED = "verified"
    REJECTED = "rejected"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"
    UNKNOWN = "unknown"


class HazardSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class HazardState(StrEnum):
    ACTIVE = "active"
    CLEARED = "cleared"
    UNKNOWN = "unknown"


class ClockReference(Contract):
    """Identify a UTC source or the timeline of a deterministic scenario."""

    domain: ClockDomain
    clock_id: Identifier


class EvidenceWindow(Contract):
    """Temporal eligibility of evidence in the enclosing message's clock."""

    observed_at: Timestamp
    valid_until: Timestamp
    validity: EvidenceValidity
    state: EvidenceState

    @model_validator(mode="after")
    def check_window(self) -> Self:
        if self.valid_until <= self.observed_at:
            raise ValueError("valid_until must follow observed_at")
        return self

    def is_fresh(self, *, at: datetime) -> bool:
        """Check freshness after the caller establishes clock comparability."""
        instant = normalize_timestamp(at)
        return (
            self.validity is EvidenceValidity.VALID
            and self.state is EvidenceState.CURRENT
            and self.observed_at <= instant < self.valid_until
        )


class Position2D(Contract):
    """Subpixel image point measured from the top-left edge, x right and y down."""

    units: Literal["px"] = "px"
    image_width: ImageDimension
    image_height: ImageDimension
    x: PixelCoordinate
    y: PixelCoordinate

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        if self.x >= self.image_width or self.y >= self.image_height:
            raise ValueError("image point must be inside the declared image")
        return self


class BoundingBox2D(Contract):
    """Image rectangle with positive extents and an exclusive right/bottom edge."""

    units: Literal["px"] = "px"
    image_width: ImageDimension
    image_height: ImageDimension
    x: PixelCoordinate
    y: PixelCoordinate
    width: PixelExtent
    height: PixelExtent

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        if (
            self.x >= self.image_width
            or self.y >= self.image_height
            or self.x + self.width > self.image_width
            or self.y + self.height > self.image_height
        ):
            raise ValueError("bounding box must fit inside the declared image")
        return self


def _require_nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("text must not be blank")
    return value


IssueText = Annotated[
    str,
    StringConstraints(min_length=1, max_length=2048),
    AfterValidator(_require_nonblank),
]
FieldPathSegment = IssueText | Annotated[int, Field(ge=0)]


class ValidationIssue(Contract):
    """Safe validation feedback. The caller supplies redacted text and paths."""

    code: Name
    field_path: tuple[FieldPathSegment, ...]
    message: IssueText
