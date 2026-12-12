# Nova Assistant

![Nova Assistant icon](custom_components/nova_assistant/brand/icon.png)

Local-first semantic intent routing for Home Assistant. **Development preview 0.1.0 — not yet a production release.** English and German routing and responses.

Nova turns free-form requests into validated IDs from an administrator-approved catalog. HA reads the source entities, calculates values and formats the reply without letting the language model invent readings. Existing native Assist commands remain the recommended first stage.

## Installation (only after runtime validation)

Add this repository as an Integration custom repository in the Home Assistant Marketplace/HACS, select a tested version, install and restart HA. Add Nova Assistant in Devices & Services. Enter your Ollama URL, then select discovered installed models. In the Nova sidebar, add explicitly approved read rules; select Nova Assistant as a conversation agent in a separate Assist pipeline and enable native handling first. Keep your existing pipeline as fallback. No personal IDs are bundled.

Default settings: Ollama local endpoint, 4B model, 4096 context, unlimited keep-alive, no device writes, no knowledge fallback until enabled. Model discovery checks installed tags on setup; it does not download models. For smaller models set the corresponding installed name. Both provider roles can use the same model to avoid duplicate residency.

## Example rules

Open Nova Assistant in the sidebar. Add from exposed entity suggestions, or use the structured rule editor (expert JSON mode is also available), then save. These are fictitious examples; replace IDs and units with your own.

```json
[
  {"id":"house_power","label":"Hausverbrauch","aliases":["What is our power use?","Wie viel Strom brauchen wir?"],"operation":"balance","entities":["sensor.grid_import","sensor.solar_power","sensor.grid_export"],"unit":"W","decimals":0},
  {"id":"price","label":"Strompreis","aliases":["Electricity price"],"operation":"read","entities":["sensor.electricity_price"],"factor":100,"unit":"ct/kWh","decimals":2},
  {"id":"weather_tomorrow","label":"Wetter morgen","aliases":["Tomorrow's weather"],"operation":"forecast","entities":["weather.home"],"period":"tomorrow"}
]
```

All sources must be Assist-exposed in the default exposure mode. If an internal source should not be exposed, choose Nova-only allowlist mode deliberately; HA user permissions still apply. Balance assumes no other unaccounted power sources/storage. Never label grid import as total consumption.

The test lab classifies up to 20 utterances per model without executing services. Select two installed models and optionally enter expected intent IDs per line (comma-separated for multiple ordered intents). Compare accuracy, errors and mean successful response time, then export a local JSON report. Both models may remain resident according to your keep-alive settings; ensure adequate VRAM. A simulation does not establish device execution correctness.

See [architecture and known limits](docs/ARCHITECTURE.md). This is an early development preview, not the complete planned assistant. Do not deploy on a production system until runtime tests pass.

## Development

Run `python -m unittest discover -s tests -v`, `python -m compileall -q custom_components`, and `node --check custom_components/nova_assistant/panel.js`. CI runs the same checks. Runtime and isolated Home Assistant setup are tested in CI with a mock Ollama endpoint. Real model classification quality and physical hardware require separate validation.

MIT license.

Marketplace custom-repository installs do not require inclusion in the public default catalog. Public catalog submission additionally requires repository metadata, including a GitHub description/topics and recognized license. The MIT file is in this repository. No catalog approval is claimed.
