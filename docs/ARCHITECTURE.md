# Architecture – 0.1.0

## Routing and execution

A separate Home Assistant conversation agent classifies requests using Ollama structured JSON. The approved rule catalog maps identifiers to bounded operations and explicit entity lists. Live values are fetched by the deterministic executor, not supplied to the classifier. Invalid or unavailable values produce an error rather than a fabricated measurement.

Native Assist can remain preferred in the pipeline. Nova has its own optional short conversation history, model settings and explicit knowledge handling. Unknown household requests must not silently become knowledge queries. General knowledge is disabled by default; administrators may enable a separate Ollama knowledge model or an explicitly trusted HA knowledge conversation agent without advertised control features. Third-party agents need independent review; they may use a cloud provider.

The reusable semantic contract separates local name binding and bounded candidate selection from domain adapters and authorization. A model can select a locally prepared typed candidate or reject it; it cannot supply an entity ID or introduce additional parameter fields. The lighting adapter retains its independent device, policy, evidence and confirmation checks. This foundation does not enable any new device class.

## Security

Read and control permissions are checked separately using the authenticated HA context and approved rules; optional per-rule user restrictions apply. The administrator chooses Assist-exposed intersection or an explicit Nova allowlist. Unauthenticated requests fail closed. Control is disabled by default. Exact approved commands can execute directly; ordinary semantic control otherwise requires confirmation bound to user, device and session, expiring after 45 seconds. The pending action is consumed once and revalidated. Arbitrary services, locks, garage doors and alarm control are not model operations.

Admin-approved scene, script and automation routines require an explicit expected state; automation conditions are respected. This does not prove all indirect effects are safe; administrators must review routines. Multi-operation commands are not transactional: execution stops on failure, without rollback.

## Modules

Sensor read, sum and grid/PV balance; unit conversion and rounding; weather forecast; calendar events; lights and relative dimming; media play/pause and volume; temperature; existing timer helper start/cancel; to-do items; approved routines. Frigate queries use a configured trusted local endpoint, explicit camera and bounded event metadata, not images, thumbnails, plate or identity sublabels. Do not expose unauthenticated Frigate APIs publicly.

## Configuration and diagnostics

Native setup discovers existing Ollama models. The admin panel provides rule editing, aliases, search, fixed response templates, rule import/export, simulation and model comparison. Diagnostics are bounded, local, configurable (0–30 days), and conversation text is opt-in. Exported HA diagnostics are aggregate. Ollama keep-alive can retain models in memory; benchmark resource use must be monitored.

## Remaining work

Physical voice pipeline, local model accuracy/latency, household-specific configuration and real device verification are commissioning work. Native client timers/reminders and arbitrary music search remain delegated to supported HA integrations; Nova does not implement these from scratch. No camera vision, automatic expansion to all devices, or separate direct provider adapters beyond Ollama. More sophisticated device profiles, flexible multi-device actions and full transactional execution are future enhancements.
