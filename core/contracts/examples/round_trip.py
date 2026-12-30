"""Run from the checkout root with python -m core.contracts.examples.round_trip."""

from datetime import datetime
from uuid import UUID

from core.contracts import ObjectObservation, Source, TrackReference, parse_message_json


def main() -> None:
    """Create deterministic evidence and show how it becomes stale."""
    session = UUID("00000000-0000-4000-8000-000000000001")
    observation = ObjectObservation(
        schema_version="1.0.0",
        kind="object_observation",
        message_id=UUID("00000000-0000-4000-8000-000000000002"),
        correlation_id=UUID("00000000-0000-4000-8000-000000000003"),
        emitted_at=datetime.fromisoformat("2026-01-01T12:00:00+00:00"),
        source=Source(component="demo", session_id=session, version="1.0.0"),
        observed_at=datetime.fromisoformat("2026-01-01T12:00:00+00:00"),
        valid_until=datetime.fromisoformat("2026-01-01T12:00:01+00:00"),
        validity="valid",
        state="current",
        track=TrackReference(source="camera.front", session_id=session, track_id="17"),
        label="screwdriver",
        confidence=0.9,
    )
    restored = parse_message_json(observation.model_dump_json())
    assert restored == observation
    assert observation.is_fresh(at=observation.observed_at)
    assert not observation.is_fresh(at=observation.valid_until)
    print("Round trip verified. Fresh at capture, stale at expiry.")


if __name__ == "__main__":
    main()
