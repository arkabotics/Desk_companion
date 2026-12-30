"""Primary domain payloads for M01's v2 design."""

from typing import Annotated, Literal, Self, TypeAlias

from pydantic import Field, FiniteFloat, model_validator

from .models import Position3D, Source, StructuredError, TrackReference
from .primitives import (
    ActionMode,
    ActionStatus,
    BoundingBox2D,
    Confidence,
    Contract,
    EvidenceState,
    EvidenceValidity,
    EvidenceWindow,
    FrameId,
    HazardSeverity,
    HazardState,
    Identifier,
    IntentChannel,
    IssueText,
    LocationState,
    Name,
    ObservationModality,
    Timestamp,
)

PositiveRevision = Annotated[int, Field(gt=0)]
PositiveSpeed = Annotated[FiniteFloat, Field(gt=0)]
RequiredIds = Annotated[tuple[Identifier, ...], Field(min_length=1)]


def _require_unique(values: tuple[object, ...], field: str) -> None:
    if len(set(values)) != len(values):
        raise ValueError(f"{field} must contain unique values")


class ArtifactReference(Contract):
    """Opaque reference to sensor data managed by a consumer."""

    artifact_id: Identifier
    media_type: Name


class ScalarMeasurement(Contract):
    """Finite sensor reading in the canonical unit for its quantity."""

    quantity: Literal["temperature", "force", "voltage", "distance"]
    value: FiniteFloat
    unit: Literal["K", "N", "V", "m"]

    @model_validator(mode="after")
    def check_unit(self) -> Self:
        units = {"temperature": "K", "force": "N", "voltage": "V", "distance": "m"}
        if self.unit != units[self.quantity]:
            raise ValueError(f"{self.quantity} measurements require unit {units[self.quantity]}")
        return self


class Observation(Contract):
    """A sensor or scenario sample with original capture time in its evidence window."""

    observation_id: Identifier
    sensor_id: Name
    sensor_type: Name
    source: Source
    modality: ObservationModality
    evidence: EvidenceWindow
    frame_id: FrameId | None = None
    artifact: ArtifactReference | None = None
    measurements: tuple[ScalarMeasurement, ...] = ()

    @model_validator(mode="after")
    def check_sample(self) -> Self:
        if self.artifact is None and not self.measurements:
            raise ValueError("an observation requires an artifact or measurements")
        if self.evidence.state is EvidenceState.PREDICTED:
            raise ValueError("sensor observations cannot be predicted")
        return self


class DetectedObject(Contract):
    """A classification and geometry hypothesis for one observation."""

    detection_id: Identifier
    observation_id: Identifier
    label: Name
    confidence: Confidence
    evidence: EvidenceWindow
    bbox: BoundingBox2D | None = None
    position: Position3D | None = None

    @model_validator(mode="after")
    def check_detection(self) -> Self:
        if self.bbox is None and self.position is None:
            raise ValueError("a detection requires a bounding box or position")
        if self.evidence.state is EvidenceState.PREDICTED:
            raise ValueError("a detection cannot be predicted evidence")
        return self


class TrackedObject(Contract):
    """Temporary association scoped to an acquisition source and session."""

    track: TrackReference
    evidence: EvidenceWindow
    detection_ids: tuple[Identifier, ...] = ()
    association_confidence: Confidence | None = None
    bbox: BoundingBox2D | None = None
    position: Position3D | None = None

    @model_validator(mode="after")
    def check_track(self) -> Self:
        _require_unique(self.detection_ids, "detection_ids")
        if self.bbox is None and self.position is None:
            raise ValueError("a track requires a bounding box or position")
        return self


class WorldObject(Contract):
    """Revisioned state of a persistent object, with an optional track association."""

    object_id: Identifier
    revision: PositiveRevision
    class_id: Name
    label: IssueText
    observation_ids: RequiredIds
    evidence: EvidenceWindow
    updated_at: Timestamp
    location_state: LocationState
    protected: bool
    position: Position3D | None = None
    track: TrackReference | None = None
    identity_confidence: Confidence | None = None

    @model_validator(mode="after")
    def check_state(self) -> Self:
        _require_unique(self.observation_ids, "observation_ids")
        if (self.location_state is LocationState.LOCATED) != (self.position is not None):
            raise ValueError("only located objects must have a position")
        if self.evidence.state is EvidenceState.PREDICTED:
            raise ValueError("world objects cannot use predicted evidence")
        if self.updated_at < self.evidence.observed_at:
            raise ValueError("updated_at cannot precede the underlying observation")
        return self


class ObjectReference(Contract):
    """A user reference whose persistent identity may need clarification."""

    description: IssueText
    object_id: Identifier | None = None


class LocateObjectArguments(Contract):
    """Optional workspace scope for an object lookup."""

    workspace_id: Identifier | None = None


class RestoreCheckpointArguments(Contract):
    """Request to restore a specified checkpoint."""

    checkpoint_id: Identifier


class UserIntent(Contract):
    """Structurally validated request with a claimed requester and no permissions."""

    intent_id: Identifier
    request_id: Identifier
    requester_id: Name
    channel: IntentChannel
    intent: Literal["locate_object", "restore_checkpoint"]
    object_refs: tuple[ObjectReference, ...]
    arguments: LocateObjectArguments | RestoreCheckpointArguments
    clarification_required: bool
    confidence: Confidence | None = None
    context_revision: PositiveRevision | None = None

    @model_validator(mode="after")
    def check_intent(self) -> Self:
        if (self.intent == "locate_object") != isinstance(self.arguments, LocateObjectArguments):
            raise ValueError("arguments must match the requested intent")
        if not self.clarification_required and any(
            ref.object_id is None for ref in self.object_refs
        ):
            raise ValueError("unresolved object references require clarification")
        return self


class PickParameters(Contract):
    """Parameters for picking a target object."""

    speed_m_s: PositiveSpeed


class PlaceParameters(Contract):
    """Parameters for placing a target at a position in a calibrated frame."""

    speed_m_s: PositiveSpeed
    position: Position3D


class PickInvocation(Contract):
    skill: Literal["pick"]
    skill_version: Name
    parameters: PickParameters


class PlaceInvocation(Contract):
    skill: Literal["place"]
    skill_version: Name
    parameters: PlaceParameters


SkillInvocation: TypeAlias = Annotated[
    PickInvocation | PlaceInvocation, Field(discriminator="skill")
]


class RobotAction(Contract):
    """A proposed operation for domain validation and execution authorization."""

    action_id: Identifier
    intent_id: Identifier
    idempotency_key: Identifier
    invocation: SkillInvocation
    mode: ActionMode
    target_object_ids: RequiredIds
    world_revision: PositiveRevision
    evidence_ids: RequiredIds
    preconditions: Annotated[tuple[IssueText, ...], Field(min_length=1)]
    expected_effect: IssueText
    deadline: Timestamp

    @model_validator(mode="after")
    def check_references(self) -> Self:
        _require_unique(self.target_object_ids, "target_object_ids")
        _require_unique(self.evidence_ids, "evidence_ids")
        return self


class ObjectResultData(Contract):
    """Reported effect on an object, with a position when available."""

    object_id: Identifier
    position: Position3D | None = None


class ActionResultV2(Contract):
    """Attempt-specific status, including the distinction between completion and verification."""

    action_id: Identifier
    attempt_id: Identifier
    status: ActionStatus
    evidence_ids: tuple[Identifier, ...] = ()
    completed_at: Timestamp | None = None
    error: StructuredError | None = None
    result_data: ObjectResultData | None = None

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        _require_unique(self.evidence_ids, "evidence_ids")
        completed = self.status in {ActionStatus.COMPLETED, ActionStatus.VERIFIED}
        if completed != (self.completed_at is not None):
            raise ValueError("completed_at is required for completed or verified results only")
        if self.status is ActionStatus.VERIFIED and not self.evidence_ids:
            raise ValueError("verified results require evidence")
        if (
            self.status
            in {
                ActionStatus.REJECTED,
                ActionStatus.FAILED,
                ActionStatus.TIMED_OUT,
                ActionStatus.UNKNOWN,
            }
            and self.error is None
        ):
            raise ValueError("unsuccessful or unknown outcomes require an error")
        if self.error is not None and (
            completed
            or self.status
            in {ActionStatus.SUBMITTED, ActionStatus.ACKNOWLEDGED, ActionStatus.RUNNING}
        ):
            raise ValueError("progress and completion statuses cannot carry an error")
        return self


class HazardDiagnostic(Contract):
    """Structured diagnostic from the reporting component."""

    code: Name
    component: Name
    detail: IssueText


class HazardEvent(Contract):
    """Hazard report whose evidence remains distinct from safety clearance."""

    hazard_id: Identifier
    revision: PositiveRevision
    category: Name
    severity: HazardSeverity
    state: HazardState
    evidence: EvidenceWindow
    observation_ids: RequiredIds
    affected_object_ids: tuple[Identifier, ...]
    affected_action_ids: tuple[Identifier, ...] = ()
    zone_ids: tuple[Name, ...]
    confidence: Confidence | None = None
    summary: IssueText
    diagnostic: HazardDiagnostic

    @model_validator(mode="after")
    def check_hazard(self) -> Self:
        _require_unique(self.observation_ids, "observation_ids")
        _require_unique(self.affected_object_ids, "affected_object_ids")
        _require_unique(self.affected_action_ids, "affected_action_ids")
        _require_unique(self.zone_ids, "zone_ids")
        if self.state is HazardState.CLEARED and (
            self.evidence.validity is not EvidenceValidity.VALID
            or self.evidence.state is not EvidenceState.CURRENT
        ):
            raise ValueError("a cleared hazard requires current, valid evidence")
        return self
