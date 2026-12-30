# Proposed release roadmap

These milestones are proposals. Initialization establishes guidance only.
A milestone is complete when its scope works, the checks below have run with
recorded evidence, and the applicable [engineering standards](ENGINEERING_STANDARDS.md)
are met. Record unresolved failures and limitations. Define quantitative targets
before evaluation for the intended workload and device. A version number does
not authorize a tag, release or publication.

## Phase 1 — hardware-independent software

Each milestone must remain runnable without physical devices, ROS 2 or a
physics simulator. M17, M18 and M19 may start earlier to support authorization,
inference or measurement when needed. Their full prototype checks remain in
v0.5.0. Standalone demonstrations may use fixtures for later dependencies.

### v0.1.0 — Foundation

**Scope** — M01 common data contracts and M02 virtual workbench.

- Run standalone demonstrations for both modules using documented local commands.
- Round-trip representative observations, actions, results and errors. Reject
  malformed payloads and handle incompatible schema versions explicitly.
- Replay a seeded virtual scene twice and compare event ordering and final
  state. Show a mock failure and distinguish stale evidence from a current
  observation. Run foundation unit tests and M01–M02 integration checks.

### v0.2.0 — Perception

**Scope** — M03 visual acquisition and replay, M04 detection, M05 tracking
and M06 spatial mapping.

- Process a versioned recording through all four stages. Validate timestamps,
  frame references, units and known spatial reference points.
- Exercise dropped frames, occlusion, similar objects and invalid calibration.
  Show that lost tracks cannot masquerade as current measurements.
- Reproduce a held-out visual evaluation across unseen layouts. Report
  detection, tracking and mapping quality, end-to-end latency and frame loss
  against the recorded baseline and targets.

### v0.3.0 — Cognitive Architecture

**Scope** — M07 persistent world model, M08 engineering project and knowledge
memory, M09 preferences and task context, M10 checkpoints and restoration planning.

- Reopen persisted data after restart. Retrieve an object, linked project notes
  and preferences. Demonstrate identity continuity and an ambiguous match.
- Compare a saved checkpoint with a changed scene. Report moved, missing and
  protected objects and produce a proposed restore without executing motion.
- Exercise interrupted writes, backup recovery and deletion. Verify that old
  observations retain their timestamps and cannot become current on restart.

### v0.4.0 — Virtual Autonomy

**Scope** — M11 planning, M12 skills and mock adapter, M13 supervision and
M14 orchestration and recovery.

- Run an end-to-end virtual task from a structured request through clearance,
  mock dispatch and independent verification to a confirmed world update.
- Prove zero dispatch for unauthorized, unsupported, invalid, stale or unsafe
  requests, including protected objects and restricted zones.
- Inject cancellation, a new hazard, timeout, disconnect, missing feedback and
  restart. Verify bounded retries, unresolved outcomes, no false success and
  no automatic hazardous resumption. Reconstruct a failure from recorded events.

### v0.5.0 — Software Prototype

**Scope** — M15 voice, M16 cross-platform application, M17 secure backend,
initial M18 optimization, M19 diagnostics and benchmarking, and basic M20 deployment.

- Install and start the integrated prototype on a clean supported target.
  Complete guided onboarding and mock pairing. Demonstrate basic offline use
  without manually launching services.
- Exercise voice and responsive app flows for object search and virtual
  restoration. Verify mode and health indicators, confirmation, cancellation,
  permission denial, accessible errors and backend rejection of unauthorized calls.
- Reproduce a benchmark and a diagnostic replay. Compare quality, latency and
  resource use before and after optimization. Verify that overload preserves
  required monitoring or blocks execution. Test an interrupted update and rollback.

## Phase 2 — physical integration

### v1.0.0 — Physical Companion

**Scope** — Integrate a supported robot and real sensors and actuators through
ROS 2 or an appropriate equivalent. Deliver user-ready hardware and software.

- Validate sensor calibration, kinematics, motion limits, actuator feedback and
  controller communication on each supported configuration. Verify parity with
  the capability contract and separation of virtual and physical modes.
- Document the physical risk assessment and independent safeguards. Validate
  emergency stopping and interlocks before authorized motion trials. Record
  supervised fault, interruption and recovery results against safety criteria.
- Measure task success, response time, resource use, power and energy under
  documented physical workloads. Report hardware limits and remaining risks.
- Demonstrate installation, pairing, ordinary operation, cancellation, data
  recovery and safe update or rollback with representative nontechnical users.
  Require documented human safety review before physical release.
