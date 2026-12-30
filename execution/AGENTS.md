# Execution rules

- M13 checks each proposed action against permissions, capabilities, parameter
  bounds, current evidence, zones, object protections and component health.
  Bind clearance to the specific action, mode and relevant state. Invalidate
  it on material changes. Monitor in flight and support revocation.
- M14 owns sequencing and recovery. Correlate attempts, acknowledgement,
  completion and verification. Recheck clearance at dispatch. On cancellation,
  timeout or lost contact, inhibit dependent work and request a safe stop where
  supported. Record an unknown outcome when stopping cannot be confirmed.
- Reconcile uncertain effects before retry. Bound attempts and elapsed time.
  Never blindly repeat a non-idempotent action. On restart require fresh evidence
  and explicit authorization for hazardous work.
- Implement M12 ports under `adapters/mock/`, `adapters/simulation/` and
  `adapters/ros2/`. Select the mode explicitly. Never fall through to hardware.
  Exercise the same contract suite across supported adapters.
- Inject stale evidence, denied actions, lost acknowledgements, duplicate
  responses, disconnects and supervisor loss. Assert zero dispatch on denial,
  safe interruption behavior and no false success.
