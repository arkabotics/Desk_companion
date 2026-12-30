# Module ownership

This is the authoritative map for Desk Companion. Each ID has one primary
implementation directory relative to the repository root. Paths describe
planned ownership and do not imply that code exists. See the
[architecture](ARCHITECTURE.md) for the full tree and the [roadmap](ROADMAP.md)
for acceptance criteria.

| ID | Module | Primary implementation directory |
| --- | --- | --- |
| M01 | Common Interface and Data Contract Library | `core/contracts/` |
| M02 | Virtual Workbench Sandbox | `virtual_workbench/` |
| M03 | Visual Data Acquisition and Replay Engine | `perception/acquisition/` |
| M04 | Engineering Object Detection Engine | `perception/detection/` |
| M05 | Multi-Object Tracking and Identity Association | `perception/tracking/` |
| M06 | Spatial Reasoning and Workspace Mapping | `perception/spatial_mapping/` |
| M07 | Persistent Physical Object Memory | `core/world_model/` |
| M08 | Engineering Project and Knowledge Memory | `core/project_memory/` |
| M09 | User Preferences and Task Context | `core/preferences/` |
| M10 | Workspace Checkpoint and Restore Engine | `core/checkpoints/` |
| M11 | Context-Aware Task Planning Engine | `intelligence/task_planning/` |
| M12 | Robot Skill Library and Hardware Abstraction | `intelligence/skill_registry/` |
| M13 | Risk Identification and Safety Supervisor | `execution/supervisor/` |
| M14 | Task Orchestration and Fault Recovery | `execution/orchestrator/` |
| M15 | Local Multimodal Voice Assistant | `applications/voice/` |
| M16 | Cross-Platform Companion Application | `applications/web_app/` |
| M17 | Backend and Secure API Gateway | `applications/api_gateway/` |
| M18 | AI Runtime, Performance and Compute Optimization | `infrastructure/inference_runtime/` |
| M19 | Diagnostics, Benchmarking and Event Replay | `infrastructure/diagnostics/` |
| M20 | Deployment and Product Lifecycle Manager | `infrastructure/deployment/` |

## Supporting paths and boundaries

| Path | Responsibility | Boundary |
| --- | --- | --- |
| `infrastructure/storage/` | Storage interfaces and persistence implementations for M07, M08 and M10 | Domain modules decide what a record means and when to commit it. |
| `execution/adapters/mock/` | M12 mock execution in Phase 1 | M02 provides virtual conditions and outcomes. M14 coordinates attempts. |
| `execution/adapters/simulation/` | Future M12 simulation integration | Keep physics dependencies optional. |
| `execution/adapters/ros2/` | Future M12 ROS 2 integration | Isolate robot-specific transport and controller bindings. |
| `intelligence/intent/` | M15 reusable intent interpretation | Voice I/O stays in M15's primary directory. |
| `benchmarks/` | M19 evaluation scenarios and benchmark runners | Instrumentation and event replay stay in diagnostics. |
| `tests/` | Cross-module integration, fault and end-to-end tests | Keep isolated unit tests with their owning module. |
| `datasets/` | Dataset manifests, references, splits, provenance and licenses | Keep private recordings and bulk data out of Git. |

## Resolving ownership questions

- **Shared or local data?** M01 owns shared payloads. Domain-specific protocols
  such as M12's capability interface stay with their owner and use those payloads.
- **Which replay?** M03 replays visual sources, M02 advances a virtual scene
  and M19 reconstructs a diagnostic event sequence. None may initiate live motion.
- **Which identity?** M05 associates observations over a stream. M07 decides
  how that evidence relates to a long-lived physical object.
- **Which action authority?** M17 checks who can request an action, M11 proposes
  steps, M13 evaluates safety, M14 coordinates execution and M12 supplies the
  skill interface. Only a selected robot adapter talks to the controller.

When ownership needs to change, identify affected contracts, consumers, tests
and paths. Propose a migration before moving existing work. Update this map
and the architecture together when the change is authorized.
