# Acceptance matrix

The first installable version delivers a local semantic router with explicit, safe rule execution. The original broader roadmap remains in scope for later development; installable does not mean all real-world or long-term features have been proven.

| Area | 0.1.0 status |
|---|---|
| Local model setup, structured classifier, deterministic state reads and calculations | Implemented; isolated runtime tested |
| Native Assist coexistence, model selection, configurable options | Implemented; site-specific pipeline setup pending |
| Entity permissions, aliases, explicit rules, ordinary control confirmation | Implemented; isolated HA virtual-light test passed |
| Sensors, energy, weather, calendar, light, climate, media, timer helpers, to-do | Implemented bounded operations; physical device checks pending |
| Scene/script/automation routines | Admin opt-in with expected-state verification; review actual indirect actions |
| Frigate | Bounded local event metadata; isolated mock API tested; live endpoint pending |
| Knowledge | Optional local model or trusted knowledge-only HA agent; no arbitrary tool access |
| Admin UI, rule import/export, test lab and two-model benchmark | Implemented; mobile browser regression passed |
| Diagnostics | Private bounded retention and optional text; isolated tests passed |
| Custom repository install | Manifest, brands, Hassfest and custom-repository HACS checks passed |
| Production deployment, spoken-language accuracy and real Qwen benchmark | Pending installation and supervised commissioning |
| Public default Marketplace catalog | Not submitted/certified; repository description, topics and license recognition are separate catalog checks |
| Broader roadmap | Camera image analysis, arbitrary media search, native client reminders, richer profiles, additional direct providers and transactional actions are not delivered in 0.1.0 |

See [test evidence](TESTS.md). Release gate for this controlled test version: all CI jobs successful on the exact code, existing HA installation untouched, and limitations disclosed. Do not enable household control before site-specific verification.
