"""Shareable HA diagnostics: never include rule IDs, URLs, text or user IDs."""
async def async_get_config_entry_diagnostics(hass,entry):
    runtime=getattr(entry,"runtime_data",None)
    return {"statistics":runtime.diagnostics.summary() if runtime and runtime.diagnostics else {}}
