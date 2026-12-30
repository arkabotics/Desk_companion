# M01 — Common Interface and Data Contract Library

M01 owns shared payloads under `core/contracts/`. It is part of the Desk
Companion monorepo. See [implementation status](M01.md), the
[module map](../../docs/MODULE_MAP.md) and
[architecture](../../docs/ARCHITECTURE.md) for ownership and boundaries.

The [M01.1 contract specification](../../docs/modules/M01.md) describes the
message architecture. The package exports the v1 message API, the M01.2
primitives, the eight M01.3 payloads and the M01.4 v2 codec. M01.5 adds
versioned JSON Schema artifacts and a drift check. M01.6 verifies these
interfaces in the [contract suite](../../tests/contracts/).

## Setup and checks

Python 3.11 or newer is required. Run from the repository root with uv installed.

```sh
uv sync --locked
uv run --locked python -m pytest -q
uv run --locked python -m core.contracts.schema_export --check
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy --no-incremental
uv run --locked python -m core.contracts.examples.round_trip
uv build
```

### Standalone Contract Inspector

Open the [generated HTML report](examples/contract_inspector/contract-inspector.html)
in a local browser. It contains all styles and message data. Once the locked
dependencies are installed, run this command from the repository root.

```sh
uv run --locked --offline python -m core.contracts.examples.contract_inspector
```

Use `--output path/to/inspector.html` to choose a different output file.
The report filters accepted and rejected messages and expands each record to
show its metadata and JSON. Rejections contain the structured M01 error and
its reported field path, alongside the exact field changed by the fixture.

The mock producers script a camera capture, STM32 detection, tracking and
world records, a move to a saved tray position, pick and place, a completion
and a synthetic hazard. The move uses the v2 `restore_checkpoint` intent.
Pick and place are separate action messages. The real v2 decoder delivers
nine valid messages to the recording consumer and blocks all four injected
faults. Completion is a scripted result. All sources appear as mock sources.

After installing the locked dependencies, run the suite and measure branch
coverage offline from the repository root.

```sh
uv run --locked --offline coverage run -m pytest -q
uv run --locked --offline coverage combine
uv run --locked --offline coverage report
```

Coverage is scoped to `core.contracts` and includes its CLI subprocesses.
Hypothesis generates local inputs for action round trips, invalid speeds,
bounding boxes and timestamps. The suite requires no network services or
hardware. The 90% branch coverage goal guides review of missed invariants.

uv creates the local virtual environment and installs the locked versions,
including developer tools. Local checks covered Linux on Python 3.11 and
3.12. The [workflow](../../.github/workflows/contracts.yml) also targets Windows. A
restricted environment may need a writable `UV_CACHE_DIR`. Installing requires
access to the configured package index. Ordinary execution is offline once
dependencies are installed.

Pydantic v2 is the sole direct runtime dependency. Development dependencies
provide tests, JSON Schema checks, lint, formatting, typing and builds. The
lockfile records exact resolutions. The project version is a development
version, independent of the payload schema version.

## Integration and measurement

Run the [benchmark](../../benchmarks/contracts/README.md) from the checkout
after setup. It reuses the inspector fixtures and emits a JSON summary.
Timing is machine-dependent and runs separately from CI.

```sh
uv run --locked --offline python -m benchmarks.contracts.benchmark
uv run --locked --offline python -m benchmarks.contracts.benchmark --profile
```

Use the checkout for examples, benchmarks and maintenance commands. The
wheel includes the typed library and schemas. For installed artifacts, use
`importlib.resources.files("core.contracts").joinpath("schemas")`.
See the [M02 integration checklist](../../docs/modules/M01.md#m02-virtual-workbench)
before wiring scenario records into consumers.

## Public interfaces

Import from `core.contracts`.

| Interface | Purpose |
| --- | --- |
| `Contract` | Validated base, unknown fields forbidden, no coercive Python construction |
| `Source` | Producer, session, software version and optional model version |
| `Position3D` | Finite right-handed Cartesian position in meters, frame and calibration reference, optional uncertainty |
| `TrackReference` | Acquisition source, session and temporary track ID |
| `ObjectObservation` | Capture and expiry times, validity, confidence, track and optional persistent object ID or position |
| `ActionRequest` | Proposed skill, target, mode, requester, JSON parameters, preconditions, expected effect and deadline |
| `StructuredError` | Code, component, explanation and explicit retry conditions |
| `ActionResult` | Action and attempt IDs, lifecycle status, evidence references and error |
| `ErrorEvent` | Correlated component error independent of an action |
| `ContractMessage` | Discriminated union of the four wire message types |
| `parse_message_json(payload)` | Strict JSON validation, returning the matching message or raising Pydantic `ValidationError` |
| `message_json_schema()` | Fresh Draft 2020-12 validation schema dictionary |

### Shared primitives

| Interface | Behavior |
| --- | --- |
| `Identifier`, `Name`, `FrameId` | New UUID fields use a non-nil `UUID` in Python and its canonical lowercase form in JSON. Names and frames use the same case-sensitive ASCII identifier syntax. A valid frame ID still needs to resolve in the consuming module. |
| `Position2D`, `BoundingBox2D` | Image coordinates in pixels with declared dimensions, x to the right and y down. Points must lie inside the image. Boxes require positive extents and may end at the image edge. Coordinates can be fractional. |
| `Position3D` | Metric coordinates, with the existing v1 calibration ID and optional uncertainty. A missing uncertainty remains `None`. |
| `Timestamp`, `normalize_timestamp()` | Aware Python datetimes or JSON strings with seconds and an explicit offset, normalized to UTC. JSON allows up to six fractional digits. The helper accepts aware Python datetimes. |
| `ClockReference`, `EvidenceWindow` | Clock identity and capture-to-expiry interval. `is_fresh(at=...)` uses a half-open interval and requires the caller to establish clock comparability first. |
| `Confidence` | Finite score in `[0, 1]`. Use `Confidence \| None` in fields where the producer can report an unknown score. |
| `ClockDomain`, `EvidenceValidity`, `EvidenceState`, `ObservationModality`, `LocationState`, `IntentChannel`, `ActionMode`, `ActionStatus`, `HazardSeverity`, `HazardState` | Python string enums with explicit members. In strict models, Python callers pass members and JSON callers pass their string values. |
| `StructuredError`, `ValidationIssue` | Execution error details and redacted field validation feedback. A retryable error requires a retry condition. A validation issue has an immutable field path, with an empty tuple for a root-level issue. |

The new UUID and timestamp rules apply to fields that explicitly use those
aliases. V1 message fields keep their original wire validation. Use
`model_validate_json()` for a standalone model or Pydantic's `TypeAdapter`
for a standalone alias. `python -m core.contracts` still exports the v1
message schema. Standalone model schemas are available through
`model_json_schema()`.

All v1 wire messages require `schema_version="1.0.0"`, a unique `message_id`,
`correlation_id`, timezone-aware `emitted_at` and `source`. Producers supply
IDs and times, enabling deterministic replay without hidden clock reads.
UUID uniqueness across messages and referenced-entity existence are consumer
responsibilities.

The example can be run independently of other modules. It round-trips an
observation and asserts that it expires at the documented boundary.

### Primary domain payloads

Import the payload class from `core.contracts` and call
`model_validate_json()` for external JSON. Use `model_json_schema()` to
export the schema for that class. The v2 envelope and version dispatch are
available through the message API below.

| Model | Responsibility |
| --- | --- |
| `Observation` | Sensor identity, type, provenance and capture time with typed readings or an opaque artifact reference |
| `DetectedObject` | Detection ID, observation ID, classification, confidence and image or metric geometry |
| `TrackedObject` | Scoped temporary track, optional detection references, last observation and available geometry |
| `WorldObject` | Persistent object ID, class, display label, location state and optional track association |
| `UserIntent` | Request and intent IDs, typed locate or restore arguments and object references needing clarification |
| `RobotAction` | Intent, targets, evidence, execution constraints and a tagged pick or place invocation |
| `ActionResultV2` | Attempt status, reported completion time, verification references, optional result data and structured error |
| `HazardEvent` | Hazard state, severity, evidence, affected objects and actions, and diagnostic details |

See the [valid](../../tests/contracts/fixtures/domain_valid.json) and
[invalid](../../tests/contracts/fixtures/domain_invalid.json) examples for every model. An
STM32 board's `WorldObject.object_id` stays stable when successive detections
or reacquisition change its `TrackReference`. The world-model consumer owns
that association decision. M17 and M13 own request and execution authorization,
respectively. M12 owns operational skill limits and M14 owns execution state.

### V2 messages

Use a concrete message class to pair metadata with a payload. For example,
`ObservationMessage` pairs `MessageType.OBSERVATION` with an `Observation`.

```python
from datetime import UTC, datetime, timedelta
from uuid import UUID

from core.contracts import (
    ClockDomain,
    ClockReference,
    EvidenceState,
    EvidenceValidity,
    EvidenceWindow,
    MessageType,
    Observation,
    ObservationMessage,
    ObservationModality,
    ScalarMeasurement,
    Source,
    decode_message,
    encode_message,
)

captured_at = datetime(2026, 1, 1, 12, tzinfo=UTC)
source = Source(component="workbench", session_id=UUID(int=1), version="1")
payload = Observation(
    observation_id=UUID(int=2),
    sensor_id="temperature.1",
    sensor_type="thermometer",
    source=source,
    modality=ObservationModality.SENSOR,
    evidence=EvidenceWindow(
        observed_at=captured_at,
        valid_until=captured_at + timedelta(seconds=1),
        validity=EvidenceValidity.VALID,
        state=EvidenceState.CURRENT,
    ),
    measurements=(ScalarMeasurement(quantity="temperature", value=295.0, unit="K"),),
)
message = ObservationMessage(
    schema_version="2.0.0",
    message_id=UUID(int=3),
    message_type=MessageType.OBSERVATION,
    source=source,
    timestamp=captured_at,
    clock=ClockReference(domain=ClockDomain.UTC, clock_id=UUID(int=4)),
    payload=payload,
)
data = encode_message(message)
received = decode_message(data)
assert isinstance(received, ObservationMessage)
assert received.payload == payload
```

| `message_type` | Envelope class | Payload |
| --- | --- | --- |
| `observation` | `ObservationMessage` | `Observation` |
| `detected_object` | `DetectedObjectMessage` | `DetectedObject` |
| `tracked_object` | `TrackedObjectMessage` | `TrackedObject` |
| `world_object` | `WorldObjectMessage` | `WorldObject` |
| `user_intent` | `UserIntentMessage` | `UserIntent` |
| `robot_action` | `RobotActionMessage` | `RobotAction` |
| `action_result` | `ActionResultMessage` | `ActionResultV2` |
| `hazard_event` | `HazardEventMessage` | `HazardEvent` |

`ContractMessageV2` is the discriminated union of these eight classes.
`CONTRACT_REGISTRY` is a read-only map from `MessageType` to the corresponding
envelope class. The enum values are the stable JSON identifiers.

The codec accepts schema `2.0.0`. The publisher supplies a `message_id`,
`source`, timezone-aware `timestamp` and `clock`. `correlation_id` can link
messages in one request, and `causation_id` can identify the immediate cause.
Both are optional. Publication cannot precede the payload's reported evidence,
world update or completion time. An action deadline must follow publication.
Consumers resolve identities, establish clock comparability and check freshness.

| Function | Behavior |
| --- | --- |
| `encode_message(message)` | Revalidates a Python envelope and returns UTF-8 JSON bytes. |
| `decode_message(data)` | Requires `bytes` and returns the registered, validated envelope. |
| `validate_message(message)` | Validates an envelope or a dictionary of strict Python values, including nested models. Use typed UUIDs, datetimes and enum members for Python values. |
| `parse_message_v2_json(payload)` | Accepts JSON text or bytes and applies the same checks as the byte decoder. |
| `message_v2_json_schema()` | Returns the Draft 2020-12 schema for the v2 union. Python validation also checks cross-field timing rules. |

The codec enforces `MAX_MESSAGE_BYTES` (65,536 bytes) before decoding and before
returning encoded bytes. The JSON precheck rejects duplicate object keys and
nonstandard numeric tokens. A shared Pydantic adapter validates the original
bytes directly after that check. `validate_message` checks Python structure.
The byte limit applies at the codec boundary.

#### Protocol errors

Invalid data raises `ProtocolError`, a `ValueError` with a `ProtocolErrorCode`
in `.code` and a `ValidationIssue` in `.issue`. The issue contains a stable code,
a safe message and at most one known envelope field in `field_path`.
Serialize `.issue.model_dump(mode="json")` for a diagnostic. A non-`bytes`
argument to `decode_message` is a caller type error and raises `TypeError`.
Direct Pydantic model construction raises `pydantic.ValidationError`.

| Code | Failure |
| --- | --- |
| `message_too_large` | UTF-8 representation exceeds the byte limit. |
| `malformed_json` | Invalid JSON or UTF-8, a nonstandard numeric token or input too deeply nested for the parser. |
| `duplicate_key` | An object contains the same key more than once. |
| `unknown_message_type` | The message tag does not identify a registered envelope. |
| `unsupported_schema_version` | An explicitly declared version differs from `2.0.0`, even if its message type is unknown. |
| `missing_field` | A required envelope field is absent. |
| `invalid_envelope` | Invalid metadata, unknown envelope fields or a JSON value other than an envelope object. |
| `invalid_payload` | Missing or invalid payload fields, a payload of the wrong message type or payload timing inconsistent with the envelope. |

`parse_message_json`, `message_json_schema` and `python -m core.contracts`
continue to use the original flat v1 wire format. Select the v2 codec or v2
schema helper explicitly. Both JSON boundaries reject duplicate member names
and nonstandard numeric constants. V1 raises `pydantic.ValidationError`
for JSON syntax failures. V1 retains offsets on stored timestamps and
compares actual instants for observation freshness and action deadlines.

## JSON Schema export

From the repository root, use the locked dependencies to regenerate or verify
the Draft 2020-12 artifacts.

```sh
uv run --locked python -m core.contracts.schema_export
uv run --locked python -m core.contracts.schema_export --check
```

Use `--output-dir <path>` for a separate output directory. The check exits
with status 1 for a missing, stale or unexpected `*.schema.json` file and
leaves the directory untouched. The test suite runs the same drift comparison
against the checked-in artifacts and validates schemas and representative
fixtures. The exporter uses stable keys and UTF-8 bytes with LF line endings.
Regenerate from the Pydantic source and review the artifact diff with any
contract change. These versioned files are the distributable artifacts.

| Location | Contents |
| --- | --- |
| [v1](schemas/v1/) | Flat wire union and the four standalone v1 message families for exact version `1.0.0`. |
| [v2](schemas/v2/) | Complete v2 wire envelope with all eight alternatives, plus one standalone payload schema per family for exact version `2.0.0`. |
| [v2/types](schemas/v2/types/) | Standalone support records and the skill invocation union. Primitive fields and enum values also appear in their parent schemas. |

Each document has an absolute, version-specific `$id`, a Draft 2020-12
`$schema` declaration and a generated-source comment. The IDs serve as
identifiers. The schemas are self-contained and use local references, so
validators can load them from local files without fetching the IDs.

`message_json_schema()` and `python -m core.contracts` retain the original
v1 schema output. Call `message_v2_json_schema()` for the in-memory v2
validation schema, or use the artifact exporter for versioned IDs and metadata.

## Schema compatibility

`WIRE_SCHEMA_VERSION_V1` and `WIRE_SCHEMA_VERSION_V2` name the exact wire
versions. These are independent of the Python package and skill versions.
Choose the appropriate schema and codec explicitly. A new version is rejected
by an older exact-version reader, even when the payload shape is unchanged.
The v2 codec reports an unsupported version before looking up the message type.

| Change | Version rule and effect |
| --- | --- |
| Documentation or equivalent schema annotations | Keep the wire version if accepted inputs, output shape and semantics remain identical. Review the regenerated artifact. |
| Add an optional field, message type or enum value | Allocate a new exact version. A minor increment can represent an additive shape. Older strict readers reject the new field or value. |
| Rename or remove a field, add a required field, change units or meaning, or change identity, time or envelope rules | Use a new major version for incompatible changes. Tightening validation can also reject previously accepted data. |

An incoming payload with an added field fails on an older reader because
its model forbids unknown fields. Even spelling out the optional field as
`null` fails. In the other direction, an older payload that omits the field
can satisfy the newer payload schema. Exact-version checks still apply to
the full envelope in both directions. The compatibility tests exercise this
with a hypothetical optional field on an observation, an unsupported version
on the wire and a new field mislabeled with the old version. Producers should
send a version their consumer explicitly supports. Retain the older codec,
schemas and fixtures for versions still in use.

## Checks beyond exported JSON Schema

JSON Schema describes the document shape. Use Draft 2020-12 format assertions
for UUIDs and timestamps. The `oneOf` alternatives and literal message tags
enforce wire type selection. Tools may use the discriminator annotation for
dispatch or code generation. The generated validation schemas leave these
additional checks to Python or the receiving domain.

| Area | Runtime checks |
| --- | --- |
| Codec and scalar values | UTF-8, JSON syntax, duplicate keys and byte limits at the v2 codec boundary. Python checks timezone awareness, UTC normalization and representable timestamps, finite numbers, nonblank diagnostic text and strict input types. |
| Time and evidence | Expiry follows capture, and capture, world update and completion cannot follow publication in the same clock. Deadlines follow publication. Freshness uses an explicit clock and a half-open interval. |
| Geometry and observations | Image geometry fits the declared frame, observations contain an artifact or measurements, unit pairs match the measured quantity, and detections and tracks supply geometry. Observation, detection and world records reject predicted evidence where specified. |
| World objects and intents | Only located objects carry a position. The intent and arguments agree, and unresolved references require clarification. |
| Results, errors and hazards | Reference lists that must be unique are checked. Completion, verification evidence and errors match the status. A retryable error gives a retry condition, and cleared hazards carry current valid evidence. |
| Context and authorization | Consumers resolve references, establish clock comparability, verify effects and apply identity, capability, permission and safety policy. |

Some conditional rules could be encoded in JSON Schema manually. M01 keeps
their source in the Pydantic validators. The fixtures include documents that
pass structural schema validation and fail the codec's geometry, result or
hazard checks.

## Non-Python consumers

- **TypeScript.** M16 can generate types from the exact v2 schema artifact
  and use a Draft 2020-12 validator at the ingress boundary with format
  assertions enabled. Use the literal `message_type` to narrow the union.
  Preserve string IDs and timestamps at the wire boundary. Keep M17's strict
  codec and authorization checks in the request path.
- **C++.** Select a Draft 2020-12 validator and generate or map native records
  from the pinned artifact. Check integer widths, UUID and timestamp handling,
  and unit conversions explicitly. Use the same valid and invalid fixtures as
  Python and implement any runtime checks required at the consuming boundary.
- **ROS 2.** Implement conversion in `execution/adapters/ros2/`. Map selected
  versioned JSON records to ROS message fields, express clock domains and
  coordinate frames explicitly, and verify unit and ID preservation with
  adapter fixtures. The adapter owns ROS types and timing. M01 supplies the
  JSON schemas and validation semantics.

## Semantics and limits

- Capture times never change during replay. `is_fresh(at=...)` requires an
  explicit aware time and checks the half-open capture-to-expiry interval.
  Invalid and last-known observations always return false. `state="current"`
  is a producer claim that still expires. Clock synchronization and source
  trust must be established by consumers.
- Track IDs are source/session scoped. `object_id` represents an optional M07
  association. A missing identity or position is unknown. M01 does not infer it.
  Frame origins, axes, calibration accuracy and transforms are defined by
  consumers. Only meters are accepted in this baseline.
- Observation confidence is the producer's score in [0, 1]. Its calibration and
  meaning must be documented with the producing model. Position uncertainty
  is an optional isotropic standard deviation in meters.
- An action is a proposal. JSON parameters contain only finite JSON values.
  Parameter units and allowed ranges depend on the named M12 skill. Preconditions
  and expected effects are descriptive text in this baseline, without a policy
  language or evaluator. M12 and M13 must validate them before execution.
- A result records one state. `completed` means reported completion.
  `verified` requires at least one unique evidence ID and no error. M01 cannot
  confirm that the evidence exists or proves the effect. Failed, rejected,
  timed-out and unknown results require a structured error. State transitions
  and retry budgets belong to M14.
- Frozen models prevent field reassignment. Nested JSON dictionaries and lists
  remain mutable. Do not mutate validated payloads or use Pydantic
  `model_construct` or unchecked `model_copy(update=...)` at input boundaries.
  Reparse serialized messages at external boundaries.
- The v2 codec enforces its 64 KiB limit. Consumers must bound v1 input,
  transport buffers, queues and rates. Authentication, storage, transport,
  scheduling, hardware, perception and control are outside M01. No external services start
  on import. Memory and validation work scale with payload size.

Runtime dependencies Pydantic and pydantic-core declare MIT licenses in their
installed metadata. Their transitive runtime dependencies annotated-types,
typing-extensions and typing-inspection retain their own license notices.
Preserve dependency notices when distributing packages. This repository has
not yet selected a project license.
