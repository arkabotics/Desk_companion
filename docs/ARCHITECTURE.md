# Desk Companion architecture

Desk Companion helps people organize engineering workbenches, locate tools,
remember projects and ideas, and restore workspaces. It combines local vision,
persistent object memory, voice and app interaction, task planning and
multimodal hazard awareness. The same cognitive software should serve a fixed
arm (V1), a rail-mounted arm (V2) and other compatible manipulators (V3).

This document describes the intended system. The [module map](MODULE_MAP.md)
assigns ownership. The [roadmap](ROADMAP.md) defines what must be demonstrated
and the [standards](ENGINEERING_STANDARDS.md) define the evidence to retain.

The [M01.1 audit and contract specification](modules/M01.md) documents the
repository baseline, the eight payload models and the v2 envelope.
M01 validates messages independently of transport.

## Canonical monorepo

The logical root below represents the existing checkout regardless of its
folder name. Create implementation paths and tooling files as needed. The
instruction files in each domain apply throughout that subtree.

```text
desk-companion/
├── core/
│   ├── AGENTS.md
│   ├── contracts/
│   ├── world_model/
│   ├── project_memory/
│   ├── preferences/
│   └── checkpoints/
├── perception/
│   ├── AGENTS.md
│   ├── acquisition/
│   ├── detection/
│   ├── tracking/
│   └── spatial_mapping/
├── intelligence/
│   ├── AGENTS.md
│   ├── intent/
│   ├── task_planning/
│   └── skill_registry/
├── execution/
│   ├── AGENTS.md
│   ├── orchestrator/
│   ├── supervisor/
│   └── adapters/
│       ├── mock/
│       ├── simulation/
│       └── ros2/
├── applications/
│   ├── AGENTS.md
│   ├── voice/
│   ├── web_app/
│   └── api_gateway/
├── infrastructure/
│   ├── AGENTS.md
│   ├── storage/
│   ├── inference_runtime/
│   ├── diagnostics/
│   └── deployment/
├── virtual_workbench/
│   └── AGENTS.md
├── datasets/
├── benchmarks/
├── tests/
├── docs/
│   ├── ARCHITECTURE.md
│   ├── MODULE_MAP.md
│   ├── ROADMAP.md
│   └── ENGINEERING_STANDARDS.md
├── configs/
├── scripts/
├── .github/
├── .gitignore
├── AGENTS.md
├── pyproject.toml
└── README.md
```

Keep validated, nonsecret configuration in `configs/`, developer automation in
`scripts/` and repository workflows in `.github/`. Use `pyproject.toml` for
Python project and tool configuration when Python development starts. Keep
sensitive data and transient outputs out of version control via `.gitignore`.
Store published M01 schema artifacts under `core/contracts/schemas/` so consumers
can pin the exact wire version. There is no separate `foundational/` layer.

## Development and deployment boundaries

**Phase 1** uses a modular monolith. Start with in-process calls through public
interfaces. The gateway can be exercised in process without a server per
module. Use local storage and interchangeable inference backends. Each module
must run in isolation with appropriate fixtures. A full virtual scenario can
combine recorded video, synthetic data, mock objects, sensor events and
simulated action results without a camera, robot, ROS 2 or physics engine.

**Phase 2** adds optional physics simulation, URDF and robot descriptions,
kinematics, ROS 2 and MoveIt 2 where useful, embedded controllers, real sensors,
communications, actuator feedback and power measurements. Load these only at
the relevant adapter boundaries. Independent emergency stopping and physical
safeguards require separate engineering and validation. Passing virtual tests
does not establish certified physical safety.

## Dependency rules

Runtime information can flow both ways. Keep the import graph acyclic.

| Consumer | Stable dependency | Replaceable detail |
| --- | --- | --- |
| All domains | M01 shared contracts, independent of consumers | Serialization and transport |
| Perception | Source interfaces, M01 observations and M18 inference interface | Camera, replay, model and provider |
| M07, M08, M10 | Storage interfaces from `infrastructure/storage/` | Database and persistence driver |
| Intent and planning | Context and memory read interfaces, M12 skill descriptions | Input channel, planner and robot capabilities |
| M13 and M14 | Evidence, health, policy and capability interfaces | Sensor feeds and selected execution adapter |
| Voice and web | M17 request and status contracts | UI platform and request transport |
| Instrumented components | Injected diagnostic event sink | M19 recording, metrics and replay |

At startup, assemble concrete providers at the application boundary. Inject
interfaces into consumers. Keep M01 free of downstream imports and keep
controller types out of skill definitions. A callback or shared event can
return results without a reverse dependency. Document any new dependency and
its failure behavior in the consuming module's README.

## Runtime flow

```text
User via voice (M15) or companion app (M16)
  -> API gateway (M17)
  -> structured intent (M15) and task context (M09)
  -> world model (M07) and project memory (M08)
  -> task planner (M11)
  -> safety supervisor (M13) ── monitors throughout execution
  -> task orchestrator (M14)
  -> skill registry and capability interface (M12)
  -> selected robot adapter
  -> mock, simulation or physical action
  -> observation and outcome verification
  -> confirmed world model update (M07)

Independent evidence path
  M03 acquisition -> M04 detection -> M05 tracking -> M06 spatial mapping
  -> validated observations -> M07
```

M02 supplies virtual inputs and outcomes. Sensor and perception evidence also
feeds hazard monitoring. M18 schedules inference and M19 collects correlated
events and performance data across the flow. M20 manages installation, startup,
health and updates. Keep diagnostic playback disconnected from live dispatch.

### From a request to a verified effect

1. M17 authenticates the requester and checks permissions. Interpret the
   intent, resolve references against context and ask for clarification or
   confirmation where needed. User confirmation cannot waive safety policy.
2. M11 proposes steps with expected effects. M13 checks each action against
   current evidence, capabilities, parameter bounds, protected objects,
   restricted zones and health. Missing or stale prerequisites block dispatch
   until revalidated. Changes to the plan or operating mode require new checks.
3. M14 dispatches only a cleared step via M12. Monitor hazards and health
   continuously where required. On revocation, timeout, cancellation or loss
   of contact, inhibit dependent steps and request a safe stop. Keep stop
   requests distinct from verified stops.
4. Track submission, acknowledgement, reported completion and verified effect
   separately. Check fresh evidence against the expected effect and target
   identity. M07 can record independent observations even when a task fails.
   Only verified effects count toward task success.
5. If evidence is insufficient, record an unresolved outcome. Reconcile actual
   state before any bounded retry and renew authorization as needed. Retain
   redacted evidence across restarts. Never resume hazardous work automatically.

### Example — restoring a workbench

A user asks to restore a soldering project. M10 compares the checkpoint with
fresh M07 observations and identifies a displaced screwdriver and an unseen
iron. The planner can propose moving the screwdriver if its identity is clear,
the skill is available and the path is permitted. The iron's last-known position
is useful for search only. If the adapter acknowledges the move but the camera
loses sight of the screwdriver, report the move as unverified and the restore
as incomplete. Do not overwrite the world model with the checkpoint or repeat
the move blindly.
