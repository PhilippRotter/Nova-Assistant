# Nova Assistant

Local-first semantic voice routing for Home Assistant. **0.1.5 – installierbare Testversion**, for supervised commissioning, not a production certification.

Requires Home Assistant Core 2026.8 or newer and a reachable Ollama instance for local classification. Native Assist remains the preferred route for existing device commands. Nova provides explicit, administrator-approved semantic rules and deterministic execution; the model cannot directly execute arbitrary HA services.

## Installation

See [German installation guide](docs/INSTALLATION_DE.md). Add this repository as a custom integration repository in Marketplace/HACS, download the default branch and restart Home Assistant. Add Nova Assistant under Devices & services, configure Ollama and use a separate Assist pipeline for testing. Keep control disabled until the read-only tests pass.

## Scope

- Local Ollama classification and optional separate knowledge model or trusted knowledge-only HA conversation agent.
- Sensor reads, calculations, weather, calendars, lights, climate, media controls, timer helpers, to-do lists and explicitly approved routines.
- Optional bounded Frigate event metadata queries; no image analysis.
- Admin rule editor, aliases, import/export, simulations, two-model benchmark and local diagnostics.
- Explicit permissions and one-shot confirmation for semantic ordinary controls.

See [architecture and limits](docs/ARCHITECTURE.md), [acceptance matrix](docs/REQUIREMENTS.md), [test evidence](docs/TESTS.md) and [changelog](CHANGELOG.md).

Real microphone, speaker, Ollama model quality and physical device tests must be completed on the installation site. No cloud service is required for the local path. Optional external knowledge agents are explicitly configured by the administrator. This repository contains no household-specific configuration.

MIT license.

The test lab forces model inference for comparison, even when an exact read alias could bypass it in normal use. Optional unload-after-request measures repeated cold starts (including the primary model if explicitly selected). Alternate benchmark models default to a 60-second keep-alive. The residency view reports Ollama's model allocation, not total GPU usage. Nova never stops unrelated models automatically.

## Entwicklungsfahrplan und Transparenz

[Deutscher Entwicklungsfahrplan](docs/ROADMAP_DE.md) · [Prompt-Vergleich](docs/PROMPT_BENCHMARK_DE.md)

Nova Assistant wird im Auftrag von Philipp Rotter mit maßgeblicher Unterstützung künstlicher Intelligenz (ChatGPT) entwickelt und gepflegt. Automatisierte Tests und praktische Inbetriebnahme dienen der Qualitätssicherung.
