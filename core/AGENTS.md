# Core domain rules

- M01 owns shared schemas. Keep them importable without databases, vision
  libraries or runtime services. Test round trips, unknown versions, invalid
  fields and compatibility with recorded payloads.
- M07 owns physical identities. Scope track references to their source and
  session. Preserve identity history across occlusion, reassociation and
  restart. Record ambiguous matches without silently merging objects.
- Keep M08 project facts and ideas separate from M09 preferences and active
  context. A preference cannot override a safety restriction.
- M10 captures a consistent, versioned snapshot. Restore by diffing against
  fresh evidence and proposing actions. Never overwrite current physical facts
  with a snapshot. Report missing, moved, ambiguous and protected objects.
- Use the storage interfaces in `infrastructure/storage/` for M07, M08 and M10.
  Define atomic updates, replay behavior and conflict handling for each write.
  Test interrupted writes and reopening persisted state.
