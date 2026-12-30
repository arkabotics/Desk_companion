# Engineering standards

Apply these standards with the [root instructions](../AGENTS.md), the
[architecture](ARCHITECTURE.md) and the [module map](MODULE_MAP.md).
Document important tradeoffs, limits and validation evidence alongside the
change. Keep examples runnable with small local fixtures.

## Module design

Use the following layout where it helps a substantial Python module. Omit
unused files. Frontend, firmware and ROS packages can use native conventions
while retaining the same boundaries.

| Relative path | Responsibility |
| --- | --- |
| `__init__.py` | Deliberate public exports with no device, network or model startup on import |
| `interfaces.py` | Public protocols, ports and dependency boundaries |
| `models.py` | Domain-local data structures, reusing shared M01 types |
| `core.py` | Core behavior independent of concrete external providers |
| `config.py` | Validated settings with documented units, ranges and safe defaults |
| `adapters/` | Interchangeable integrations local to this module. Robot adapters follow the module map. |
| `examples/` | Standalone demonstrations with expected outcomes |
| `tests/` | Unit tests and module-specific fixtures |
| `README.md` | Module ID, ownership, purpose, interfaces, dependencies, setup, usage, checks and limitations |

Prefer explicit dependencies, typed public boundaries and small cohesive
operations. Pass clocks, random sources and providers into logic that needs
deterministic testing. Validate configuration at startup. Report unavailable
optional features clearly. Missing required capabilities must prevent use.

## Data and execution contracts

Use M01 for shared messages. Include the applicable fields below and document
which are required for each type.

| Concern | Required semantics |
| --- | --- |
| Identity and compatibility | Unique message and entity IDs, schema version and request or correlation IDs. Scope temporary track IDs to a source and session. |
| Time and validity | Capture or event time, receipt time where useful, clock basis, validity and freshness policy. Use monotonic time for elapsed deadlines. |
| Geometry | Coordinate frame, units, axes, transform and calibration reference, uncertainty and valid interval. |
| Evidence | Source, provenance, model or sensor version, confidence meaning and missing or uncertain values. |
| Action lifecycle | Target, skill, parameters, mode, preconditions, attempt identity, status, expected effect and verification evidence. |
| Failure | Stable error code, component, safe human explanation, retry conditions and correlation to diagnostic details. |

Reject invalid ranges, inconsistent units, unusable frames and unsupported
versions at boundaries. Keep the original capture time across retries and
replay. Expired or untrusted evidence may inform search but cannot authorize
motion. Record last-known state separately from fresh observations.

Prefer compatible additions. For incompatible changes, version the contract,
identify consumers, document migration and rollback and test old and new
fixtures. Verify durable writes across interrupted transactions and restarts.
Use request identifiers to detect duplicates. A lost response may follow a
completed action, so reconcile observations before any retry.

## Safety and reliability checks

Use negative assertions as well as positive outcomes. Capture the action,
decision, reason, timing and resulting evidence with sensitive fields redacted.

| Injected condition | Expected evidence |
| --- | --- |
| Unauthenticated or unauthorized caller, malformed proposal, unsupported skill or invalid parameters | Recorded rejection and no dispatch |
| Protected object, restricted zone, stale pose or unhealthy required component | Blocked action until prerequisites and clearance are valid |
| New hazard, monitoring loss or cancellation during execution | Inhibit further steps, request safe stop and report whether it was verified |
| Lost acknowledgement, communication failure or timeout | Bounded wait, no blind retry and explicit uncertainty if effects are unknown |
| Command accepted but expected effect absent | No confirmed success or fabricated workspace update |
| Duplicate event, process interruption or restart | No duplicate effect, recoverable history and no automatic hazardous resumption |

Specify deadlines, retry budgets, cancellation behavior and safe degraded
modes per operation. Do not retry denied operations without resolving the cause.
Use mock events and fault injection in Phase 1. Physical safeguards require
separate Phase 2 validation under controlled conditions.

## AI, vision and reproducibility

1. Define the task, target hardware, quality measures and acceptable limits
   before comparing models. Establish a simple measurable baseline.
2. Version dataset manifests, annotation rules, provenance, licenses and splits.
   Separate training, validation and test by workspace or recording session.
   Check for duplicate scenes and adjacent-frame leakage. Tune on validation
   data and reserve unseen layouts for final evaluation.
3. Record code revision, model and weight identifiers or digests, preprocessing,
   training parameters, seeds, thresholds, provider versions and configuration.
   Document how to obtain authorized artifacts and verify their integrity.
4. Report quality, uncertainty and failure cases by relevant class, environment
   and lighting condition. Include representative mistakes and dataset limits.
   For voice or intent models, include ambiguous and out-of-scope requests.
5. Prefer the smallest model meeting the requirements. Check operator coverage,
   precision, output agreement and actual device placement for each backend.
   Evaluate ONNX-based runtimes, ROCm or Ryzen AI for compatible AMD targets.
   Record fallback behavior. Claim acceleration only after measuring it.

## Resource budgets and benchmarks

Define workload, input resolution, hardware, software versions, power mode,
warm-up, repetitions, timing boundaries and acceptance targets. Retain raw
measurements or reproducible summaries with the run configuration. Compare
equivalent workloads and report sample counts, variability, median and tail
latency. State which metrics were unavailable and why.

- Measure CPU and GPU utilization, RAM and VRAM use, inference time, end-to-end
  response latency, throughput, frame-drop rate, task duration and application
  startup time where applicable. Include queuing, transfers and verification
  in the relevant end-to-end measurements.
- Bound queues and define overload and drop policies. Minimize copying, adapt
  inference frequency, activate models selectively and schedule by resource
  budget. Check response consistency under sustained load.
- Shed optional work first. Preserve safety monitoring and timely cancellation.
  Block or interrupt affected operations if monitoring cannot be sustained.
- For energy claims, record the measurement instrument, sampling interval,
  system boundary and workload. Integrate measured power over time. Report
  energy per task and baseline conditions. Utilization alone cannot prove savings.

## Product, privacy and security

Design for ordinary offline use on phones, tablets, laptops and desktops with
a voice option. Test onboarding, pairing, health, workspace visualization,
searchable history and recovery without terminal commands. Explain proposed
effects, active mode, progress, verification and errors in accessible language.
Make confirmation and cancellation usable with touch, keyboard and voice where
supported. Never display a pending cancellation as a confirmed stop.

Authenticate control requests and authorize each action and resource on the
backend. Use least privilege, protected transport for networked clients,
revocable sessions and replay protection. Validate untrusted input, including
model outputs. Keep secrets outside Git, sample data, URLs and diagnostic logs.

Request camera and microphone permission before capture and handle revocation.
Prefer local processing. Document retention and minimize raw media, personal
information and diagnostic payloads. Require authorization before sending
private data externally. Provide deletion, protected backup and tested restore
paths. Review third-party software, datasets and models for license terms,
redistribution limits and required attribution before use or distribution.

## Verification and review

- Each implemented module covers normal, invalid and boundary inputs, missing
  dependencies, failure handling, regressions and relevant contract behavior.
  Include model evaluation for AI changes and explicit unsafe and unauthorized
  rejection tests for safety-sensitive changes.
- Run isolated unit checks with deterministic fixtures. Use root `tests/` for
  integration, mock execution, cross-module fault injection and end-to-end
  scenarios. Keep reproducible performance runners under `benchmarks/`.
  Separate hardware checks from the ordinary Phase 1 suite.
- Discover supported commands in manifests, scripts, CI and READMEs. Document
  exact working directories, prerequisites, commands and expected outcomes as
  tooling is introduced. Run applicable tests, lint, formatting, type checks,
  builds and smoke tests. Preserve exit status and verify actual test discovery.
- Record pass, failure, skip and unrun outcomes separately. Include reproduction
  steps, seeds and known limitations. Review staged, unstaged and untracked
  content, check whitespace and ensure no credentials or private captures enter
  the change. Use the [roadmap](ROADMAP.md) for milestone-specific evidence.
