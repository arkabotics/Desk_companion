# Application rules

- M15 handles voice capture and feedback. Request microphone permission,
  handle refusal and offer a nonvoice path. Send reusable interpretation to
  `intelligence/intent/`. Clarify ambiguous commands and confirm consequential
  actions in plain language.
- M16 supports phones, tablets, laptops and desktops. Provide guided onboarding,
  pairing, health and mode indicators, a readable workspace view, searchable
  object and project history, and an accessible cancel control during execution.
  Explain intended effects, pending verification, failures and safe next steps.
- Test keyboard and touch navigation, assistive labels, narrow screens and
  status cues independent of color. Keep mock, simulation and physical modes
  distinguishable even during errors and reconnects.
- M17 authenticates callers, enforces resource and action permissions on the
  backend, validates payloads and scopes pairing and sessions. Reject replayed
  or unauthorized commands. Test direct API calls as well as UI flows.
  Route voice and web requests through the same authorization boundary.
