"""Native setup and options forms."""
import logging
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import selector
from .const import DOMAIN, DEFAULTS
from .core import CONTROL_OPS, SCOPED_ONLY_OPS, parse_rules, validate_url
from .provider import Ollama
from .prompt_profiles import choices, validate_scoped_budget
from .frigate_auth import auth_ready, merge_login, dedicated_login_options

_LOGGER = logging.getLogger(__name__)

def fields(o, include_rules=False, models=None):
    schema={
        vol.Required("url",default=o["url"]):str,
        vol.Required("router_model",default=o["router_model"]):vol.In(models) if models else str,
        vol.Optional("router_prompt",default=o["router_prompt"]):vol.In(choices(o.get("prompt_profiles",[]))),
        vol.Required("knowledge_model",default=o["knowledge_model"]):vol.In(models) if models else str,
        vol.Required("context",default=o["context"]):vol.All(int,vol.Range(min=1024,max=32768)),
        vol.Required("keep_alive",default=o["keep_alive"]):vol.All(int,vol.Range(min=-1,max=86400)),
        vol.Required("timeout",default=o["timeout"]):vol.All(int,vol.Range(min=5,max=120)),
        vol.Required("max_routes",default=o["max_routes"]):vol.All(int,vol.Range(min=1,max=3)),
        vol.Required("history",default=o["history"]):vol.All(int,vol.Range(min=0,max=5)),
        vol.Required("allow_knowledge",default=o["allow_knowledge"]):bool,
        vol.Required("allow_control",default=o["allow_control"]):bool,
        vol.Required("exposure",default=o["exposure"]):vol.In(["assist","nova"]),
        vol.Optional("diagnostic_days",default=o["diagnostic_days"]):vol.All(int,vol.Range(min=0,max=30)),
        vol.Optional("diagnostic_text",default=o["diagnostic_text"]):bool,
        vol.Optional("knowledge_agent",default=o["knowledge_agent"]):str,
        vol.Optional("allow_routines",default=o["allow_routines"]):bool,
        vol.Optional("confirm_semantic_writes",default=o["confirm_semantic_writes"]):bool,
        vol.Optional("frigate_url",default=o["frigate_url"]):str,
        vol.Optional("frigate_username",default=o.get("frigate_username","")):str,
        vol.Optional("frigate_password"):selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
    }
    if include_rules:
        schema[vol.Required("rules",default=o["rules"])]=selector.ObjectSelector()
    return vol.Schema(schema)

async def validate(hass,options):
    if "approval_catalog" in options and options["allow_control"]:
        raise ValueError("Active catalog requires global control to stay disabled")
    validate_url(options["url"])
    if options["router_prompt"] not in choices(options.get("prompt_profiles",[])):
        raise ValueError("Invalid router prompt profile")
    if options["frigate_url"]:
        validate_url(options["frigate_url"])
    if (options.get("frigate_username") or options.get("frigate_password")) and not auth_ready(options):
        raise ValueError("Invalid Frigate authentication configuration")
    if options["knowledge_agent"]:
        from .knowledge import trusted_agent
        trusted_agent(hass,options["knowledge_agent"])
    omitted=SCOPED_ONLY_OPS | CONTROL_OPS if "approval_catalog" in options else SCOPED_ONLY_OPS
    rules={r.id:r for r in parse_rules(options.get("rules",[])) if r.enabled and r.operation not in omitted}
    validate_scoped_budget(options.get("prompt_profiles",[]),options["router_prompt"],rules,options["context"])
    provider=Ollama(async_get_clientsession(hass),options)
    models=await provider.models()
    if options["router_model"] not in models or (options["allow_knowledge"] and not options["knowledge_agent"] and options["knowledge_model"] not in models):
        raise ValueError("Selected model is not installed")

class ConfigFlow(config_entries.ConfigFlow,domain=DOMAIN):
    VERSION=1
    async def async_step_user(self,user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors={}
        url=(user_input or {}).get("url",DEFAULTS["url"])
        if user_input is not None:
            try:
                self._connection={**DEFAULTS,"url":validate_url(url)}
                self._models=sorted(set(await Ollama(async_get_clientsession(self.hass),self._connection).models()))
                if not self._models:
                    errors["base"]="no_models"
                else:
                    for key in ("router_model","knowledge_model"):
                        if self._connection[key] not in self._models:
                            self._connection[key]=self._models[0]
                    return await self.async_step_models()
            except Exception as err:
                _LOGGER.warning("Nova model discovery failed: %s",type(err).__name__)
                errors["base"]="cannot_connect"
        return self.async_show_form(step_id="user",data_schema=vol.Schema({vol.Required("url",default=url):str}),errors=errors)

    async def async_step_models(self,user_input=None):
        errors={}
        options={**self._connection,**(user_input or {})}
        if user_input is not None:
            try:
                # The connection chosen in the preceding step cannot be overridden here.
                options["url"]=self._connection["url"]
                await validate(self.hass,options)
            except Exception as err:
                _LOGGER.warning("Nova configuration validation failed: %s",type(err).__name__)
                errors["base"]="cannot_connect"
            else:
                return self.async_create_entry(title="Nova Assistant",data=options)
        schema=fields(options,models=self._models)
        return self.async_show_form(step_id="models",data_schema=vol.Schema({k:v for k,v in schema.schema.items() if k.schema!="url"}),errors=errors)
    @staticmethod
    def async_get_options_flow(config_entry):
        return NovaOptions()

class NovaOptions(config_entries.OptionsFlowWithReload):
    async def async_step_init(self,user_input=None):
        return self.async_show_menu(step_id="init",menu_options=["frigate","general"])

    async def async_step_frigate(self,user_input=None):
        options={**DEFAULTS,**self.config_entry.data,**self.config_entry.options}
        errors={}
        if user_input is not None:
            try:
                updated=dedicated_login_options(options,user_input)
            except ValueError:
                errors["base"]="invalid_frigate_login"
            else:
                return self.async_create_entry(title="",data=updated)
        shown={**options,**(user_input or {})}
        schema=vol.Schema({
            vol.Optional("frigate_url",default=shown["frigate_url"]):str,
            vol.Optional("frigate_username",default=shown["frigate_username"]):str,
            vol.Optional("frigate_password"):selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
        })
        return self.async_show_form(step_id="frigate",data_schema=schema,errors=errors)

    async def async_step_general(self,user_input=None):
        options={**DEFAULTS,**self.config_entry.data,**self.config_entry.options}
        errors={}
        if user_input is not None:
            snapshot=dict(self.config_entry.options)
            options=merge_login(options,user_input)
            try:
                await validate(self.hass,options)
                if snapshot!=dict(self.config_entry.options):
                    raise ValueError("Configuration changed; reopen options")
            except Exception as err:
                _LOGGER.warning('Nova configuration validation failed: %s',type(err).__name__)
                errors["base"]="cannot_connect"
            else:
                return self.async_create_entry(title="",data=options)
        return self.async_show_form(step_id="general",data_schema=fields(options,True),errors=errors)
