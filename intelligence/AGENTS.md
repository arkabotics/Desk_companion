# Intelligence rules

- Keep M15's reusable interpretation in `intent/`. Produce structured intents
  with arguments, unresolved references and confidence. Clarify ambiguous
  targets before action. Treat generated text as untrusted data.
- M11 consumes explicit context and world revisions. Record assumptions,
  preconditions, expected effects and verification criteria per step. Bound
  planning effort, specify tie-breaking and test repeatability with fixed inputs.
  Return an explicit unsatisfied goal when planning fails.
- M12 owns skill definitions and capability interfaces in `skill_registry/`.
  Declare typed parameter ranges, units, supported modes, cancellation and
  failure semantics. Filter plans by available capabilities. Keep controller
  imports, dispatch and mock implementations in execution.
- Test unreachable goals, inconsistent constraints, unsupported skills and
  changed world revisions. A plan carries no permission to move.
