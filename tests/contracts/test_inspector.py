"""Verify that the demonstration follows M01 and produces a reproducible report."""

import json
import subprocess
import sys
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path

import pytest

from core.contracts import (
    WIRE_SCHEMA_VERSION_V2,
    ActionMode,
    ActionStatus,
    MessageType,
    ProtocolErrorCode,
)
from core.contracts.examples.contract_inspector.report import generate_report, render_report
from core.contracts.examples.contract_inspector.scenario import (
    MockConsumer,
    produce_packets,
    run_demo,
)

_ROOT = Path(__file__).resolve().parents[2]
_EXAMPLE = _ROOT / "core" / "contracts" / "examples" / "contract_inspector"
_CLI = "core.contracts.examples.contract_inspector"


@pytest.fixture(scope="module")
def demo():
    consumer = MockConsumer()
    return run_demo(consumer), consumer


def test_mock_consumer_receives_all_eight_contract_families_in_order(demo):
    receipts, consumer = demo
    messages = consumer.received
    assert [message.message_type for message in messages] == [
        MessageType.OBSERVATION,
        MessageType.DETECTED_OBJECT,
        MessageType.TRACKED_OBJECT,
        MessageType.WORLD_OBJECT,
        MessageType.USER_INTENT,
        MessageType.ROBOT_ACTION,
        MessageType.ROBOT_ACTION,
        MessageType.ACTION_RESULT,
        MessageType.HAZARD_EVENT,
    ]
    assert all(message.schema_version == WIRE_SCHEMA_VERSION_V2 for message in messages)
    assert all(message.source.component.startswith("mock.") for message in messages)
    assert len({message.correlation_id for message in messages}) == 1
    assert messages[0].causation_id is None
    for parent, child in zip(messages, messages[1:], strict=False):
        assert parent.message_id == child.causation_id
        assert parent.timestamp < child.timestamp
    assert len({json.loads(receipt.packet.wire)["message_id"] for receipt in receipts}) == 13


def test_stm32_move_fixture_preserves_identity_and_mock_provenance(demo):
    _, consumer = demo
    camera, detection, track, world, intent, pick, place, result, hazard = [
        message.payload for message in consumer.received
    ]
    assert detection.label == world.class_id == "stm32_board"
    assert detection.observation_id == camera.observation_id
    assert track.detection_ids == (detection.detection_id,)
    assert world.track == track.track
    assert intent.intent == "restore_checkpoint"
    assert intent.object_refs[0].object_id == world.object_id
    assert pick.invocation.skill == "pick"
    assert place.invocation.skill == "place"
    for action in (pick, place):
        assert action.mode == ActionMode.MOCK
        assert action.intent_id == intent.intent_id
        assert action.target_object_ids == (world.object_id,)
        assert action.evidence_ids == world.observation_ids
    assert result.action_id == place.action_id
    assert result.status is ActionStatus.COMPLETED
    assert result.evidence_ids == ()
    assert result.result_data.object_id == world.object_id
    assert result.result_data.position == place.invocation.parameters.position
    assert hazard.affected_action_ids == (place.action_id,)
    assert hazard.affected_object_ids == (world.object_id,)


@pytest.mark.parametrize(
    ("title", "code", "injected_path", "reported_path"),
    [
        (
            "Invalid detection confidence",
            ProtocolErrorCode.INVALID_PAYLOAD,
            ("payload", "confidence"),
            ("payload",),
        ),
        (
            "Missing coordinate frame",
            ProtocolErrorCode.INVALID_PAYLOAD,
            ("payload", "invocation", "parameters", "position", "frame_id"),
            ("payload",),
        ),
        (
            "Unsupported action type",
            ProtocolErrorCode.INVALID_PAYLOAD,
            ("payload", "invocation", "skill"),
            ("payload",),
        ),
        (
            "Unsupported schema version",
            ProtocolErrorCode.UNSUPPORTED_SCHEMA_VERSION,
            ("schema_version",),
            ("schema_version",),
        ),
    ],
)
def test_injected_fault_is_rejected_before_mock_delivery(
    demo, title, code, injected_path, reported_path
):
    receipts, consumer = demo
    receipt = next(receipt for receipt in receipts if receipt.packet.title == title)
    assert receipt.issue is not None
    assert receipt.issue.code == code.value
    assert receipt.issue.field_path == reported_path
    assert receipt.packet.fault.field_path == injected_path
    wire = json.loads(receipt.packet.wire)
    assert wire["message_id"] not in {str(message.message_id) for message in consumer.received}
    owner = wire
    for field in injected_path[:-1]:
        owner = owner[field]
    if receipt.packet.fault.replacement is None:
        assert injected_path[-1] not in owner
    else:
        assert owner[injected_path[-1]] == receipt.packet.fault.replacement


def test_consumer_delivery_matches_decoder_acceptance(demo):
    receipts, consumer = demo
    accepted_ids = [
        json.loads(receipt.packet.wire)["message_id"]
        for receipt in receipts
        if receipt.issue is None
    ]
    assert len(accepted_ids) == 9
    assert len(receipts) - len(accepted_ids) == 4
    assert [str(message.message_id) for message in consumer.received] == accepted_ids


class _InspectHtml(HTMLParser):
    """Collect message cards, inline JSON blocks and navigation targets."""

    def __init__(self):
        super().__init__()
        self.cards = []
        self.messages = []
        self.ids = set()
        self.links = []
        self.external_content = []
        self._pre = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if identifier := attributes.get("id"):
            assert identifier not in self.ids
            self.ids.add(identifier)
        if tag == "details":
            self.cards.append(attributes["class"])
        elif tag == "pre":
            self._pre = []
        elif tag == "a":
            self.links.append(attributes["href"])
        if tag in {"iframe", "link"} or "src" in attributes:
            self.external_content.append(tag)

    def handle_endtag(self, tag):
        if tag == "pre":
            self.messages.append(json.loads("".join(self._pre)))
            self._pre = None

    def handle_data(self, data):
        if self._pre is not None:
            self._pre.append(data)


def test_report_embeds_deterministic_json_and_local_fault_navigation():
    assert produce_packets() == produce_packets()
    document = generate_report()
    assert document == generate_report()
    assert (_EXAMPLE / "contract-inspector.html").read_bytes() == document.encode()
    parsed = _InspectHtml()
    parsed.feed(document)
    assert parsed.cards == ["message accepted"] * 9 + ["message rejected"] * 4
    assert parsed.messages == [json.loads(packet.wire) for packet in produce_packets()]
    assert len(parsed.links) == 4
    assert all(link.startswith("#") and link[1:] in parsed.ids for link in parsed.links)
    assert parsed.external_content == []


def test_report_escapes_fixture_text_and_json(demo):
    receipts, consumer = demo
    marker = "<img src=x>"
    packet = receipts[0].packet
    values = json.loads(packet.wire)
    values["payload"]["sensor_id"] = marker
    changed = replace(packet, title=marker, wire=json.dumps(values).encode())
    report = render_report((replace(receipts[0], packet=changed),), consumer)
    assert marker not in report
    assert report.count("&lt;img src=x&gt;") == 2


def test_cli_writes_a_self_contained_report_at_explicit_output(tmp_path):
    output = tmp_path / "report folder" / "inspector.html"
    result = subprocess.run(
        [sys.executable, "-m", _CLI, "--output", str(output)],
        cwd=_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == str(output.resolve())
    assert output.read_bytes() == generate_report().encode()
