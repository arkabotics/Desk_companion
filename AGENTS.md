# Desk Companion engineering instructions

Desk Companion is Arkabotics' local-first Physical AI companion for engineering
workbenches. Keep the cognitive architecture usable across a fixed arm, a rail
arm and other compatible platforms. Design for nontechnical users, reproducible
research and safe failure.

## Before and during every task

1. **Preflight.** Read this file and each applicable nested AGENTS.md from root
   to the files being changed. Nested guidance adds domain rules. Inspect the
   relevant source, module READMEs, branch, working tree and integration baseline.
   Preserve existing work, including untracked files.
2. **Scope.** Identify the problem, module IDs, milestone, interfaces, affected
   consumers, dependencies, assumptions and constraints. Consult the
   [architecture](docs/ARCHITECTURE.md), [ownership map](docs/MODULE_MAP.md),
   [roadmap](docs/ROADMAP.md) and [engineering standards](docs/ENGINEERING_STANDARDS.md).
3. **Plan substantial changes.** State scope, non-goals, decisions, expected
   files, tests, acceptance criteria and integration risks. Ask when a material
   architectural choice cannot be inferred safely.
4. **Implement only authorized work.** Follow existing conventions, preserve
   public interfaces and avoid unrelated refactors. Include meaningful tests,
   update affected documentation and record limitations.
5. **Verify.** Discover actual commands from repository configuration, scripts,
   CI and documentation. Run applicable unit, integration, lint, formatting,
   type, build and smoke checks. Include relevant safety and model evaluations.
   Inspect the complete diff, including staged and new files. Run
   `git diff --check` and check staged content when applicable. Never report an
   unexecuted check as passed.
6. **Hand off and stop.** Report the task, IDs and milestone, files, decisions,
   commands and observed results, limitations, risks, open questions and
   recommended next step. Wait for separate authorization before starting it.

## System boundaries

- Phase 1 is an independently testable modular monolith. Keep basic operation
  offline. Ordinary development and tests must work with fixtures, replay,
  synthetic data, mock sensors and virtual actions without hardware, ROS 2,
  physics simulation or independently deployed services.
- Use the canonical paths and one implementation owner per module. Never add a
  parallel `foundational/` tree. Report conflicts and propose a migration before
  moving or deleting existing work. Create files only as needed.
- Depend on stable interfaces. Document cross-module dependencies, prevent
  cycles and inject replaceable implementations for I/O, storage, inference,
  services and robots. Isolate Phase 2 dependencies from Phase 1 imports.
- Exchange shared data through versioned M01 contracts. Preserve provenance,
  freshness, units and frame semantics. Keep track IDs separate from persistent
  identities and historical evidence separate from current observations.
  Provide compatibility tests and a migration path for breaking changes.
- Establish reproducible baselines before optimization. Bound resource use,
  measure end-to-end behavior and report uncertainty. Never invent benchmark,
  acceleration, energy or safety claims.

## Non-negotiable controls

- Treat user input, model output and plans as proposals. Never let an LLM or
  frontend drive actuators. Require backend authorization, validated skills and
  parameters, supervisor clearance and ongoing monitoring. Respect protected
  objects and restricted zones. Fail closed on stale evidence or loss of
  required health or monitoring.
- Support cancellation, deadlines, bounded retries and safe failure handling.
  Never automatically resume hazardous work after restart. Verify the outcome
  before confirming workspace changes. Preserve enough redacted evidence to
  investigate failures. Software supervision cannot certify physical safety.
- Keep secrets out of Git, fixtures and logs. Obtain permission for cameras and
  microphones. Minimize sensitive retention, require authorization for private
  data egress and support backup, restoration and deletion. Record third-party
  software, dataset and model licenses and attribution.

## Git and release authority

Use `main` as the single integration branch. Work from a current baseline on
short-lived branches such as `feat/m01-data-contracts`, `fix/m01-validation`
or `docs/architecture`. Respect an existing task checkout. Avoid permanent
per-module branches. Prepare reviewable changes for a human.

Avoid destructive Git operations and force pushes. Require explicit authorization
for commits, pushes, merges, branch deletion, tags, releases, publication or
remote settings changes. Meeting milestone criteria alone grants no Git or
release authority.
