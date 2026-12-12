# Architecture and safeguards

Native Assist remains the recommended fast path (enable Prefer handling commands locally in the HA pipeline). Unmatched utterances reach Nova's conversation entity. The Ollama adapter requests structured JSON with a finite catalog of approved rule IDs. Python independently validates every field and rejects unsupported IDs and out-of-range arguments; each compound write must independently match an explicitly approved whole command. State reads and formatting happen in HA, not in the model. The model never gets unrestricted services or raw sensor values. General knowledge is disabled by default; enabling it permits ordinary local model text without tools. Classification can still be wrong; validate each intended rule with the simulation lab. No unrestricted native-agent fallback is implemented.

Rules are explicit, administrator-approved objects. Assist mode additionally intersects every source with HA voice exposure; Nova mode uses the rule allowlist instead. Both modes check the authenticated HA user's entity permissions for every source before use. Anonymous callers fail closed; actual satellite user context must be checked after installation. Native Assist handles its own permissions independently when configured as the first stage.

The read operations are read (state or fixed safe attribute), sum, balance (import + generation - export, equal power units), forecast (daily, today/tomorrow), list (open to-do items) and events (next 24h). Writes are off by default and limited to explicit light on/off/absolute brightness, media volume/play/pause, thermostat target temperature, relative dimming, HA timer helpers and adding a to-do item. They require a deterministic whole-command allowlist (with an optional numeric slot), conservative imperative guard plus permissions and post-state verification. A reported state is not independent physical feedback. No locks, covers, security, arbitrary scripts or arbitrary service calls. Relative dimming uses a fixed administrator-defined step. Compound writes require ordered exact commands; they stop on failure without rollback. Mixed read/write requests and sensitive confirmation flows are not implemented. Camera status is readable only; no image access.

The catalog and recent user messages are sent to the configured Ollama endpoint, never automatically to a cloud service. The administrator chooses and trusts that server. Do not configure remote endpoints without considering privacy. HA's own conversation trace may retain content under its own settings. The integration logs only technical categories and timings. No telemetry.

## Verification gates

Pure unit tests and syntax checks are not equivalent to a Home Assistant load test. Before release, run the integration against the target HA Core version with a real or mocked Ollama server; verify setup/options reload, permission enforcement, websocket endpoints, conversation responses, satellite user context, native precedence and the full module matrix. Do not enable writes until device verification is tested on a non-production system.

## Roadmap

- Guided setup now discovers installed Ollama models before model selection. Structured rule editor, expert JSON mode and entity suggestions exist; browser coverage remains open.
- More provider adapters, separate fallback conversation agent and privacy controls.
- Broader semantic actions, sensitive confirmations and user/device profile UI; per-rule HA user IDs already supported.
- Client-native timer and reminders, arbitrary music selection and explicitly approved scripts/scenes; delegate supported standard commands to native Assist for now. HA timer helpers, media play/pause and to-do add are implemented.
- Frigate-specific event queries and local image analysis, calendar date selection.
- Persistent redacted statistics, retention settings and migration tests. Session statistics, versioned rule import/export and comparative benchmark scoring/export exist. Benchmark scores exact ordered intent IDs only, not action correctness or physical verification.
- HA integration/runtime tests and marketplace smoke test.

## Optional knowledge agent and diagnostic retention

Knowledge may optionally use a separate HA conversation entity that advertises no control capability, only for the knowledge classification; unknown or failed house queries never fall through. Selecting a trusted knowledge agent is an explicit opt-in and may send the user's question to its provider. Administrators must verify that the agent really has no tool access. Diagnostic records are stored in HA's private storage for a configurable 0–30 days (default 7, maximum 500 records). Optional conversation text is off by default; disabling it removes stored text on reload. Shareable HA diagnostics contains aggregate statistics only. Admin panel can clear retained diagnostics.

## Additional optional modules

Scenes/scripts are separately opt-in, administrator-only and require explicitly reviewed whole-command rules, one scene/script plus 1–4 readable verification entities and expected states. No variables supplied by the LLM. If all expected states already match, Nova skips the routine; otherwise it verifies the configured target states after execution. This does not prove all indirect effects of a script, so review every routine before enabling it. Camera event metadata uses the documented Frigate GET /api/events endpoint with one explicitly configured camera and an optional label; only the last matching event timestamp/label and a bounded result count are spoken. No images, sublabels, recognized plates or thumbnails are returned or forwarded to any model. The endpoint must be reachable over a trusted local network; never expose an unauthenticated API publicly. Non-admin camera queries require an explicit per-rule user allowlist. Calendar queries support today, tomorrow, next 24h and next 7d.

Ordinary semantic controls can request one-shot confirmation instead of requiring exact wording. Pending actions are bound to authenticated user, conversation and device, expire after 45 seconds, are consumed once, and are revalidated before execution. Exact approved commands are still preferred. Routines, timers and shopping-list writes retain strict command matching. Routines may explicitly invoke an administrator-reviewed automation with skip_condition=false. Mixed read/write plans need distinct clauses and unambiguous exact write matches. Fixed read reply templates permit only {label}, {value}, {unit}, {timestamp}; no Jinja or executable text.
