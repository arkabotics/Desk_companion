# Virtual workbench rules

- M02 owns scenario state, a controllable clock, deterministic ordering for
  simultaneous events and seeded randomness. Record scenario version, seed,
  initial state and external inputs. Reset all state between runs.
- Separate hidden ground truth from emitted M01 observations. Model uncertainty,
  occlusion, movement and missing evidence. Expose truth only to evaluators.
- Script action outcomes independently of acknowledgements. Keep M12's mock
  adapter in `execution/adapters/mock/`. Exchange events through contracts so
  standalone M02 scenarios can run before M12 exists.
- Inject delays, duplicate and stale events, sensor loss, partial effects and
  conflicting observations. Compare replayed event order and final state with
  expected fixtures. Never connect scenario playback to a physical controller.
