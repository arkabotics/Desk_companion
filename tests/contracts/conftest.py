"""Fresh contract inputs shared by the fault and property tests."""

import json
from copy import deepcopy
from pathlib import Path
from uuid import UUID

import pytest

from core.contracts import WIRE_SCHEMA_VERSION_V2

FIXTURES = Path(__file__).with_name("fixtures")


@pytest.fixture(scope="session")
def make_message():
    payloads = json.loads((FIXTURES / "domain_valid.json").read_text(encoding="utf-8"))

    def build(message_type="robot_action"):
        return {
            "schema_version": WIRE_SCHEMA_VERSION_V2,
            "message_id": str(UUID(int=301)),
            "message_type": message_type,
            "source": deepcopy(payloads["observation"]["source"]),
            "timestamp": "2026-01-01T12:00:01Z",
            "clock": {"domain": "scenario", "clock_id": str(UUID(int=302))},
            "payload": deepcopy(payloads[message_type]),
        }

    return build
