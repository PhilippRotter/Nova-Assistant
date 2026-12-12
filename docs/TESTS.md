# Verification evidence

Verified code commit: `a06cb960fa10d409bc53d0554b1a6c40b59a6bbf`.

[GitHub Actions run 48981550111](https://github.com/PhilippRotter/Nova-Assistant/actions/runs/48981550111): all eight jobs successful.

- 14 pure Python unit tests, Python compilation, JavaScript syntax and JSON validation.
- 17 Home Assistant runtime tests on each of Core 2026.8 and 2026.12.
- Isolated real Home Assistant 2026.12 container with synthetic Ollama and Frigate endpoints: setup/options/reload, WebSocket administration, deterministic sensor read, invalid model result rejection, private diagnostics, one-shot confirmation, virtual-light state verification, replay and wrong-session rejection, bounded camera metadata filtering.
- Chromium mobile viewport: panel rendering, editing and saving rules, invalid JSON protection, scored two-model comparison with simulated backend.
- Custom repository layout and brand asset validation.
- Hassfest: no invalid integrations.
- HACS custom repository validation: 7/7 checks passed. Catalog-only topics, description and license recognition checks are explicitly excluded from this custom installation job. The MIT license file is included; full public catalog approval is not claimed.

The model and camera endpoints are synthetic test services. These tests are not evidence of actual Qwen 4B/2B classification performance or microphone-to-speaker latency, physical devices, or a completed installation on the user's Home Assistant. The documentation-only release preparation commit is rechecked by CI before merge.
