"""Nova Assistant entry lifecycle."""
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .const import DOMAIN, DEFAULTS, PLATFORMS
from .provider import Ollama
from .diagnostic_log import DiagnosticLog
from datetime import timedelta
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers import config_validation as cv

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

async def async_setup(hass, config):
    from .panel import async_setup_panel
    await async_setup_panel(hass)
    return True

async def async_setup_entry(hass, entry):
    options = {**DEFAULTS, **entry.data, **entry.options}
    entry.runtime_data = Ollama(async_get_clientsession(hass), options)
    entry.runtime_data.diagnostics=DiagnosticLog(hass,entry.entry_id,options)
    await entry.runtime_data.diagnostics.load()
    async def expire_diagnostics(_now):
        await entry.runtime_data.diagnostics.flush()
    entry.async_on_unload(async_track_time_interval(hass,expire_diagnostics,timedelta(hours=1)))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True

async def async_unload_entry(hass, entry):
    unloaded=await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.diagnostics.flush()
    return unloaded

async def async_remove_entry(hass,entry):
    await DiagnosticLog(hass,entry.entry_id,DEFAULTS).store.async_remove()
    from .approval_drafts import draft_store
    await draft_store(hass,entry.entry_id).remove()
    hass.data.get(f"{DOMAIN}.approval_drafts", {}).pop(entry.entry_id, None)
