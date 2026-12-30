"""Typed v2 messages and the explicit registry of supported payloads."""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Generic, Literal, TypeAlias, TypeVar, get_args

from pydantic import Field, ValidationInfo, field_validator

from .domain import (
    ActionResultV2,
    DetectedObject,
    HazardEvent,
    Observation,
    RobotAction,
    TrackedObject,
    UserIntent,
    WorldObject,
)
from .models import Source
from .primitives import ClockReference, Contract, Identifier, Timestamp
from .versions import WireSchemaV2


class MessageType(StrEnum):
    OBSERVATION = "observation"
    DETECTED_OBJECT = "detected_object"
    TRACKED_OBJECT = "tracked_object"
    WORLD_OBJECT = "world_object"
    USER_INTENT = "user_intent"
    ROBOT_ACTION = "robot_action"
    ACTION_RESULT = "action_result"
    HAZARD_EVENT = "hazard_event"


Payload = TypeVar("Payload", bound=Contract)


class _MessageEnvelope(Contract, Generic[Payload]):
    """Common v2 metadata. Construct a concrete variant for each payload."""

    schema_version: WireSchemaV2
    message_id: Identifier
    message_type: MessageType
    source: Source
    timestamp: Timestamp
    clock: ClockReference
    correlation_id: Identifier | None = None
    causation_id: Identifier | None = None
    payload: Payload

    @field_validator("payload")
    @classmethod
    def check_payload_time(cls, payload: Payload, info: ValidationInfo) -> Payload:
        """Check event times relative to publication in the envelope clock."""
        timestamp = info.data.get("timestamp")
        if timestamp is None:
            return payload
        if isinstance(
            payload, Observation | DetectedObject | TrackedObject | WorldObject | HazardEvent
        ):
            if payload.evidence.observed_at > timestamp:
                raise ValueError("observed_at cannot follow the message timestamp")
        if isinstance(payload, WorldObject) and payload.updated_at > timestamp:
            raise ValueError("updated_at cannot follow the message timestamp")
        if isinstance(payload, ActionResultV2) and (
            payload.completed_at is not None and payload.completed_at > timestamp
        ):
            raise ValueError("completed_at cannot follow the message timestamp")
        if isinstance(payload, RobotAction) and payload.deadline <= timestamp:
            raise ValueError("deadline must follow the message timestamp")
        return payload


class ObservationMessage(_MessageEnvelope[Observation]):
    message_type: Literal[MessageType.OBSERVATION]


class DetectedObjectMessage(_MessageEnvelope[DetectedObject]):
    message_type: Literal[MessageType.DETECTED_OBJECT]


class TrackedObjectMessage(_MessageEnvelope[TrackedObject]):
    message_type: Literal[MessageType.TRACKED_OBJECT]


class WorldObjectMessage(_MessageEnvelope[WorldObject]):
    message_type: Literal[MessageType.WORLD_OBJECT]


class UserIntentMessage(_MessageEnvelope[UserIntent]):
    message_type: Literal[MessageType.USER_INTENT]


class RobotActionMessage(_MessageEnvelope[RobotAction]):
    message_type: Literal[MessageType.ROBOT_ACTION]


class ActionResultMessage(_MessageEnvelope[ActionResultV2]):
    message_type: Literal[MessageType.ACTION_RESULT]


class HazardEventMessage(_MessageEnvelope[HazardEvent]):
    message_type: Literal[MessageType.HAZARD_EVENT]


# This closed list is the registry's source of truth and drives strict dispatch.
_EnvelopeVariants: TypeAlias = (
    ObservationMessage
    | DetectedObjectMessage
    | TrackedObjectMessage
    | WorldObjectMessage
    | UserIntentMessage
    | RobotActionMessage
    | ActionResultMessage
    | HazardEventMessage
)
ContractMessageV2: TypeAlias = Annotated[_EnvelopeVariants, Field(discriminator="message_type")]

CONTRACT_REGISTRY: Mapping[MessageType, type[_EnvelopeVariants]] = MappingProxyType(
    {
        get_args(variant.model_fields["message_type"].annotation)[0]: variant
        for variant in get_args(_EnvelopeVariants)
    }
)
