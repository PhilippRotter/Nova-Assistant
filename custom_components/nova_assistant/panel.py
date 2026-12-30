"""Admin-only frontend. Configuration stays in Home Assistant."""
from pathlib import Path
import voluptuous as vol
from homeassistant.components import websocket_api, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
from .const import DOMAIN, DEFAULTS
from .core import parse_rules, READ_DOMAINS, MODULE_EXTRA_DOMAINS, CONTROL_OPS, DEVICE_READ_DOMAINS
from .approvals import NATIVE_GUARDS, device_command_granted
from .prompt_profiles import catalog as profile_catalog, choices as profile_choices, create_revision, export_profile, import_profile, resolve, revision_heads, change_status
from .core import Invalid
from .feedback import rules_digest, propose_read_alias
from .light_benchmark import ALL_CASES
from .language_benchmark import CASES as LANGUAGE_CASES

async def async_setup_panel(hass):
    integration = await async_get_integration(hass, DOMAIN)
    module_url = f"/nova_assistant/panel-{integration.version}.js"
    await hass.http.async_register_static_paths([StaticPathConfig(module_url,str(Path(__file__).parent/"panel.js"),False)])
    # Keep the native config-entry options dialog reachable via its gear icon.
    # The independent sidebar panel is still available to administrators.
    await panel_custom.async_register_panel(hass,webcomponent_name="nova-assistant-panel",frontend_url_path="nova-assistant",sidebar_title="Nova Assistant",sidebar_icon="mdi:robot-outline",module_url=module_url,require_admin=True,config={})
    websocket_api.async_register_command(hass,ws_get)
    websocket_api.async_register_command(hass,ws_save)
    websocket_api.async_register_command(hass,ws_test)
    websocket_api.async_register_command(hass,ws_planning_benchmark)
    websocket_api.async_register_command(hass,ws_device_command_preview)
    websocket_api.async_register_command(hass,ws_light_pilot_status)
    websocket_api.async_register_command(hass,ws_light_pilot_preview)
    websocket_api.async_register_command(hass,ws_light_pilot_arm)
    websocket_api.async_register_command(hass,ws_light_pilot_disarm)
    websocket_api.async_register_command(hass,ws_semantic_light_mode)
    websocket_api.async_register_command(hass,ws_semantic_light_preview)
    websocket_api.async_register_command(hass,ws_light_benchmark)
    websocket_api.async_register_command(hass,ws_language_benchmark)
    websocket_api.async_register_command(hass,ws_light_regular_status)
    websocket_api.async_register_command(hass,ws_light_regular_save)
    websocket_api.async_register_command(hass,ws_light_inventory)
    websocket_api.async_register_command(hass,ws_light_wrapper_preview)
    websocket_api.async_register_command(hass,ws_light_wrapper_save)
    websocket_api.async_register_command(hass,ws_light_wrapper_revoke)
    websocket_api.async_register_command(hass,ws_models)
    websocket_api.async_register_command(hass,ws_running)
    websocket_api.async_register_command(hass,ws_clear_diagnostics)
    websocket_api.async_register_command(hass,ws_review_diagnostic)
    websocket_api.async_register_command(hass,ws_preview_learning)
    websocket_api.async_register_command(hass,ws_profiles)
    websocket_api.async_register_command(hass,ws_profile_save)
    websocket_api.async_register_command(hass,ws_profile_export)
    websocket_api.async_register_command(hass,ws_profile_import)
    websocket_api.async_register_command(hass,ws_profile_activate)
    websocket_api.async_register_command(hass,ws_profile_status)
    websocket_api.async_register_command(hass,ws_history_preview)
    websocket_api.async_register_command(hass,ws_quality_snapshot)
    websocket_api.async_register_command(hass,ws_approval_preview)
    websocket_api.async_register_command(hass,ws_approval_draft_get)
    websocket_api.async_register_command(hass,ws_approval_draft_save)
    websocket_api.async_register_command(hass,ws_approval_draft_clear)
    websocket_api.async_register_command(hass,ws_dynamic_preview)
    websocket_api.async_register_command(hass,ws_approval_active_get)
    websocket_api.async_register_command(hass,ws_read_area_rebind)
    websocket_api.async_register_command(hass,ws_shopping_activate)
    websocket_api.async_register_command(hass,ws_shopping_telegram)
    websocket_api.async_register_command(hass,ws_approval_activate)
    websocket_api.async_register_command(hass,ws_approval_suspend)
    websocket_api.async_register_command(hass,ws_approval_revoke)
    websocket_api.async_register_command(hass,ws_approval_suggestions)

def explicit_aliases(row):
    """Registry aliases may include ComputedNameType sentinels, not strings."""
    return sorted({a for a in (row.aliases or ()) if isinstance(a,str) and a.strip()}) if row else []

def validate_sources(hass,rules):
    """Missing live state is not a typo when an enabled registry entry exists.

    Do not relax the existing live-state requirement for any control rule.
    Runtime permissions and availability checks remain mandatory.
    """
    registry=er.async_get(hass)
    for rule in rules:
        for eid in rule.required_entities:
            row=registry.async_get(eid)
            if row is not None and row.disabled_by is not None:
                raise Invalid("Disabled entity")
            if hass.states.get(eid) is None:
                if rule.operation in CONTROL_OPS or row is None:
                    raise Invalid("Missing entity")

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
    configured={eid for rule in parse_rules(profile_options(entry)["rules"]) for eid in rule.required_entities}
    entities=[]
    for state in hass.states.async_all():
        if (state.domain not in (READ_DOMAINS | MODULE_EXTRA_DOMAINS) and state.entity_id not in configured) or not connection.user.permissions.check_entity(state.entity_id,"read"):
            continue
        row=registry.async_get(state.entity_id)
        entities.append({"id":state.entity_id,"label":state.name,"aliases":explicit_aliases(row),"exposed":async_should_expose(hass,"conversation",state.entity_id)})
    # Show already configured, registered sources even when they have no live state.
    # This is admin-only metadata, not a new Assist exposure.
    present={e["id"] for e in entities}
    for rule in parse_rules(profile_options(entry)["rules"]):
        for eid in rule.required_entities:
            if eid in present or not connection.user.permissions.check_entity(eid,"read"):
                continue
            row=registry.async_get(eid)
            if row is not None:
                entities.append({"id":eid,"label":row.name or row.original_name or eid,
                    "aliases":explicit_aliases(row),"exposed":async_should_expose(hass,"conversation",eid),
                    "missing_state":True,"disabled":row.disabled_by is not None})
                present.add(eid)
    from .frigate_auth import public_options
    connection.send_result(message["id"],{"options":public_options({**DEFAULTS,**entry.data,**entry.options}),"entities":entities,"rules_sha256":rules_digest(profile_options(entry)["rules"]),"stats":entry.runtime_data.diagnostics.snapshot() if getattr(entry,"runtime_data",None) else []})

@websocket_api.websocket_command({"type":"nova_assistant/save",vol.Required("rules"):list,vol.Optional("expected_rules_sha256"):str})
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
        validate_sources(hass,rules)
        current=profile_options(entry)
        if "expected_rules_sha256" in message and rules_digest(current["rules"])!=message["expected_rules_sha256"]:
            connection.send_error(message["id"],"conflict","Rules changed; reload and review")
            return
        options={**current,"rules":message["rules"]}
        previous=dict(entry.options)
        hass.config_entries.async_update_entry(entry,options=options)
        if not await hass.config_entries.async_reload(entry.entry_id):
            # Never restore a stale permission snapshot over a newer change.
            if dict(entry.options)==options:
                hass.config_entries.async_update_entry(entry,options=previous)
                await hass.config_entries.async_reload(entry.entry_id)
            raise ValueError("Reload failed")
    except Exception:
        connection.send_error(message["id"],"invalid_config","Invalid rules or reload failed")
        return
    connection.send_result(message["id"],{"rules_sha256":rules_digest(message["rules"])})

@websocket_api.websocket_command({
    "type":"nova_assistant/planning_benchmark",
    vol.Required("cases"):vol.All(list,vol.Length(min=1,max=20)),
    vol.Optional("prompt_profile"):vol.All(str,vol.Length(max=80)),
})
@websocket_api.async_response
async def ws_planning_benchmark(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry is None:
        return
    from homeassistant.core import Context
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    from .planning_benchmark import run, validate_cases
    from .provider import Ollama

    options=profile_options(entry)
    try:
        cases=message["cases"]
        validate_cases(cases)
        rules=parse_rules(options["rules"])
        if "approval_catalog" not in options:
            raise Invalid("An active approval catalog is required")
        profile=message.get("prompt_profile",options["router_prompt"])
        if profile not in profile_choices(options["prompt_profiles"]):
            raise Invalid("Unknown prompt profile")
        provider=Ollama(async_get_clientsession(hass),{**options,"router_prompt":profile},
                        chat_lock=entry.runtime_data.chat_lock)
        result=await run(hass,provider,Context(user_id=connection.user.id),options,rules,cases,entry=entry)
    except Invalid:
        connection.send_error(message["id"],"invalid_benchmark","Invalid benchmark input or configuration")
        return
    connection.send_result(message["id"],result)


@websocket_api.websocket_command({"type":"nova_assistant/test",vol.Required("text"):str,vol.Optional("model"):str,vol.Optional("keep_alive"):vol.All(int,vol.Range(min=0,max=86400)),vol.Optional("force_model",default=True):bool,vol.Optional("repetitions",default=1):vol.All(int,vol.Range(min=1,max=3)),vol.Optional("prompt_profile"):vol.All(str,vol.Length(max=80))})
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
        provider=Ollama(async_get_clientsession(hass),options,chat_lock=entry.runtime_data.chat_lock)
        if "model" in message:
            if message["model"] not in await provider.models():
                raise ValueError("Model not installed")
            provider.options={**options,"router_model":message["model"]}
        # Alternate benchmark models must not stay resident indefinitely by default.
        if message.get("model",options["router_model"])!=options["router_model"]:
            provider.options={**provider.options,"keep_alive":60}
        if "prompt_profile" in message:
            if message["prompt_profile"] not in profile_choices(options["prompt_profiles"]):
                raise Invalid("Unknown prompt profile")
            provider.options={**provider.options,"router_prompt":message["prompt_profile"]}
        if "keep_alive" in message:
            provider.options={**provider.options,"keep_alive":message["keep_alive"]}
        configured=parse_rules(options["rules"])
        module_configured={r.id:r for r in configured if r.enabled or r.module}
        rules=await eligible(hass,Context(user_id=connection.user.id),configured,options)
        from .core import module_aware_history, exact_read, module_scope
        from .followups import is_followup, is_aggregation_reply, missing_room, known_room_reply
        from .light_pilot import command as light_command
        from .dynamic_access import profiles
        from homeassistant.util import dt as dt_util
        samples=[]
        for _ in range(message.get("repetitions",1)):
            start=time.monotonic()
            history_rules={r.id:r for r in configured if r.enabled} if "approval_catalog" in options else rules
            historical=None if message.get("force_model",True) else module_aware_history(message["text"],module_configured,history_rules,dt_util.now())
            text=message["text"]
            explicit=exact_read(text,history_rules) or module_scope(text,module_configured) is not None
            if "approval_catalog" in options and not message.get("force_model",True) and light_command(text) is not None:
                result=[("unknown",None)]
                metrics={"source":"light_pilot"}
            elif ("approval_catalog" in options and not message.get("force_model",True)
                    and (is_followup(text) or is_aggregation_reply(text)
                         or (not explicit and (missing_room(text) or known_room_reply(text,profiles(hass)))))):
                result=[("unknown",None)]
                metrics={"source":"followup_unresolved"}
            elif historical is not None:
                result=[(historical.route,None)] if historical.window and historical.route in rules else [("unknown",None)]
                metrics={"source":"history"}
            else:
                result=await provider.classify(message["text"],rules,force_model=message.get("force_model",True),configured_rules=module_configured)
                metrics=dict(provider.last_metrics)
            samples.append({"plan":result,"seconds":round(time.monotonic()-start,3),"metrics":metrics})
        # Same temporary provider for repetitions; never warm the live intent cache.
        payload={**samples[-1],"simulation":True}
        if len(samples)>1:
            payload["samples"]=samples
        connection.send_result(message["id"],payload)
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
        if code=="timeout" and provider and provider.last_metrics.get("timeout_phase") in ("queue","headers","body"):
            detail=provider.last_metrics["timeout_phase"]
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

@websocket_api.websocket_command({"type":"nova_assistant/review_diagnostic",vol.Required("record_id"):vol.All(str,vol.Length(min=32,max=32)),vol.Required("verdict"):vol.In(["correct","incorrect","uncertain","clear"]),vol.Optional("expected_route"):vol.Any(None,str)})
@websocket_api.async_response
async def ws_review_diagnostic(hass,connection,message):
    if not connection.user.is_admin:
        connection.send_error(message["id"],"unauthorized","Admin required")
        return
    entry=entry_for(hass)
    if not entry or not getattr(entry,"runtime_data",None):
        connection.send_error(message["id"],"not_loaded","Configure integration first")
        return
    from homeassistant.core import Context
    from .executor import eligible
    from .core import CONTROL_OPS
    try:
        options={**DEFAULTS,**entry.data,**entry.options}
        rules=await eligible(hass,Context(user_id=connection.user.id),parse_rules(options["rules"]),options)
        read_ids={rid for rid,rule in rules.items() if rule.operation not in CONTROL_OPS}
        await entry.runtime_data.diagnostics.review(message["record_id"],message["verdict"],message.get("expected_route"),read_ids)
    except Invalid:
        connection.send_error(message["id"],"invalid_review","Record missing or invalid correction")
        return
    connection.send_result(message["id"],{})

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

# Profile operations deliberately contain no await between reading and committing
# the configuration. Revision IDs remain immutable, including during benchmarks.
def profile_entry(hass,connection,message):
    if not connection.user.is_admin:
        connection.send_error(message["id"],"unauthorized","Admin required")
        return None
    entry=entry_for(hass)
    if not entry or not getattr(entry,"runtime_data",None):
        connection.send_error(message["id"],"not_loaded","Configure integration first")
        return None
    return entry

def profile_options(entry):
    return {**DEFAULTS,**entry.data,**entry.options}

def profile_response(options):
    return {"active":options["router_prompt"],"profiles":profile_catalog(options["prompt_profiles"]),"revision_heads":revision_heads(options["prompt_profiles"])}

def commit_profile_options(hass,entry,options):
    # HA owns persistent config-entry storage. No .storage access, no HA restart.
    hass.config_entries.async_update_entry(entry,options=options)
    entry.runtime_data.options=options

def profile_error(connection,message,err):
    code="conflict" if isinstance(err,Invalid) and str(err)=="Profile revision conflict" else "invalid_profile"
    connection.send_error(message["id"],code,"Profile operation rejected")

@websocket_api.websocket_command({"type":"nova_assistant/profiles"})
@websocket_api.async_response
async def ws_profiles(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry:
        try:
            connection.send_result(message["id"],profile_response(profile_options(entry)))
        except Exception as err:
            profile_error(connection,message,err)

@websocket_api.websocket_command({"type":"nova_assistant/profile_save",vol.Required("slug"):str,vol.Required("name"):str,vol.Required("instructions"):str,vol.Required("expected_revision"):int})
@websocket_api.async_response
async def ws_profile_save(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    try:
        options=profile_options(entry)
        records,ref=create_revision(options["prompt_profiles"],message["slug"],message["name"],message["instructions"],message["expected_revision"])
        options["prompt_profiles"]=records
        commit_profile_options(hass,entry,options)
        connection.send_result(message["id"],{**profile_response(options),"saved":ref})
    except Exception as err:
        profile_error(connection,message,err)

@websocket_api.websocket_command({"type":"nova_assistant/profile_export",vol.Required("profile"):str})
@websocket_api.async_response
async def ws_profile_export(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry:
        try:
            connection.send_result(message["id"],export_profile(profile_options(entry)["prompt_profiles"],message["profile"]))
        except Exception as err:
            profile_error(connection,message,err)

@websocket_api.websocket_command({"type":"nova_assistant/profile_import",vol.Required("payload"):dict,vol.Required("slug"):str,vol.Required("expected_revision"):int})
@websocket_api.async_response
async def ws_profile_import(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    try:
        options=profile_options(entry)
        records,ref=import_profile(options["prompt_profiles"],message["payload"],message["slug"],message["expected_revision"])
        options["prompt_profiles"]=records
        commit_profile_options(hass,entry,options)
        connection.send_result(message["id"],{**profile_response(options),"saved":ref})
    except Exception as err:
        profile_error(connection,message,err)

@websocket_api.websocket_command({"type":"nova_assistant/profile_activate",vol.Required("profile"):str,vol.Required("expected_active"):str})
@websocket_api.async_response
async def ws_profile_activate(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    try:
        options=profile_options(entry)
        if options["router_prompt"]!=message["expected_active"]:
            raise Invalid("Profile revision conflict")
        rules={r.id:r for r in parse_rules(options["rules"]) if r.enabled}
        from .prompt_profiles import validate_scoped_budget
        validate_scoped_budget(options["prompt_profiles"],message["profile"],rules,options["context"])
        options["router_prompt"]=message["profile"]
        commit_profile_options(hass,entry,options)
        # Clear outstanding confirmations when switching classification policy.
        from .confirmation import Pending
        entry.runtime_data.pending=Pending()
        entry.runtime_data.clear_cache()
        connection.send_result(message["id"],profile_response(options))
    except Exception as err:
        profile_error(connection,message,err)

@websocket_api.websocket_command({"type":"nova_assistant/profile_status",vol.Required("profile"):str,vol.Required("action"):vol.In(["protect","unprotect","archive","restore","delete"]),vol.Required("expected_active"):str,vol.Required("expected_sha"):str,vol.Required("expected_archived"):bool,vol.Required("expected_protected"):bool,vol.Optional("confirm_delete",default=""):str})
@websocket_api.async_response
async def ws_profile_status(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    try:
        options=profile_options(entry)
        if options["router_prompt"]!=message["expected_active"]:
            raise Invalid("Profile revision conflict")
        options["prompt_profiles"]=change_status(options["prompt_profiles"],message["profile"],options["router_prompt"],
            message["action"],message["expected_sha"],message["expected_archived"],message["expected_protected"],message["confirm_delete"])
        commit_profile_options(hass,entry,options)
        connection.send_result(message["id"],profile_response(options))
    except Exception as err:
        profile_error(connection,message,err)

@websocket_api.websocket_command({"type":"nova_assistant/preview_learning",vol.Required("record_id"):vol.All(str,vol.Length(min=32,max=32)),vol.Required("phrase"):vol.All(str,vol.Length(min=1,max=100))})
@websocket_api.async_response
async def ws_preview_learning(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from homeassistant.core import Context
    from .executor import eligible
    from .core import CONTROL_OPS
    try:
        options=profile_options(entry)
        rules=await eligible(hass,Context(user_id=connection.user.id),parse_rules(options["rules"]),options)
        if profile_options(entry)!=options:
            raise Invalid("Rules changed; reload and review")
        row=next((r for r in entry.runtime_data.diagnostics.snapshot() if r.get("id")==message["record_id"]),None)
        if row is None:
            raise Invalid("Diagnostic record expired or missing")
        ids={rid for rid,rule in rules.items() if rule.operation not in CONTROL_OPS}
        result=propose_read_alias(options["rules"],row,message["phrase"],ids)
        connection.send_result(message["id"],result)
    except Invalid:
        connection.send_error(message["id"],"invalid_learning","Review or candidate rejected; check phrase, read target and duplicates")

@websocket_api.websocket_command({"type":"nova_assistant/history_preview",vol.Required("route"):vol.All(str,vol.Length(max=48)),vol.Required("start"):vol.All(str,vol.Length(max=40)),vol.Required("end"):vol.All(str,vol.Length(max=40)),vol.Required("aggregation"):vol.In(["energy","mean","min","max"])})
@websocket_api.async_response
async def ws_history_preview(hass,connection,message):
    """Admin-only diagnostic; use an existing permitted single read, not arbitrary IDs."""
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from homeassistant.core import Context
    from homeassistant.util import dt as dt_util
    from .executor import eligible
    from .history_quality import parse_window
    from .history_access import read_history
    from .data_quality import QualityError
    try:
        options=profile_options(entry)
        context=Context(user_id=connection.user.id)
        rules=await eligible(hass,context,parse_rules(options["rules"]),options)
        rule=rules.get(message["route"])
        if not rule:
            raise Invalid("History requires an approved numeric read or balance")
        window=parse_window(message["start"],message["end"],dt_util.utcnow())
        result=await read_history(hass,entry,context,rule,window,message["aggregation"],options)
        connection.send_result(message["id"],result)
    except (Invalid,QualityError):
        connection.send_error(message["id"],"invalid_history","Invalid period, source, permission or statistics")
    except Exception:
        connection.send_error(message["id"],"history_unavailable","Recorder statistics unavailable")

@websocket_api.websocket_command({"type":"nova_assistant/quality_snapshot"})
@websocket_api.async_response
async def ws_quality_snapshot(hass,connection,message):
    """Inspect configured quality reads without the model or any device action."""
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from homeassistant.core import Context
    from homeassistant.util import dt as dt_util
    from .executor import eligible, execute
    options=profile_options(entry)
    context=Context(user_id=connection.user.id)
    rows=[]
    try:
        rules=await eligible(hass,context,parse_rules(options["rules"]),options)
        for rule in rules.values():
            if rule.operation not in {"read","sum","balance"} or not (rule.quality or rule.operand_quality):
                continue
            details=[]
            try:
                await execute(hass,context,rule,None,options,"","de",quality_details=details)
            except Invalid:
                if not details:
                    details=[{"route":rule.id,"status":"unavailable","sources":[]}]
            rows.extend(details)
        if profile_options(entry)!=options:
            raise Invalid("Configuration changed")
        connection.send_result(message["id"],{"checked_at":dt_util.utcnow().isoformat(),"rows":rows})
    except Exception:
        connection.send_error(message["id"],"quality_unavailable","Quality snapshot unavailable")


@websocket_api.websocket_command({"type": "nova_assistant/approval_preview", vol.Required("catalog"): dict})
@websocket_api.async_response
async def ws_approval_preview(hass, connection, message):
    """Admin-only local audit; never stores, activates or executes a catalog."""
    if not connection.user.is_admin:
        connection.send_error(message["id"], "unauthorized", "Admin required")
        return
    entry = entry_for(hass)
    if not entry:
        connection.send_error(message["id"], "not_configured", "Configure integration first")
        return
    from .approvals import ApprovalError, parse_catalog
    from .approval_drafts import canonical_draft, digest
    from .approval_activation import registry_review, group_members_match, all_binding_ids, binding, registry_policy_matches
    from .approvals import legacy_read_allowed
    from .core import CONTROL_OPS
    from .dynamic_query import registered_measurement_kind
    try:
        draft = canonical_draft(message["catalog"])
        catalog = parse_catalog(draft)
        rules = parse_rules(profile_options(entry)["rules"])
    except (ApprovalError, Invalid, TypeError):
        connection.send_error(message["id"], "invalid_catalog", "Catalog or rules invalid")
        return
    registry = er.async_get(hass)
    missing, disabled, unavailable, groups_to_verify, invalid_primaries = [], [], [], [], []
    for eid, approval in catalog.entries.items():
        row = registry.async_get(eid)
        state = hass.states.get(eid)
        if row is None:
            missing.append(eid)
        elif row.disabled_by is not None:
            disabled.append(eid)
        if state is None or state.state in ("unknown", "unavailable"):
            unavailable.append(eid)
        if approval.primary_measurement and (row is None or row.disabled_by is not None or registered_measurement_kind(row,state)!=approval.primary_measurement):
            invalid_primaries.append(eid)
        # Some integrations do not expose complete membership in state.
        # A preview never certifies group writes; nested/indirect membership
        # and execution-time verification belong to the action implementation.
        if approval.members or (row is not None and row.platform in {"group","lightener"}):
            groups_to_verify.append(eid)
    gaps = []
    active = {**draft,"status":"active"}
    active_catalog = parse_catalog(active)
    bindings = {eid:binding(hass,eid) for eid in all_binding_ids(active_catalog)}
    for r in rules:
        if not r.enabled:
            continue
        missing_ids = catalog.missing(r.required_entities)
        if missing_ids:
            gaps.append({"route":r.id,"missing":missing_ids})
        elif r.operation in DEVICE_READ_DOMAINS and not device_command_granted(
            {**profile_options(entry),"approval_catalog":active,"device_commands_enabled":True},r
        ):
            gaps.append({"route":r.id,"missing":[],"reason":"registry_or_policy_mismatch"})
        elif r.operation not in CONTROL_OPS | DEVICE_READ_DOMAINS.keys() and (
            not legacy_read_allowed(active,r)
            or not registry_policy_matches(hass,active_catalog,bindings,r)
        ):
            gaps.append({"route":r.id,"missing":[],"reason":"registry_or_policy_mismatch"})
    connection.send_result(message["id"], {
        "status": "preview_only",
        "sha256": digest(draft),
        "registry_sha256": registry_review(hass,draft,profile_options(entry)),
        "catalog_status": catalog.status,
        "read": sum(a.permission == "read" for a in catalog.entries.values()),
        "control": sum(a.permission == "control" for a in catalog.entries.values()),
        "native_device_commands": sum(a.guard in NATIVE_GUARDS for a in catalog.entries.values()),
        "native_device_routes": [{"route":r.id,"operation":r.operation,"target":r.entities[0]} for r in rules
                                 if device_command_granted({**profile_options(entry),"approval_catalog":active,
                                                            "device_commands_enabled":True},r)],
        "missing_registry": sorted(missing),
        "disabled": sorted(disabled),
        "unavailable": sorted(unavailable),
        "invalid_primaries": sorted(invalid_primaries),
        "groups_to_verify": sorted(groups_to_verify),
        "group_members_mismatch": sorted(eid for eid in groups_to_verify if not catalog.entries[eid].members or not group_members_match(hass,eid,catalog.entries[eid].members)),
        "migration_gaps": gaps,
    })


@websocket_api.websocket_command({"type": "nova_assistant/approval_draft_get"})
@websocket_api.async_response
async def ws_approval_draft_get(hass, connection, message):
    entry = profile_entry(hass, connection, message)
    if not entry:
        return
    from .approval_drafts import draft_store
    try:
        result = await draft_store(hass, entry.entry_id).get()
        connection.send_result(message["id"], result)
    except Exception:
        connection.send_error(message["id"], "draft_unavailable", "Local draft unavailable")


@websocket_api.websocket_command({
    "type": "nova_assistant/approval_draft_save",
    vol.Required("catalog"): dict,
    vol.Required("expected_revision"): vol.Any(None, vol.All(str, vol.Length(min=32, max=32))),
    vol.Required("expected_sha256"): vol.All(str, vol.Length(min=64, max=64)),
})
@websocket_api.async_response
async def ws_approval_draft_save(hass, connection, message):
    """Persist only an explicitly reviewed inactive draft, never config options."""
    entry = profile_entry(hass, connection, message)
    if not entry:
        return
    from .approval_drafts import draft_store, DraftConflict
    from .approvals import ApprovalError
    try:
        result = await draft_store(hass, entry.entry_id).save(
            message["catalog"], message["expected_revision"], message["expected_sha256"])
        connection.send_result(message["id"], result)
    except DraftConflict:
        connection.send_error(message["id"], "conflict", "Draft or preview changed; reload and review")
    except ApprovalError:
        connection.send_error(message["id"], "invalid_catalog", "Invalid inactive draft")
    except Exception:
        connection.send_error(message["id"], "draft_unavailable", "Local draft could not be saved")


@websocket_api.websocket_command({
    "type": "nova_assistant/approval_draft_clear",
    vol.Required("expected_revision"): vol.Any(None, vol.All(str, vol.Length(min=32, max=32))),
})
@websocket_api.async_response
async def ws_approval_draft_clear(hass, connection, message):
    """Remove staged approvals only; no change to current runtime permissions."""
    entry = profile_entry(hass, connection, message)
    if not entry:
        return
    from .approval_drafts import draft_store, DraftConflict
    try:
        result = await draft_store(hass, entry.entry_id).clear(message["expected_revision"])
        connection.send_result(message["id"], result)
    except DraftConflict:
        connection.send_error(message["id"], "conflict", "Draft changed; reload and review")
    except Exception:
        connection.send_error(message["id"], "draft_unavailable", "Local draft could not be cleared")


@websocket_api.websocket_command({
    "type": "nova_assistant/dynamic_preview",
    vol.Required("text"): vol.All(str, vol.Length(min=1, max=350)),
})
@websocket_api.async_response
async def ws_dynamic_preview(hass, connection, message):
    """Simulate resolution on the saved local draft; no values or permissions changed."""
    entry = profile_entry(hass, connection, message)
    if not entry:
        return
    from homeassistant.core import Context
    from .approval_drafts import draft_store
    from .approvals import ApprovalError, parse_catalog
    from .dynamic_query import parse_request
    from .dynamic_access import resolve_target, legacy_dependencies
    from .dynamic_access import profiles
    from .dynamic_history import parse_dynamic_history
    from .semantic_query import candidate as semantic_candidate
    from .core import exact_read, Rule
    from .executor import allowed
    try:
        stored = await draft_store(hass, entry.entry_id).get()
        if stored["catalog"] is None:
            raise ApprovalError("No draft")
        options = profile_options(entry)
        rules = parse_rules(options["rules"])
        from .history_query import match_history
        from homeassistant.util import dt as dt_util
        configured = {r.id:r for r in rules if r.enabled}
        # Match the precedence of the actual catalog-enabled conversation.
        if match_history(message["text"], configured, dt_util.now()) or exact_read(message["text"], configured):
            connection.send_result(message["id"], {"status":"legacy_priority", "simulation":True})
            return
        historical=parse_dynamic_history(message["text"],dt_util.now())
        semantic=False
        request=historical.request if historical else parse_request(message["text"])
        if request is None:
            request=semantic_candidate(message["text"],profiles(hass))
            semantic=request is not None
        if request is None:
            connection.send_result(message["id"], {"status":"unsupported", "simulation":True})
            return
        hypothetical = {**stored["catalog"], "status":"active"}
        catalog = parse_catalog(hypothetical)
        eid = resolve_target(hass, catalog, request)
        dependencies = legacy_dependencies(rules, eid)
        if historical and any(r.history_phrases or r.history_topics or r.history_sources for r in dependencies):
            raise ApprovalError("Dedicated history rule required")
        hypothetical_options = {**options, "approval_catalog":hypothetical}
        context = Context(user_id=connection.user.id)
        for rule in (*dependencies, Rule("dynamic_preview", "Preview", (), "read", (eid,))):
            if not await allowed(hass, context, rule, hypothetical_options, preview=True):
                raise ApprovalError("Permission denied")
        if profile_options(entry) != options or resolve_target(hass, catalog, request) != eid:
            raise ApprovalError("Configuration changed")
        response={"status":"resolved", "simulation":True, "entity_id":eid, "measurement":request.measurement}
        if semantic:
            response["classification_pending"]=True
        if historical:
            response["period"]={"start":historical.window.start.isoformat(),"end":historical.window.end.isoformat(),"aggregation":historical.aggregation}
        connection.send_result(message["id"],response)
    except (ApprovalError, Invalid, TypeError):
        connection.send_result(message["id"], {"status":"unresolved", "simulation":True})
    except Exception:
        connection.send_error(message["id"], "preview_unavailable", "Dynamic preview unavailable")


@websocket_api.websocket_command({
    "type":"nova_assistant/device_command_preview",
    vol.Required("text"):vol.All(str,vol.Length(min=1,max=350)),
})
@websocket_api.async_response
async def ws_device_command_preview(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry is None:
        return
    from homeassistant.core import Context
    from . import device_commands, intent_router

    options=profile_options(entry)
    rules=parse_rules(options["rules"])
    context=Context(user_id=connection.user.id)
    result=await device_commands.preview(hass,entry,context,options,rules,message["text"])
    if result["status"]=="unresolved" and "approval_catalog" in options:
        result=await intent_router.preview(hass,entry,context,options,rules,message["text"])
    connection.send_result(message["id"],result)


@websocket_api.websocket_command({
    "type":"nova_assistant/read_area_rebind",
    vol.Required("entity_id"):vol.All(str,vol.Length(min=3,max=255)),
    vol.Optional("expected_review"):vol.All(str,vol.Length(min=64,max=64)),
    vol.Optional("confirm"):vol.In(["REBIND_EXISTING_READ_AREA"]),
})
@websocket_api.async_response
async def ws_read_area_rebind(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry is None:
        return
    from .approval_activation import commit_read_area_rebind, read_rebind_review
    from .approvals import ApprovalError

    eid=message["entity_id"]
    expected=message.get("expected_review")
    confirm=message.get("confirm")
    try:
        if expected and confirm:
            active=commit_read_area_rebind(hass,entry,eid,connection.user,expected)
            result={"status":"rebound","active_sha256":active}
        elif not expected and not confirm:
            review,_=read_rebind_review(hass,entry,eid,connection.user)
            result={"status":"reviewed","review_sha256":review}
        else:
            raise ApprovalError("Exact reviewed confirmation required")
    except ApprovalError:
        connection.send_error(message["id"],"rebind_rejected","Read identity, approved room or lighting proof unavailable")
        return
    connection.send_result(message["id"],result)


@websocket_api.websocket_command({
    "type":"nova_assistant/shopping_activate",
    vol.Required("entity_id"):vol.All(str,vol.Length(min=3,max=255)),
    vol.Optional("expected_review"):vol.All(str,vol.Length(min=64,max=64)),
    vol.Optional("confirm"):vol.In(["ACTIVATE_EXISTING_SHOPPING_LIST"]),
})
@websocket_api.async_response
async def ws_shopping_activate(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry is None:
        return
    from .approval_activation import active_digest, commit_shopping_activation, shopping_activation_review
    from .approvals import ApprovalError

    eid=message["entity_id"]
    expected=message.get("expected_review")
    confirm=message.get("confirm")
    try:
        if expected is not None and confirm is not None:
            active=await commit_shopping_activation(hass,entry,eid,connection.user,expected)
            result={"status":"activated","active_sha256":active}
        elif expected is None and confirm is None:
            review,updated=await shopping_activation_review(hass,entry,eid,connection.user)
            result={"status":"reviewed","review_sha256":review,"planned_active_sha256":active_digest(updated)}
        else:
            raise ApprovalError("Exact reviewed confirmation required")
    except (ApprovalError,Invalid):
        connection.send_error(message["id"],"shopping_activation_rejected",
                              "Shopping scope, registry, users, lighting proof or current review unavailable")
        return
    connection.send_result(message["id"],result)


@websocket_api.websocket_command({
    "type":"nova_assistant/shopping_telegram",
    vol.Required("config"):vol.Any(None,dict),
    vol.Optional("expected_review"):vol.All(str,vol.Length(min=64,max=64)),
    vol.Optional("confirm"):vol.In(["VERIFY_PRIVATE_TELEGRAM_TARGETS"]),
})
@websocket_api.async_response
async def ws_shopping_telegram(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry is None:
        return
    from .approvals import ApprovalError
    from .shopping_telegram import KEY, review

    runtime=entry.runtime_data
    expected=message.get("expected_review")
    try:
        if (expected is None)!=("confirm" not in message):
            raise ApprovalError("Telegram review confirmation incomplete")
        proof, config=await review(hass,entry,connection.user,message["config"])
        if expected is None:
            result={"status":"reviewed","review_sha256":proof}
        else:
            if (expected!=proof or runtime is not entry.runtime_data or runtime.native_busy
                    or runtime.light_pilot.running):
                raise ApprovalError("Telegram review changed or busy")
            options=profile_options(entry)
            options[KEY]=config
            commit_profile_options(hass,entry,options)
            result={"status":"active" if config else "disabled"}
    except (ApprovalError,Invalid):
        connection.send_error(message["id"],"shopping_telegram_rejected","Telegram export review unavailable")
        return
    connection.send_result(message["id"],result)


def catalog_status(options):
    raw=options.get("approval_catalog")
    if raw is None:
        return "legacy"
    rows=raw.get("entity_permissions")
    if not rows:
        return "suspended"
    if options.get("device_commands_enabled") is True and any(
            row.get("implementation_guard") in NATIVE_GUARDS for row in rows.values()):
        return "active_device_commands"
    return "active_read_only"


@websocket_api.websocket_command({"type":"nova_assistant/approval_active_get"})
@websocket_api.async_response
async def ws_approval_active_get(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .approval_activation import active_digest
    options=profile_options(entry)
    connection.send_result(message["id"],{"sha256":active_digest(options),
        "status":catalog_status(options),
        "allow_control":options["allow_control"]})


@websocket_api.websocket_command({
    "type":"nova_assistant/approval_activate",
    vol.Required("revision"):vol.All(str,vol.Length(min=32,max=32)),
    vol.Required("sha256"):vol.All(str,vol.Length(min=64,max=64)),
    vol.Required("registry_sha256"):vol.All(str,vol.Length(min=64,max=64)),
    vol.Required("expected_active"):vol.Any(None,str),
    vol.Required("confirm"):vol.In(["ACTIVATE_READ_ONLY","ACTIVATE_DEVICE_COMMANDS"]),
})
@websocket_api.async_response
async def ws_approval_activate(hass,connection,message):
    """Require the confirmation matching the reviewed catalog scope."""
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .approval_drafts import draft_store,digest,DraftConflict
    from .approval_activation import active_digest,build_active,commit_active,registry_review
    from .approvals import ApprovalError
    store=draft_store(hass,entry.entry_id)
    try:
        async with store.lock:
            saved=await store._read()
            options=profile_options(entry)
            if (saved["catalog"] is None or saved["revision"]!=message["revision"]
                    or digest(saved["catalog"])!=message["sha256"]
                    or active_digest(options)!=message["expected_active"]
                    or registry_review(hass,saved["catalog"],options)!=message["registry_sha256"]):
                raise DraftConflict("Catalog changed")
            active=build_active(hass,saved["catalog"],options,
                                enable_device_commands=message["confirm"]=="ACTIVATE_DEVICE_COMMANDS")
            commit_active(hass,entry,active)
        connection.send_result(message["id"],{"status":catalog_status(active),"sha256":active_digest(active)})
    except DraftConflict:
        connection.send_error(message["id"],"conflict","Catalog changed; reload and review")
    except (ApprovalError,Invalid):
        connection.send_error(message["id"],"activation_blocked","Registry, migration or control prerequisite failed")
    except Exception:
        connection.send_error(message["id"],"activation_failed","Check active status before retrying")


@websocket_api.websocket_command({
    "type":"nova_assistant/approval_suspend",
    vol.Required("expected_active"):str,
    vol.Required("confirm"):vol.In(["SUSPEND_ALL"]),
})
@websocket_api.async_response
async def ws_approval_suspend(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .approval_activation import active_digest,commit_active,suspended
    from .approval_drafts import draft_store
    store=draft_store(hass,entry.entry_id)
    async with store.lock:
        options=profile_options(entry)
        if active_digest(options)!=message["expected_active"]:
            connection.send_error(message["id"],"conflict","Active catalog changed")
            return
        updated=suspended(options)
        commit_active(hass,entry,updated)
    connection.send_result(message["id"],{"status":"suspended","sha256":active_digest(updated)})


@websocket_api.websocket_command({
    "type":"nova_assistant/approval_suggestions",
    vol.Required("query"):vol.All(str,vol.Length(min=2,max=120)),
    vol.Optional("offset",default=0):vol.All(int,vol.Range(min=0,max=4096)),
})
@websocket_api.async_response
async def ws_approval_suggestions(hass,connection,message):
    """Admin metadata only. Every proposal begins with no permission."""
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from homeassistant.helpers import device_registry as dr, area_registry as ar
    from .approvals import SCALAR_DOMAINS
    devices=dr.async_get(hass)
    areas=ar.async_get(hass)
    query=message["query"].casefold()
    rows=[]
    for row in er.async_get(hass).entities.values():
        if row.domain not in SCALAR_DOMAINS|{"weather","calendar","todo","camera","button","timer"} or row.disabled_by is not None:
            continue
        if not connection.user.permissions.check_entity(row.entity_id,"read"):
            continue
        device=devices.async_get(row.device_id) if row.device_id else None
        area_id=row.area_id or (device.area_id if device else None)
        area=areas.async_get_area(area_id) if area_id else None
        state=hass.states.get(row.entity_id)
        label=state.name if state is not None else row.name or row.original_name or row.entity_id
        if query not in " ".join((row.entity_id,label,area.name if area else "")).casefold():
            continue
        rows.append({"entity_id":row.entity_id,"label":label,"area":area_id or "module:unassigned",
                     "area_name":area.name if area else "", "platform":row.platform,"permission":"none"})
    rows.sort(key=lambda r:r["entity_id"])
    offset=message["offset"]
    connection.send_result(message["id"],{"rows":rows[offset:offset+50],"total":len(rows)})


@websocket_api.websocket_command({
    "type":"nova_assistant/approval_revoke",
    vol.Required("expected_active"):str,
    vol.Required("entity_id"):vol.All(str,vol.Length(min=3,max=255)),
    vol.Required("confirm"):vol.In(["REVOKE_DIRECT"]),
})
@websocket_api.async_response
async def ws_approval_revoke(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .approval_activation import active_digest,commit_active,revoke
    from .approval_drafts import draft_store
    from .approvals import ApprovalError
    store=draft_store(hass,entry.entry_id)
    try:
        async with store.lock:
            options=profile_options(entry)
            if active_digest(options)!=message["expected_active"]:
                connection.send_error(message["id"],"conflict","Active catalog changed")
                return
            updated=revoke(options,message["entity_id"])
            commit_active(hass,entry,updated)
        connection.send_result(message["id"],{"status":catalog_status(updated),
                                               "sha256":active_digest(updated)})
    except ApprovalError:
        connection.send_error(message["id"],"invalid_revoke","No matching active entitlement")


# First Phase 5.2 increment: a volatile, one-action test gate. Separate
# from persistent read catalog activation and the general write router.
@websocket_api.websocket_command({"type":"nova_assistant/light_pilot_status"})
@websocket_api.async_response
async def ws_light_pilot_status(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry:
        connection.send_result(message["id"],entry.runtime_data.light_pilot.status())


@websocket_api.websocket_command({"type":"nova_assistant/light_pilot_preview",
    vol.Required("entity_id"):vol.All(str,vol.Length(min=7,max=255)),
    vol.Required("operation"):vol.In(["on","off","brightness","brightness_step","kelvin","color","rgb","effect","toggle","flash","combined","rgbw","rgbww","on_settings"]),
    vol.Optional("transition"):vol.All(int,vol.Range(min=1,max=10)),
    vol.Optional("value"):vol.Any(int,str)})
@websocket_api.async_response
async def ws_light_pilot_preview(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .light_pilot import review, phrases
    from .approvals import ApprovalError
    try:
        reviewed=await review(hass,entry,connection.user.id,message["entity_id"],message["operation"],message.get("value"),message.get("transition"))
        de,en=phrases(reviewed)
        connection.send_result(message["id"],{"simulation":True,"entity_id":reviewed.entity,
            "state":reviewed.before,"operation":reviewed.operation,"label":reviewed.label,
            "value":reviewed.value,"members":list(reviewed.members),"color_transport":reviewed.color_transport,
            "transition":reviewed.transition,"effective_operation":reviewed.effective_operation,
            "leaf_plan":[{"entity_id":mid,"operations":list(ops),"color_mode":mode,"effect":effect} for mid,ops,mode,effect in reviewed.leaf_plan],
            "effective_value":reviewed.effective_value,"effect":reviewed.effect,
            "command_de":de,"command_en":en,
            "sha256":reviewed.digest})
    except ApprovalError:
        connection.send_error(message["id"],"pilot_denied","Target, operation, state or permission not eligible")


@websocket_api.websocket_command({"type":"nova_assistant/light_pilot_arm",
    vol.Required("entity_id"):vol.All(str,vol.Length(min=7,max=255)),
    vol.Required("operation"):vol.In(["on","off","brightness","brightness_step","kelvin","color","rgb","effect","toggle","flash","combined","rgbw","rgbww","on_settings"]),
    vol.Optional("transition"):vol.All(int,vol.Range(min=1,max=10)),
    vol.Optional("value"):vol.Any(int,str),
    vol.Required("expected_review"):vol.All(str,vol.Length(min=64,max=64)),
    vol.Required("confirm"):vol.In(["ARM_ONE_LIGHT_ACTION"])})
@websocket_api.async_response
async def ws_light_pilot_arm(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .light_pilot import review, ARM_TTL, CONFIRM_TTL
    from .approvals import ApprovalError
    pilot=entry.runtime_data.light_pilot
    try:
        reviewed=await review(hass,entry,connection.user.id,message["entity_id"],message["operation"],message.get("value"),message.get("transition"))
        if reviewed.digest!=message["expected_review"] or entry.runtime_data.light_pilot is not pilot:
            raise ApprovalError("Review changed")
        pilot.enable(connection.user.id,reviewed)
        connection.send_result(message["id"],{"armed":True,"arm_seconds":ARM_TTL,
            "confirmation_seconds":CONFIRM_TTL,"action_executed":False})
    except ApprovalError:
        connection.send_error(message["id"],"pilot_denied","Review stale, target not eligible or pilot busy")


@websocket_api.websocket_command({"type":"nova_assistant/light_pilot_disarm",
    vol.Required("confirm"):vol.In(["DISARM_LIGHT_PILOT"])})
@websocket_api.async_response
async def ws_light_pilot_disarm(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry:
        pilot=entry.runtime_data.light_pilot
        pilot.clear()
        connection.send_result(message["id"],pilot.status())


@websocket_api.websocket_command({"type":"nova_assistant/light_regular_status",vol.Optional("user_id"):str})
@websocket_api.async_response
async def ws_light_regular_status(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry:
        from .light_regular import status
        connection.send_result(message["id"],status(profile_options(entry),message.get("user_id",connection.user.id)))


@websocket_api.websocket_command({"type":"nova_assistant/light_regular_save",
    vol.Required("targets"):dict,
    vol.Optional("user_id"):str,
    vol.Optional("confirmation_required",default=True):bool,
    vol.Required("expected_active"):str,
    vol.Required("expected_policy"):str,
    vol.Required("confirm"):vol.In(["SAVE_EXPLICIT_LIGHT_PROFILE"])})
@websocket_api.async_response
async def ws_light_regular_save(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .light_regular import build,status,policy_digest,store_profile
    from .approval_activation import active_digest,commit_active
    from .approval_drafts import draft_store
    from .approvals import ApprovalError
    store=draft_store(hass,entry.entry_id)
    subject_id=message.get("user_id",connection.user.id)
    try:
        async with store.lock:
            subject=await hass.auth.async_get_user(subject_id)
            options=profile_options(entry)
            if (active_digest(options)!=message["expected_active"]
                    or policy_digest(options)!=message["expected_policy"]):
                connection.send_error(message["id"],"conflict","Light profile or catalog changed")
                return
            if message["targets"] and (subject is None or not subject.is_active or subject.system_generated):
                raise ApprovalError("Invalid light profile user")
            policy=build(hass,options,subject,message["targets"],delegated=True,confirmation_required=message["confirmation_required"]) if message["targets"] else None
            if policy is not None and entry.runtime_data.light_pilot.running:
                raise ApprovalError("Pilot busy")
            store_profile(options,subject_id,policy)
            commit_active(hass,entry,options)
        connection.send_result(message["id"],status(profile_options(entry),subject_id))
    except ApprovalError:
        connection.send_error(message["id"],"invalid_light_profile","Light profile rejected")


@websocket_api.websocket_command({"type":"nova_assistant/light_inventory",vol.Optional("user_id"):str})
@websocket_api.async_response
async def ws_light_inventory(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if entry:
        from .light_regular import inventory,status
        subject_id=message.get("user_id",connection.user.id)
        users=await hass.auth.async_get_users()
        subject=next((u for u in users if u.id==subject_id and u.is_active and not u.system_generated),None)
        options=profile_options(entry)
        connection.send_result(message["id"],{**status(options,subject_id),"user_id":subject_id,
            "users":[{"id":u.id,"name":u.name or u.id} for u in users if u.is_active and not u.system_generated],
            "rows":inventory(hass,options,subject) if subject else []})


@websocket_api.websocket_command({"type":"nova_assistant/light_wrapper_preview",
    vol.Required("entity_id"):vol.All(str,vol.Length(min=7,max=255))})
@websocket_api.async_response
async def ws_light_wrapper_preview(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .light_wrappers import preview
    from .approvals import ApprovalError
    try:
        connection.send_result(message["id"],preview(hass,profile_options(entry),connection.user,message["entity_id"]))
    except ApprovalError:
        connection.send_error(message["id"],"invalid_light_wrapper","Relay source or policy not eligible")


def remove_regular_target(options,eid):
    from .light_regular import remove_target
    remove_target(options,eid)


@websocket_api.websocket_command({"type":"nova_assistant/light_wrapper_save",
    vol.Required("entity_id"):vol.All(str,vol.Length(min=7,max=255)),
    vol.Required("expected_active"):str,vol.Required("expected_review"):str,
    vol.Required("expected_binding"):str,
    vol.Required("confirm"):vol.In(["BIND_EXPLICIT_LIGHT_RELAY"])})
@websocket_api.async_response
async def ws_light_wrapper_save(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .light_wrappers import review,KEY
    from .approval_activation import active_digest,commit_active
    from .approval_drafts import draft_store,digest
    from .approvals import ApprovalError
    store=draft_store(hass,entry.entry_id)
    try:
        async with store.lock:
            options=profile_options(entry)
            eid=message["entity_id"]
            saved=options.get(KEY,{})
            if (not isinstance(saved,dict) or active_digest(options)!=message["expected_active"]
                    or digest(saved.get(eid))!=message["expected_binding"]):
                raise ApprovalError("Relay binding changed")
            reviewed=review(hass,options,connection.user,eid)
            if digest(reviewed)!=message["expected_review"] or entry.runtime_data.light_pilot.running:
                raise ApprovalError("Relay review changed or pilot busy")
            if saved.get(eid)!=reviewed:
                remove_regular_target(options,eid)
            options[KEY]={**saved,eid:reviewed}
            commit_active(hass,entry,options)
        connection.send_result(message["id"],{"bound":True,"entity_id":eid,"source":reviewed["source"],"action_executed":False})
    except ApprovalError:
        connection.send_error(message["id"],"invalid_light_wrapper","Relay binding rejected; review again")


@websocket_api.websocket_command({"type":"nova_assistant/light_wrapper_revoke",
    vol.Required("entity_id"):vol.All(str,vol.Length(min=7,max=255)),
    vol.Required("expected_active"):str,vol.Required("expected_binding"):str,
    vol.Required("confirm"):vol.In(["REVOKE_LIGHT_RELAY"])})
@websocket_api.async_response
async def ws_light_wrapper_revoke(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .light_wrappers import KEY
    from .approval_activation import active_digest,commit_active
    from .approval_drafts import draft_store,digest
    from .approvals import ApprovalError
    store=draft_store(hass,entry.entry_id)
    try:
        async with store.lock:
            options=profile_options(entry)
            eid=message["entity_id"]
            saved=options.get(KEY,{})
            if (not isinstance(saved,dict) or eid not in saved or active_digest(options)!=message["expected_active"]
                    or digest(saved[eid])!=message["expected_binding"]):
                raise ApprovalError("Relay binding changed")
            options[KEY]={k:v for k,v in saved.items() if k!=eid}
            remove_regular_target(options,eid)
            commit_active(hass,entry,options)
        connection.send_result(message["id"],{"bound":False,"entity_id":eid})
    except ApprovalError:
        connection.send_error(message["id"],"invalid_light_wrapper","Relay revocation rejected; reload")


@websocket_api.websocket_command({"type":"nova_assistant/semantic_light_mode",
    vol.Required("mode"):vol.In(["off","shadow","active"]),
    vol.Required("expected_mode"):vol.In(["off","shadow","active"]),
    vol.Optional("hint"):vol.All(str,vol.Length(max=600)),
    vol.Optional("expected_hint"):vol.All(str,vol.Length(max=600)),
    vol.Required("confirm"):vol.In(["SET_SEMANTIC_LIGHT_MODE"])})
@websocket_api.async_response
async def ws_semantic_light_mode(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .semantic_light import mode
    from .approval_activation import commit_active
    options=profile_options(entry)
    if mode(options)!=message["expected_mode"] or entry.runtime_data.light_pilot.running:
        connection.send_error(message["id"],"conflict","Lighting mode changed or action running")
        return
    if "hint" in message:
        if message.get("expected_hint")!=options.get("semantic_light_hint",""):
            connection.send_error(message["id"],"conflict","Language guidance changed")
            return
        if not all(c.isprintable() or c=="\n" for c in message["hint"]):
            connection.send_error(message["id"],"invalid_hint","Invalid language guidance")
            return
        options["semantic_light_hint"]=message["hint"]
    options["semantic_lighting"]=message["mode"]
    commit_active(hass,entry,options)
    connection.send_result(message["id"],{"mode":mode(options),"restart_required":False})


@websocket_api.websocket_command({"type":"nova_assistant/semantic_light_preview",
    vol.Required("text"):vol.All(str,vol.Length(max=240)),
    vol.Optional("reference"):vol.All(str,vol.Length(min=1,max=240))})
@websocket_api.async_response
async def ws_semantic_light_preview(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .semantic_light import preview_timed,compare_transcript
    from .approvals import ApprovalError
    import time
    started=time.monotonic()
    try:
        if "reference" in message:
            result=await compare_transcript(hass,entry,entry.runtime_data,connection.user.id,message["reference"],message["text"])
        else:
            result=await preview_timed(hass,entry,entry.runtime_data,connection.user.id,message["text"])
        connection.send_result(message["id"],{"simulation":True,"seconds":round(time.monotonic()-started,3),**result})
    except ApprovalError:
        connection.send_result(message["id"],{"simulation":True,"source":"rejected"})
    except TimeoutError:
        connection.send_result(message["id"],{"simulation":True,"source":"timeout"})
    except Exception:
        connection.send_error(message["id"],"preview_failed","Lighting preview unavailable")


@websocket_api.websocket_command({
    "type":"nova_assistant/light_benchmark",
    vol.Required("case"):vol.In(ALL_CASES),
    vol.Optional("variant",default="auto"):vol.In(["auto","full"]),
})
@websocket_api.async_response
async def ws_light_benchmark(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .light_benchmark import run_case
    try:
        # Fixed, synthetic probe; no user permissions or state required, no
        # service calls/confirmation/context/history, and nothing persisted.
        result=await run_case(entry.runtime_data,message["case"],message.get("variant","auto"))
        connection.send_result(message["id"],{"simulation":True,**result})
    except Exception:
        connection.send_error(message["id"],"benchmark_failed","Lighting benchmark unavailable")

@websocket_api.websocket_command({
    "type":"nova_assistant/language_benchmark",
    vol.Required("case"):vol.In(tuple(LANGUAGE_CASES)),
})
@websocket_api.async_response
async def ws_language_benchmark(hass,connection,message):
    entry=profile_entry(hass,connection,message)
    if not entry:
        return
    from .language_benchmark import run_case
    try:
        result=await run_case(entry.runtime_data,message["case"])
        connection.send_result(message["id"],{"simulation":True,**result})
    except Exception:
        connection.send_error(message["id"],"benchmark_failed","Language benchmark unavailable")
