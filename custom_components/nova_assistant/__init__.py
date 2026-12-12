"""Nova Assistant entry lifecycle."""
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .const import DOMAIN, DEFAULTS, PLATFORMS
from .provider import Ollama

async def async_setup(hass, config):
    from .panel import async_setup_panel
    await async_setup_panel(hass)
    return True

async def async_setup_entry(hass, entry):
    options = {**DEFAULTS, **entry.data, **entry.options}
    entry.runtime_data = Ollama(async_get_clientsession(hass), options)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True

async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
