"""Mock producers, the real M01 boundary, and a recording mock consumer."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal, TypedDict
from uuid import UUID

from core.contracts import (
    WIRE_SCHEMA_VERSION_V2,
    ActionMode,
    ActionResultMessage,
    ActionResultV2,
    ActionStatus,
    ArtifactReference,
    BoundingBox2D,
    ClockDomain,
    ClockReference,
    ContractMessageV2,
    DetectedObject,
    DetectedObjectMessage,
    EvidenceState,
    EvidenceValidity,
    EvidenceWindow,
    HazardDiagnostic,
    HazardEvent,
    HazardEventMessage,
    HazardSeverity,
    HazardState,
    IntentChannel,
    LocationState,
    MessageType,
    ObjectReference,
    ObjectResultData,
    Observation,
    ObservationMessage,
    ObservationModality,
    PickInvocation,
    PickParameters,
    PlaceInvocation,
    PlaceParameters,
    Position3D,
    ProtocolError,
    RestoreCheckpointArguments,
    RobotAction,
    RobotActionMessage,
    SkillInvocation,
    Source,
    TrackedObject,
    TrackedObjectMessage,
    TrackReference,
    UserIntent,
    UserIntentMessage,
    ValidationIssue,
    WorldObject,
    WorldObjectMessage,
    decode_message,
    encode_message,
)

_CAPTURE = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
_SESSION = UUID(int=10)
_CORRELATION = UUID(int=11)
_CLOCK = ClockReference(domain=ClockDomain.SCENARIO, clock_id=UUID(int=12))
_OBJECT = UUID(int=13)
_OBSERVATION = UUID(int=14)
_DETECTION = UUID(int=15)
_INTENT = UUID(int=16)
_CALIBRATION = UUID(int=17)
_PLACE_ACTION = UUID(int=202)


class _Metadata(TypedDict):
    schema_version: Literal["2.0.0"]
    message_id: UUID
    source: Source
    timestamp: datetime
    clock: ClockReference
    correlation_id: UUID
    causation_id: UUID | None


def _at(second: int) -> datetime:
    return _CAPTURE + timedelta(seconds=second)


def _source(component: str) -> Source:
    return Source(component=f"mock.{component}", session_id=_SESSION, version="fixture-1")


def _metadata(second: int, component: str) -> _Metadata:
    return _Metadata(
        schema_version=WIRE_SCHEMA_VERSION_V2,
        message_id=UUID(int=100 + second),
        source=_source(component),
        timestamp=_at(second),
        clock=_CLOCK,
        correlation_id=_CORRELATION,
        causation_id=UUID(int=99 + second) if second else None,
    )


def _evidence(second: int = 0) -> EvidenceWindow:
    return EvidenceWindow(
        observed_at=_at(second),
        valid_until=_at(30),
        validity=EvidenceValidity.VALID,
        state=EvidenceState.CURRENT,
    )


def _action(invocation: SkillInvocation, *, action_id: UUID, key: UUID, effect: str) -> RobotAction:
    return RobotAction(
        action_id=action_id,
        intent_id=_INTENT,
        idempotency_key=key,
        invocation=invocation,
        mode=ActionMode.MOCK,
        target_object_ids=(_OBJECT,),
        world_revision=1,
        evidence_ids=(_OBSERVATION,),
        preconditions=("Use the scripted STM32 fixture only.",),
        expected_effect=effect,
        deadline=_at(20),
    )


@dataclass(frozen=True)
class InjectedFault:
    """Describe the exact fixture edit separately from the codec's error path."""

    field_path: tuple[str, ...]
    explanation: str
    replacement: str | float | None = None


@dataclass(frozen=True)
class Packet:
    title: str
    wire: bytes
    fault: InjectedFault | None = None


@dataclass(frozen=True)
class Receipt:
    packet: Packet
    issue: ValidationIssue | None = None


@dataclass
class MockConsumer:
    """Records delivered contracts without interpreting their commands."""

    received: list[ContractMessageV2] = field(default_factory=list)

    def receive(self, message: ContractMessageV2) -> None:
        self.received.append(message)


def _valid_packets() -> tuple[Packet, ...]:
    camera = ObservationMessage(
        **_metadata(0, "camera"),
        message_type=MessageType.OBSERVATION,
        payload=Observation(
            observation_id=_OBSERVATION,
            sensor_id="demo.camera.front",
            sensor_type="virtual_camera",
            source=_source("camera"),
            modality=ObservationModality.VIRTUAL,
            evidence=_evidence(),
            frame_id="demo.camera.optical",
            artifact=ArtifactReference(artifact_id=UUID(int=18), media_type="image/png"),
        ),
    )
    box = BoundingBox2D(image_width=640, image_height=480, x=120, y=190, width=112, height=52)
    detected = DetectedObjectMessage(
        **_metadata(1, "detector"),
        message_type=MessageType.DETECTED_OBJECT,
        payload=DetectedObject(
            detection_id=_DETECTION,
            observation_id=_OBSERVATION,
            label="stm32_board",
            confidence=0.96,
            evidence=_evidence(),
            bbox=box,
        ),
    )
    track = TrackReference(source="demo.camera.front", session_id=_SESSION, track_id="T04")
    tracked = TrackedObjectMessage(
        **_metadata(2, "tracker"),
        message_type=MessageType.TRACKED_OBJECT,
        payload=TrackedObject(
            track=track,
            evidence=_evidence(),
            bbox=box,
            detection_ids=(_DETECTION,),
            association_confidence=0.91,
        ),
    )
    bench = Position3D(frame_id="demo.bench", calibration_id=_CALIBRATION, x=0.22, y=0.14, z=0)
    tray = Position3D(frame_id="demo.bench", calibration_id=_CALIBRATION, x=0.40, y=0.26, z=0.02)
    world = WorldObjectMessage(
        **_metadata(3, "world_model"),
        message_type=MessageType.WORLD_OBJECT,
        payload=WorldObject(
            object_id=_OBJECT,
            revision=1,
            class_id="stm32_board",
            label="STM32 board",
            observation_ids=(_OBSERVATION,),
            evidence=_evidence(),
            updated_at=_at(3),
            location_state=LocationState.LOCATED,
            protected=False,
            position=bench,
            track=track,
        ),
    )
    intent = UserIntentMessage(
        **_metadata(4, "user_input"),
        message_type=MessageType.USER_INTENT,
        payload=UserIntent(
            intent_id=_INTENT,
            request_id=_CORRELATION,
            requester_id="demo.operator",
            channel=IntentChannel.WEB,
            intent="restore_checkpoint",
            object_refs=(ObjectReference(object_id=_OBJECT, description="STM32 board"),),
            arguments=RestoreCheckpointArguments(checkpoint_id=UUID(int=19)),
            clarification_required=False,
            context_revision=1,
        ),
    )
    pick = RobotActionMessage(
        **_metadata(5, "scripted_actions"),
        message_type=MessageType.ROBOT_ACTION,
        payload=_action(
            PickInvocation(
                skill="pick", skill_version="fixture-1", parameters=PickParameters(speed_m_s=0.05)
            ),
            action_id=UUID(int=201),
            key=UUID(int=211),
            effect="Fixture board held after the mock pick.",
        ),
    )
    place = RobotActionMessage(
        **_metadata(6, "scripted_actions"),
        message_type=MessageType.ROBOT_ACTION,
        payload=_action(
            PlaceInvocation(
                skill="place",
                skill_version="fixture-1",
                parameters=PlaceParameters(speed_m_s=0.05, position=tray),
            ),
            action_id=_PLACE_ACTION,
            key=UUID(int=212),
            effect="Fixture board at its saved tray position.",
        ),
    )
    result = ActionResultMessage(
        **_metadata(7, "result_fixture"),
        message_type=MessageType.ACTION_RESULT,
        payload=ActionResultV2(
            action_id=_PLACE_ACTION,
            attempt_id=UUID(int=221),
            status=ActionStatus.COMPLETED,
            completed_at=_at(7),
            result_data=ObjectResultData(object_id=_OBJECT, position=tray),
        ),
    )
    hazard = HazardEventMessage(
        **_metadata(8, "hazard_fixture"),
        message_type=MessageType.HAZARD_EVENT,
        payload=HazardEvent(
            hazard_id=UUID(int=231),
            revision=1,
            category="zone_occupied",
            severity=HazardSeverity.WARNING,
            state=HazardState.ACTIVE,
            evidence=_evidence(8),
            observation_ids=(_OBSERVATION,),
            affected_object_ids=(_OBJECT,),
            affected_action_ids=(_PLACE_ACTION,),
            zone_ids=("demo.tray_edge",),
            summary="Synthetic occupancy alert at the tray edge.",
            diagnostic=HazardDiagnostic(
                code="demo.zone.occupied",
                component="mock.hazard_fixture",
                detail="The fixture emits this alert on cue.",
            ),
        ),
    )
    records: tuple[tuple[str, ContractMessageV2], ...] = (
        ("Simulated camera capture", camera),
        ("STM32 board detected", detected),
        ("Board associated with track T04", tracked),
        ("Persistent STM32 board record", world),
        ("Request move to saved tray", intent),
        ("Scripted pick request", pick),
        ("Scripted place request", place),
        ("Simulated place completion", result),
        ("Synthetic tray-edge hazard", hazard),
    )
    return tuple(Packet(title, encode_message(message)) for title, message in records)


def _inject(title: str, packet: Packet, second: int, fault: InjectedFault) -> Packet:
    values = json.loads(packet.wire)
    values.update(
        message_id=str(UUID(int=100 + second)),
        timestamp=_at(second).isoformat().replace("+00:00", "Z"),
        causation_id=values["message_id"],
        source=_source("fault_injector").model_dump(mode="json"),
    )
    owner = values
    for key in fault.field_path[:-1]:
        owner = owner[key]
    field_name = fault.field_path[-1]
    if fault.replacement is None:
        del owner[field_name]
    else:
        owner[field_name] = fault.replacement
    return Packet(title, json.dumps(values, separators=(",", ":")).encode("utf-8"), fault)


def produce_packets() -> tuple[Packet, ...]:
    """Encode valid mock records and inject four malformed variants on the wire."""
    accepted = _valid_packets()
    detection = accepted[1]
    place = accepted[6]
    return (
        *accepted,
        _inject(
            "Invalid detection confidence",
            detection,
            9,
            InjectedFault(
                ("payload", "confidence"),
                "Detection confidence must be between 0 and 1.",
                1.25,
            ),
        ),
        _inject(
            "Missing coordinate frame",
            place,
            10,
            InjectedFault(
                ("payload", "invocation", "parameters", "position", "frame_id"),
                "A place destination requires a coordinate frame.",
            ),
        ),
        _inject(
            "Unsupported action type",
            place,
            11,
            InjectedFault(
                ("payload", "invocation", "skill"),
                "The action skill must be pick or place.",
                "push",
            ),
        ),
        _inject(
            "Unsupported schema version",
            place,
            12,
            InjectedFault(
                ("schema_version",),
                "This decoder accepts wire schema 2.0.0.",
                "3.0.0",
            ),
        ),
    )


def run_demo(consumer: MockConsumer) -> tuple[Receipt, ...]:
    """Deliver decoded contracts only. Keep rejections for the report."""
    receipts = []
    for packet in produce_packets():
        try:
            message = decode_message(packet.wire)
        except ProtocolError as error:
            receipts.append(Receipt(packet, error.issue))
        else:
            consumer.receive(message)
            receipts.append(Receipt(packet))
    return tuple(receipts)
