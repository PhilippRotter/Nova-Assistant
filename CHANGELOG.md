# Changelog

## 0.1.0 — development preview

- Structured Ollama intent classification, validated rule catalog and deterministic data reads.
- Native configuration flow, admin panel and classification simulation.
- Restricted opt-in device controls and state verification.
- Unit tests and CI scaffold. HA runtime tests pending; not production-ready.

- Structured rule editor, rule enable flags, versioned rule import/export and session diagnostics.
- Deterministic whole-command allowlist for write operations, independent of the LLM.
- HA runtime API smoke test matrix.

- Controlled relative dimming, media play/pause, timer helpers and to-do item creation; optional per-rule user allowlist and state age limit. Compound writes require exact configured clauses.

- Guided model discovery in setup; admin-only model discovery for the test lab, two-model classification benchmark with expected IDs, timing and local report export.

- Private local diagnostics with configurable retention and opt-in transcripts, aggregate diagnostics download and clear button; optional explicitly trusted separate knowledge-only agent.

- Verified admin-only scenes/scripts, Frigate event metadata and calendar periods.

- Session/user/device-bound, expiring one-shot confirmations for free-form ordinary controls; exact approved clauses retain immediate execution. Optional verified automations, mixed read/write clauses and fixed-placeholder read replies.
