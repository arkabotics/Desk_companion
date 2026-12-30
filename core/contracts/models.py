"""Version 1.0.0 shared payloads. Construction performs runtime validation."""

from datetime import datetime
from math import isfinite
from typing import Annotated, Literal, Self, TypeAlias
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    Field,
    JsonValue,
    StringConstraints,
    field_validator,
    model_validator,
)

from .primitives import (
    Confidence,
    Contract,
    FrameId,
    Name,
    normalize_timestamp,
    require_aware_datetime,
)
from .versions import WireSchemaV1

Text = Annotated[str, StringConstraints(min_length=1, max_length=2048)]
# Keep the v1 timestamp shape and offset behavior for existing fixtures and callers.
Timestamp = Annotated[AwareDatetime, AfterValidator(require_aware_datetime)]


class Source(Contract):
    """Origin and software/model version of evidence, scoped to a session."""

    component: Name
    session_id: UUID
    version: Name
    model_version: Name | None = None


class Position3D(Contract):
    """Right-handed Cartesian position in meters, no implicit transforms.

    frame_id resolves to externally documented origin and axes. Calibration
    identifies the transform provenance. Uncertainty is an isotropic standard
    deviation in meters and is unknown when omitted.
    """

    frame_id: FrameId
    calibration_id: UUID
    units: Literal["m"] = "m"
    x: float
    y: float
    z: float
    uncertainty_m: Annotated[float, Field(ge=0)] | None = None


class TrackReference(Contract):
    """Temporary ID, unique only within a source and acquisition session."""

    source: Name
    session_id: UUID
    track_id: Name


class Message(Contract):
    """Required envelope fields have no generated IDs or clock reads."""

    schema_version: WireSchemaV1
    message_id: UUID
    correlation_id: UUID
    emitted_at: Timestamp
    source: Source


class ObjectObservation(Message):
    """Evidence about an object. Identity association is optional and owned by M07."""

    kind: Literal["object_observation"]
    observed_at: Timestamp
    valid_until: Timestamp
    validity: Literal["valid", "invalid"]
    state: Literal["current", "last_known"]
    track: TrackReference
    object_id: UUID | None = None
    label: Name
    confidence: Confidence
    position: Position3D | None = None

    @model_validator(mode="after")
    def check_times(self) -> Self:
        observed_at = normalize_timestamp(self.observed_at)
        if normalize_timestamp(self.valid_until) <= observed_at:
            raise ValueError("valid_until must follow observed_at")
        if normalize_timestamp(self.emitted_at) < observed_at:
            raise ValueError("emitted_at cannot precede observed_at")
        return self

    def is_fresh(self, *, at: datetime) -> bool:
        """Evaluate [observed_at, valid_until) against an explicit aware clock.

        This checks temporal eligibility only. It grants no action permission.
        """
        at = normalize_timestamp(at)
        return (
            self.validity == "valid"
            and self.state == "current"
            and normalize_timestamp(self.observed_at) <= at < normalize_timestamp(self.valid_until)
        )


class ActionRequest(Message):
    """Proposal for later M12 parameter validation and M13 authorization."""

    kind: Literal["action_request"]
    action_id: UUID
    requested_by: Name
    skill: Name
    mode: Literal["mock", "simulation", "physical"]
    target_object_id: UUID
    parameters: dict[Name, JsonValue]
    preconditions: Annotated[tuple[Text, ...], Field(min_length=1)]
    expected_effect: Text
    deadline: Timestamp

    @field_validator("parameters")
    @classmethod
    def check_finite_parameters(cls, value: dict[str, JsonValue]) -> dict[str, JsonValue]:
        """JsonValue permits nonfinite floats unless checked recursively."""
        pending: list[JsonValue] = list(value.values())
        while pending:
            item = pending.pop()
            if isinstance(item, float) and not isfinite(item):
                raise ValueError("parameters must contain finite JSON numbers")
            if isinstance(item, dict):
                pending.extend(item.values())
            elif isinstance(item, list):
                pending.extend(item)
        return value

    @model_validator(mode="after")
    def check_deadline(self) -> Self:
        if normalize_timestamp(self.deadline) <= normalize_timestamp(self.emitted_at):
            raise ValueError("deadline must follow emitted_at")
        return self


class StructuredError(Contract):
    """Stable machine code with a safe explanation and explicit retry conditions."""

    code: Name
    component: Name
    message: Text
    retryable: bool
    retry_condition: Text | None = None

    @model_validator(mode="after")
    def check_retry(self) -> Self:
        if self.retryable and self.retry_condition is None:
            raise ValueError("retryable errors require retry_condition")
        return self


class ActionResult(Message):
    """One reported lifecycle state, never an implicit state transition."""

    kind: Literal["action_result"]
    action_id: UUID
    attempt_id: UUID
    status: Literal[
        "submitted",
        "acknowledged",
        "running",
        "completed",
        "verified",
        "rejected",
        "failed",
        "cancelled",
        "timed_out",
        "unknown",
    ]
    evidence_ids: tuple[UUID, ...] = ()
    error: StructuredError | None = None

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("evidence_ids must be unique")
        if self.status == "verified" and not self.evidence_ids:
            raise ValueError("verified results require evidence")
        if self.status in {"rejected", "failed", "timed_out", "unknown"} and self.error is None:
            raise ValueError("unsuccessful or unknown outcomes require an error")
        if (
            self.status in {"submitted", "acknowledged", "running", "completed", "verified"}
            and self.error
        ):
            raise ValueError("progress and completion statuses cannot carry an error")
        return self


class ErrorEvent(Message):
    """Correlated component failure independent of any robot action."""

    kind: Literal["error_event"]
    error: StructuredError


ContractMessage: TypeAlias = Annotated[
    ObjectObservation | ActionRequest | ActionResult | ErrorEvent,
    Field(discriminator="kind"),
]
