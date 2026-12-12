"""Admin-only frontend. Configuration stays in Home Assistant."""
from pathlib import Path
import voluptuous as vol
from homeassistant.components import websocket_api, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
from .const import DOMAIN, DEFAULTS
from .core import parse_rules, READ_DOMAINS
from .routing_prompt import PROFILES

async def async_setup_panel(hass):
    integration = await async_get_integration(hass, DOMAIN)
    module_url = f"/nova_assistant/panel-{integration.version}.js"
    await hass.http.async_register_static_paths([StaticPathConfig(module_url,str(Path(__file__).parent/"panel.js"),False)])
    await panel_custom.async_register_panel(hass,webcomponent_name="nova-assistant-panel",frontend_url_path="nova-assistant",sidebar_title="Nova Assistant",sidebar_icon="mdi:robot-outline",module_url=module_url,require_admin=True,config={},config_panel_domain=DOMAIN)
    websocket_api.async_register_command(hass,ws_get)
    websocket_api.async_register_command(hass,ws_save)
    websocket_api.async_register_command(hass,ws_test)
    websocket_api.async_register_command(hass,ws_models)
    websocket_api.async_register_command(hass,ws_running)
    websocket_api.async_register_command(hass,ws_clear_diagnostics)

def explicit_aliases(row):
    """Registry aliases may include ComputedNameType sentinels, not strings."""
    return sorted({a for a in (row.aliases or ()) if isinstance(a,str) and a.strip()}) if row else []

def entry_for(hass):
    entries=hass.config_entries.async_entries(DOMAIN)
    return entries[0] if entries else None

@websocket_api.websocket_command({"type":"nova_assistant/get"})
@websocket_api.async_response
async def ws_get(hass,connection,message):
    if not connection.user.is_admin:
        connection.send_error(message["id"],"unauthorized","Admin required")
        return
    entry=entry_for(hass)
    if not entry:
        connection.send_error(message["id"],"not_configured","Configure integration first")
        return
    registry=er.async_get(hass)
    entities=[]
    for state in hass.states.async_all():
        if state.domain not in READ_DOMAINS or not connection.user.permissions.check_entity(state.entity_id,"read"):
            continue
        row=registry.async_get(state.entity_id)
        entities.append({"id":state.entity_id,"label":state.name,"aliases":explicit_aliases(row),"exposed":async_should_expose(hass,"conversation",state.entity_id)})
    connection.send_result(message["id"],{"options":{**DEFAULTS,**entry.data,**entry.options},"entities":entities,"stats":entry.runtime_data.diagnostics.snapshot() if getattr(entry,"runtime_data",None) else []})

@websocket_api.websocket_command({"type":"nova_assistant/save",vol.Required("rules"):list})
@websocket_api.async_response
async def ws_save(hass,connection,message):
    if not connection.user.is_admin:
        connection.send_error(message["id"],"unauthorized","Admin required")
        return
    entry=entry_for(hass)
    if not entry:
        connection.send_error(message["id"],"not_configured","Configure integration first")
        return
    try:
        rules=parse_rules(message["rules"])
        if any(hass.states.get(e) is None for r in rules for e in r.entities):
            raise ValueError("Missing entity")
        options={**DEFAULTS,**entry.data,**entry.options,"rules":message["rules"]}
        previous=dict(entry.options)
        hass.config_entries.async_update_entry(entry,options=options)
        if not await hass.config_entries.async_reload(entry.entry_id):
            hass.config_entries.async_update_entry(entry,options=previous)
            await hass.config_entries.async_reload(entry.entry_id)
            raise ValueError("Reload failed")
    except Exception:
        connection.send_error(message["id"],"invalid_config","Invalid rules or reload failed")
        return
    connection.send_result(message["id"],{})

@websocket_api.websocket_command({"type":"nova_assistant/test",vol.Required("text"):str,vol.Optional("model"):str,vol.Optional("keep_alive"):vol.All(int,vol.Range(min=0,max=86400)),vol.Optional("force_model",default=True):bool,vol.Optional("prompt_profile"):vol.In(PROFILES)})
@websocket_api.async_response
async def ws_test(hass,connection,message):
    if not connection.user.is_admin:
        connection.send_error(message["id"],"unauthorized","Admin required")
        return
    entry=entry_for(hass)
    if not entry or not hasattr(entry,"runtime_data"):
        connection.send_error(message["id"],"not_loaded","Configure integration first")
        return
    from homeassistant.core import Context
    from .executor import eligible
    from .provider import Ollama
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    import time
    import asyncio
    from .core import Invalid
    from aiohttp import ClientError
    options={**DEFAULTS,**entry.data,**entry.options}
    start=time.monotonic()
    provider=None
    try:
        provider=Ollama(async_get_clientsession(hass),options)
        if "model" in message:
            if message["model"] not in await provider.models():
                raise ValueError("Model not installed")
            provider.options={**options,"router_model":message["model"]}
        # Alternate benchmark models must not stay resident indefinitely by default.
        if message.get("model",options["router_model"])!=options["router_model"]:
            provider.options={**provider.options,"keep_alive":60}
        if "prompt_profile" in message:
            provider.options={**provider.options,"router_prompt":message["prompt_profile"]}
        if "keep_alive" in message:
            provider.options={**provider.options,"keep_alive":message["keep_alive"]}
        rules=await eligible(hass,Context(user_id=connection.user.id),parse_rules(options["rules"]),options)
        start=time.monotonic()
        result=await provider.classify(message["text"],rules,force_model=message.get("force_model",True))
        connection.send_result(message["id"],{"plan":result,"seconds":round(time.monotonic()-start,3),"simulation":True,"metrics":provider.last_metrics})
    except Exception as err:
        code="timeout" if isinstance(err,TimeoutError) else "invalid_output" if isinstance(err,Invalid) else "connection_error" if isinstance(err,ClientError) else "test_failed"
        # Only safe error categories, never raw model text or credentials.
        reasons={
            "Invalid JSON":"json",
            "Invalid model response":"response",
            "Empty model response":"empty",
            "Unexpected model output":"object",
            "Invalid route count":"count",
            "Unexpected route fields":"fields",
            "Duplicate or invalid route":"duplicate",
            "Fallback must stand alone":"mixed_fallback",
            "Unknown route":"unknown_id",
            "Unexpected value":"value",
            "Numeric value required":"numeric",
            "Value outside permitted bounds":"bounds",
            "Intent catalog exceeds the configured context budget":"context_budget",
        }
        detail=reasons.get(str(err),"other") if code=="invalid_output" else ""
        connection.send_error(message["id"],code,"Classification failed ("+code+(" / "+detail if detail else "")+"); no actions executed")

@websocket_api.websocket_command({"type":"nova_assistant/models"})
@websocket_api.async_response
async def ws_models(hass,connection,message):
    if not connection.user.is_admin:
        connection.send_error(message["id"],"unauthorized","Admin required")
        return
    entry=entry_for(hass)
    if not entry or not getattr(entry,"runtime_data",None):
        connection.send_error(message["id"],"not_loaded","Configure integration first")
        return
    try:
        models=sorted(set(await entry.runtime_data.models()))
        connection.send_result(message["id"],{"models":models})
    except Exception:
        connection.send_error(message["id"],"models_unavailable","Model discovery failed")

@websocket_api.websocket_command({"type":"nova_assistant/clear_diagnostics"})
@websocket_api.async_response
async def ws_clear_diagnostics(hass,connection,message):
    if not connection.user.is_admin:
        connection.send_error(message["id"],"unauthorized","Admin required")
        return
    entry=entry_for(hass)
    if not entry or not getattr(entry,"runtime_data",None):
        connection.send_error(message["id"],"not_loaded","Configure integration first")
        return
    await entry.runtime_data.diagnostics.clear()
    connection.send_result(message["id"],{})

@websocket_api.websocket_command({"type":"nova_assistant/running_models"})
@websocket_api.async_response
async def ws_running(hass,connection,message):
    if not connection.user.is_admin:
        connection.send_error(message["id"],"unauthorized","Admin required")
        return
    entry=entry_for(hass)
    if not entry or not getattr(entry,"runtime_data",None):
        connection.send_error(message["id"],"not_loaded","Configure integration first")
        return
    try:
        connection.send_result(message["id"],{"models":await entry.runtime_data.running_models()})
    except Exception:
        connection.send_error(message["id"],"models_unavailable","Model residency query failed")
