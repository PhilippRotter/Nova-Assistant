# Target requirements and release gates

The target is a universal local-first, modular Home Assistant voice assistant in German and English; Ollama first, other providers and optional cloud explicitly opt-in. The existing HA pipeline stays intact. The order native-first vs agent-first is a pipeline setting. Separate models for routing and knowledge, configurable knowledge/fallback agent, short session context. HA exposure intersection or Nova-only explicit allowlist, HA aliases plus local aliases, manual approval of suggested rules, user permissions and safety boundaries. No arbitrary service calls by an LLM. Read results deterministic; action confirmation only after verified HA state. Multi-intent execution must prevalidate and stop on failure; sensitive actions disabled by default.

All requested modules: energy/PV, generic sensors, weather, lighting/relative dimming, climate, multimedia, timers/reminders, to-do, vehicle, scenes/scripts, knowledge, Frigate, calendars. Native commands may be delegated when the HA pipeline is native-first, but document which functions are native vs Nova. No camera footage, private entity IDs, internal hosts, tokens, or real personal data committed.

Administration: native config flow plus modern responsive admin panel, simple/expert modes, guided setup with model discovery, entity suggestions, import/export, diagnostic retention and optional text, batch simulations, model comparisons, outcome scoring. Maintain translations, changelog, MIT, versioning, migration tests and docs. Changes in develop/PR, merge only when tests and acceptance gates pass. User installs via Marketplace after handoff; do not install or modify any live HA during development.

## Remaining release gates

- **Passed on commit 43fefed**: CI run 48978249205, 12 pure unit tests, 9 runtime API tests on each HA 2026.8 and 2026.12, and real disposable HA 2026.12 boot/config flow/entity/admin WS/save/reload/conversation with mock Ollama. Re-run on later commits. Native options flow and browser rendering still need more coverage.
- Verify with a real local Ollama model or clearly mark model-quality tests as pending until installation; mock model does not prove semantic accuracy.
- Test supported actions and permissions, missing sensor states, forecast errors, and unknown/malicious classifier output.
- Complete feature gap review against all requirements, update docs accurately, distinguish unavailable features instead of claiming full completion.
- Marketplace metadata/installation validation and packaging; no release or merge while required acceptance gates are unresolved.

See ARCHITECTURE.md for current scope and outstanding features. The branch is a development preview, not production-ready. PR #1 is draft. Guided setup discovers installed models; benchmark comparison supports expected intent IDs, accuracy, errors, latency and local JSON export. Validate on current CI head and in a browser before release. Important remaining work: optional trusted fallback agent, richer diagnostics/retention, safely verified scenes/scripts, Frigate event-specific module, and marketplace validation. No real LLM accuracy or physical device test yet; those must be clearly separated from mocked CI.

2026-12-12: Added persistent retention/optional text, knowledge-only alternate agent, verified admin-only routines, bounded Frigate metadata and calendar periods. These remain subject to current-head CI and security review. Full camera image analysis, arbitrary natural-language write commands, client reminders and browser validation remain separate gaps.

2026-12-12: Added local brand assets, category/connectivity manifest metadata, HACS/hassfest validator jobs, mobile browser smoke test, private diagnostics expiry and small UI safety fixes. Current-head CI required before handoff. Catalog-only GitHub repository metadata requirements (topics, description) may need owner input if connector cannot edit them.

Official HACS validator run 48981015635: information/issues/brands/archived/manifest/categories/hacsjson pass. Catalog metadata topics/description/license failed; license file exists in develop but GitHub repository license detection follows the default branch. The connector has no repository settings edit action. CI custom-repository check explicitly excludes those three catalog metadata checks, not install/package/manifest checks. This is not a claim of public catalog acceptance. Hassfest manifest ordering and browser runner compatibility corrected in next commit; rerun required.

Extended acceptance CI now includes actual native options flow, an isolated HA template light, one-shot confirmation/replay rejection, verified off command and mocked Frigate metadata filtering. Browser test selectors corrected. Current-head CI required.
