"""Representative primary payloads and boundary regressions for M01.3."""

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from core.contracts import (
    ActionMode,
    ActionResult,
    ActionResultV2,
    ActionStatus,
    DetectedObject,
    HazardEvent,
    Observation,
    PickInvocation,
    PlaceInvocation,
    RestoreCheckpointArguments,
    RobotAction,
    TrackedObject,
    UserIntent,
    WorldObject,
)

FIXTURES = Path(__file__).with_name("fixtures")
VALID = json.loads((FIXTURES / "domain_valid.json").read_text(encoding="utf-8"))
INVALID = json.loads((FIXTURES / "domain_invalid.json").read_text(encoding="utf-8"))
MODELS = {
    "observation": Observation,
    "detected_object": DetectedObject,
    "tracked_object": TrackedObject,
    "world_object": WorldObject,
    "user_intent": UserIntent,
    "robot_action": RobotAction,
    "action_result": ActionResultV2,
    "hazard_event": HazardEvent,
}
EXPECTED_ERRORS = {
    "observation": "requires an artifact or measurements",
    "detected_object": "must fit inside the declared image",
    "tracked_object": "detection_ids must contain unique values",
    "world_object": "only located objects must have a position",
    "user_intent": "unresolved object references require clarification",
    "robot_action": "valid number",
    "action_result": "verified results require evidence",
    "hazard_event": "a cleared hazard requires current, valid evidence",
}


@pytest.mark.parametrize("family", MODELS)
def test_payload_round_trip_and_schema(family):
    model = MODELS[family]
    payload = VALID[family]
    message = model.model_validate_json(json.dumps(payload))
    assert model.model_validate_json(message.model_dump_json()) == message
    assert model.model_validate(message.model_dump()) == message
    assert message.model_dump(mode="json", exclude_unset=True) == payload

    schema = model.model_json_schema()
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    validator.validate(payload)
    validator.validate(message.model_dump(mode="json"))


@pytest.mark.parametrize("family", MODELS)
def test_invalid_examples_hit_intended_validation(family):
    with pytest.raises(ValidationError, match=EXPECTED_ERRORS[family]):
        MODELS[family].model_validate_json(json.dumps(INVALID[family]))


def test_reacquisition_changes_track_reference_without_changing_world_identity():
    detected = DetectedObject.model_validate_json(json.dumps(VALID["detected_object"]))
    existing = TrackedObject.model_validate_json(json.dumps(VALID["tracked_object"]))
    before = WorldObject.model_validate_json(json.dumps(VALID["world_object"]))
    assert existing.detection_ids == (detected.detection_id,)
    assert before.track == existing.track

    second_detection = DetectedObject.model_validate(
        {
            **detected.model_dump(),
            "detection_id": UUID(int=24),
            "observation_id": UUID(int=25),
        }
    )
    continuing_track = TrackedObject.model_validate(
        {
            **existing.model_dump(),
            "detection_ids": (detected.detection_id, second_detection.detection_id),
        }
    )
    assert continuing_track.track == existing.track
    assert second_detection.detection_id != detected.detection_id

    reacquired = TrackedObject.model_validate(
        {
            **existing.model_dump(),
            "track": {**existing.track.model_dump(), "session_id": UUID(int=26), "track_id": "T19"},
            "detection_ids": (second_detection.detection_id,),
        }
    )
    after = WorldObject.model_validate(
        {
            **before.model_dump(),
            "track": reacquired.track,
            "revision": before.revision + 1,
            "observation_ids": (second_detection.observation_id,),
        }
    )
    assert existing.track != reacquired.track
    assert before.track != after.track
    assert before.object_id == after.object_id
    assert after.object_id not in reacquired.detection_ids


def test_track_can_have_a_position_without_a_detection_reference_or_quality_score():
    payload = {**VALID["tracked_object"], "detection_ids": [], "association_confidence": None}
    track = TrackedObject.model_validate_json(json.dumps(payload))
    assert track.detection_ids == ()
    assert track.association_confidence is None
    assert track.position is not None


def test_sensor_measurement_without_artifact_and_matching_unit():
    payload = copy.deepcopy(VALID["observation"])
    del payload["artifact"]
    payload.update(
        modality="sensor",
        sensor_type="thermometer",
        measurements=[{"quantity": "temperature", "value": 299.15, "unit": "K"}],
    )
    observation = Observation.model_validate_json(json.dumps(payload))
    assert observation.artifact is None
    assert observation.measurements[0].value == 299.15
    payload["measurements"][0]["unit"] = "N"
    with pytest.raises(ValidationError, match="temperature measurements require unit K"):
        Observation.model_validate_json(json.dumps(payload))


@pytest.mark.parametrize("family", ["observation", "detected_object", "world_object"])
def test_nontracking_records_reject_predicted_evidence(family):
    payload = copy.deepcopy(VALID[family])
    payload["evidence"]["state"] = "predicted"
    with pytest.raises(ValidationError, match="predicted"):
        MODELS[family].model_validate_json(json.dumps(payload))


def test_world_update_cannot_precede_observation():
    payload = {**VALID["world_object"], "updated_at": "2026-01-01T11:59:59Z"}
    with pytest.raises(ValidationError, match="updated_at"):
        WorldObject.model_validate_json(json.dumps(payload))


def test_checkpoint_intent_uses_its_own_typed_arguments():
    intent = {
        **VALID["user_intent"],
        "intent": "restore_checkpoint",
        "arguments": {"checkpoint_id": str(UUID(int=28))},
        "object_refs": [],
        "clarification_required": False,
    }
    parsed = UserIntent.model_validate_json(json.dumps(intent))
    assert isinstance(parsed.arguments, RestoreCheckpointArguments)
    with pytest.raises(ValidationError, match="arguments must match"):
        UserIntent.model_validate_json(json.dumps({**intent, "intent": "locate_object"}))


def test_requests_reject_authority_fields():
    for family, model in [("user_intent", UserIntent), ("robot_action", RobotAction)]:
        with pytest.raises(ValidationError, match="extra_forbidden"):
            model.model_validate_json(json.dumps({**VALID[family], "authorized": True}))


def test_invocation_discriminator_and_parameter_shape():
    payload = copy.deepcopy(VALID["robot_action"])
    assert isinstance(
        RobotAction.model_validate_json(json.dumps(payload)).invocation, PickInvocation
    )
    payload["invocation"]["skill"] = "place"
    with pytest.raises(ValidationError, match="position"):
        RobotAction.model_validate_json(json.dumps(payload))
    payload["invocation"]["parameters"]["position"] = VALID["world_object"]["position"]
    assert isinstance(
        RobotAction.model_validate_json(json.dumps(payload)).invocation, PlaceInvocation
    )
    payload["invocation"]["skill"] = "unregistered"
    with pytest.raises(ValidationError, match="union_tag_invalid"):
        RobotAction.model_validate_json(json.dumps(payload))


@pytest.mark.parametrize("speed", [True, 0, -0.1, float("nan"), float("inf")])
def test_pick_speed_must_be_positive_and_finite(speed):
    payload = copy.deepcopy(VALID["robot_action"])
    payload["invocation"]["parameters"]["speed_m_s"] = speed
    with pytest.raises(ValidationError):
        RobotAction.model_validate_json(json.dumps(payload))


def test_robot_action_revalidates_python_objects_without_coercion():
    action = RobotAction.model_validate_json(json.dumps(VALID["robot_action"]))
    assert action.mode is ActionMode.MOCK
    assert action.deadline == datetime(2026, 1, 1, 12, 0, 3, tzinfo=UTC)
    fields = action.model_dump()
    with pytest.raises(ValidationError, match="enum|instance"):
        RobotAction.model_validate({**fields, "mode": "mock"})
    with pytest.raises(ValidationError, match="tuple"):
        RobotAction.model_validate({**fields, "target_object_ids": list(action.target_object_ids)})
    with pytest.raises(ValidationError, match="unique"):
        RobotAction.model_validate({**fields, "target_object_ids": action.target_object_ids * 2})
    with pytest.raises(ValidationError, match="frozen"):
        action.mode = ActionMode.PHYSICAL


def test_progress_cannot_claim_completion_and_reported_completion_is_not_verified():
    payload = copy.deepcopy(VALID["action_result"])
    with pytest.raises(ValidationError, match="completed_at"):
        ActionResultV2.model_validate_json(json.dumps({**payload, "status": "acknowledged"}))
    result = ActionResultV2.model_validate_json(
        json.dumps(
            {
                **payload,
                "status": "completed",
                "evidence_ids": [],
            }
        )
    )
    assert result.status is ActionStatus.COMPLETED
    assert not result.evidence_ids


def test_unknown_result_requires_error_and_allows_no_completion_timestamp():
    payload = {
        **VALID["action_result"],
        "status": "unknown",
        "completed_at": None,
        "result_data": None,
        "evidence_ids": [],
    }
    with pytest.raises(ValidationError, match="require an error"):
        ActionResultV2.model_validate_json(json.dumps(payload))
    payload["error"] = {
        "code": "execution.connection_lost",
        "component": "orchestrator",
        "message": "Outcome unknown",
        "retryable": False,
    }
    assert ActionResultV2.model_validate_json(json.dumps(payload)).status is ActionStatus.UNKNOWN


def test_v1_result_remains_the_public_legacy_model():
    assert ActionResult is not ActionResultV2
    legacy = json.loads((FIXTURES / "v1_messages.json").read_text(encoding="utf-8"))
    data = next(message for message in legacy if message["kind"] == "action_result")
    result = ActionResult.model_validate_json(json.dumps(data))
    assert result.schema_version == "1.0.0"
