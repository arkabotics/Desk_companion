# Infrastructure rules

- `storage/` owns storage ports and implementations shared by M07, M08 and
  M10. Keep domain decisions with their owners. Test transactional consistency,
  schema upgrades, interruption, deletion and backup recovery on disposable data.
- M18 isolates inference providers. Capture versions, operator support,
  precision, placement and fallback behavior. Compare outputs and resource use
  against a reproducible baseline before enabling a provider.
- M19 correlates redacted events across modules. Bound telemetry storage and
  queue growth. Report dropped events. Keep replay isolated from live dispatch.
  Place evaluation scenarios and runners in root `benchmarks/`.
- M20 records reproducible installation, startup, health checks, verified
  updates and rollback. Exercise offline startup, incompatible versions and
  interrupted upgrades. Preserve user data and leave hazardous actions paused.
  Ordinary users should never have to start services individually.
