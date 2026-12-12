"""Native setup and options forms."""
import logging
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import selector
from .const import DOMAIN, DEFAULTS
from .core import parse_rules, validate_url
from .provider import Ollama

_LOGGER = logging.getLogger(__name__)

def fields(o, include_rules=False):
    schema={
        vol.Required("url",default=o["url"]):str,
        vol.Required("router_model",default=o["router_model"]):str,
        vol.Required("knowledge_model",default=o["knowledge_model"]):str,
        vol.Required("context",default=o["context"]):vol.All(int,vol.Range(min=1024,max=32768)),
        vol.Required("keep_alive",default=o["keep_alive"]):vol.All(int,vol.Range(min=-1,max=86400)),
        vol.Required("timeout",default=o["timeout"]):vol.All(int,vol.Range(min=5,max=120)),
        vol.Required("max_routes",default=o["max_routes"]):vol.All(int,vol.Range(min=1,max=3)),
        vol.Required("history",default=o["history"]):vol.All(int,vol.Range(min=0,max=5)),
        vol.Required("allow_knowledge",default=o["allow_knowledge"]):bool,
        vol.Required("allow_control",default=o["allow_control"]):bool,
        vol.Required("exposure",default=o["exposure"]):vol.In(["assist","nova"]),
    }
    if include_rules:
        schema[vol.Required("rules",default=o["rules"])]=selector.ObjectSelector()
    return vol.Schema(schema)

async def validate(hass,options):
    validate_url(options["url"])
    parse_rules(options.get("rules",[]))
    provider=Ollama(async_get_clientsession(hass),options)
    models=await provider.models()
    if options["router_model"] not in models or (options["allow_knowledge"] and options["knowledge_model"] not in models):
        raise ValueError("Selected model is not installed")

class ConfigFlow(config_entries.ConfigFlow,domain=DOMAIN):
    VERSION=1
    async def async_step_user(self,user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors={}
        defaults={**DEFAULTS,**(user_input or {})}
        if user_input is not None:
            try:
                await validate(self.hass,defaults)
            except Exception as err:
                _LOGGER.warning('Nova configuration validation failed: %s',type(err).__name__)
                errors["base"]="cannot_connect"
            else:
                return self.async_create_entry(title="Nova Assistant",data=defaults)
        return self.async_show_form(step_id="user",data_schema=fields(defaults),errors=errors)
    @staticmethod
    def async_get_options_flow(config_entry):
        return NovaOptions()

class NovaOptions(config_entries.OptionsFlowWithReload):
    async def async_step_init(self,user_input=None):
        options={**DEFAULTS,**self.config_entry.data,**self.config_entry.options}
        errors={}
        if user_input is not None:
            options.update(user_input)
            try:
                await validate(self.hass,options)
            except Exception as err:
                _LOGGER.warning('Nova configuration validation failed: %s',type(err).__name__)
                errors["base"]="cannot_connect"
            else:
                return self.async_create_entry(title="",data=options)
        return self.async_show_form(step_id="init",data_schema=fields(options,True),errors=errors)
