"""Admin-only frontend. Configuration stays in Home Assistant."""
from pathlib import Path
import voluptuous as vol
from homeassistant.components import websocket_api, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
from .const import DOMAIN, DEFAULTS
from .core import parse_rules, READ_DOMAINS, CONTROL_OPS
from .prompt_profiles import catalog as profile_catalog, choices as profile_choices, create_revision, export_profile, import_profile, resolve, revision_heads, change_status
from .core import Invalid
from .feedback import rules_digest, propose_read_alias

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
    websocket_api.async_register_command(hass,ws_review_diagnostic)
    websocket_api.async_register_command(hass,ws_preview_learning)
    websocket_api.async_register_command(hass,ws_profiles)
    websocket_api.async_register_command(hass,ws_profile_save)
    websocket_api.async_register_command(hass,ws_profile_export)
    websocket_api.async_register_command(hass,ws_profile_import)
    websocket_api.async_register_command(hass,ws_profile_activate)
    websocket_api.async_register_command(hass,ws_profile_status)
    websocket_api.async_register_command(hass,ws_history_preview)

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
        if (state.domain not in READ_DOMAINS and state.entity_id not in configured) or not connection.user.permissions.check_entity(state.entity_id,"read"):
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
    connection.send_result(message["id"],{"options":{**DEFAULTS,**entry.data,**entry.options},"entities":entities,"rules_sha256":rules_digest(profile_options(entry)["rules"]),"stats":entry.runtime_data.diagnostics.snapshot() if getattr(entry,"runtime_data",None) else []})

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
            hass.config_entries.async_update_entry(entry,options=previous)
            await hass.config_entries.async_reload(entry.entry_id)
            raise ValueError("Reload failed")
    except Exception:
        connection.send_error(message["id"],"invalid_config","Invalid rules or reload failed")
        return
    connection.send_result(message["id"],{"rules_sha256":rules_digest(message["rules"])})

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
        provider=Ollama(async_get_clientsession(hass),options)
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
        rules=await eligible(hass,Context(user_id=connection.user.id),parse_rules(options["rules"]),options)
        samples=[]
        for _ in range(message.get("repetitions",1)):
            start=time.monotonic()
            result=await provider.classify(message["text"],rules,force_model=message.get("force_model",True))
            samples.append({"plan":result,"seconds":round(time.monotonic()-start,3),"metrics":dict(provider.last_metrics)})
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
        prompt,_=resolve(options["prompt_profiles"],message["profile"],rules)
        if len(prompt)>options["context"]*3:
            raise Invalid("Intent catalog exceeds the configured context budget")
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
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import list_statistic_ids, statistics_during_period
    from datetime import timedelta
    from .executor import eligible
    from .history_quality import parse_window, aggregate_hours, aggregate_energy_balance
    from .data_quality import UNITS, QualityError
    try:
        options=profile_options(entry)
        context=Context(user_id=connection.user.id)
        rules=await eligible(hass,context,parse_rules(options["rules"]),options)
        rule=rules.get(message["route"])
        if not rule or rule.attribute or rule.operation not in {"read","balance"}:
            raise Invalid("History requires an approved numeric read or balance")
        window=parse_window(message["start"],message["end"],dt_util.utcnow())
        recorder=get_instance(hass)
        op=message["aggregation"]
        if rule.operation=="balance":
            if op!="energy" or len(rule.history_sources)!=3:
                raise Invalid("Historical balance requires three approved energy counters")
            ids=rule.history_sources
        elif op=="energy" and rule.history_sources:
            ids=rule.history_sources
        else:
            ids=rule.entities
        if any(not eid.startswith("sensor.") for eid in ids):
            raise Invalid("History requires approved sensors")
        def fetch():
            by_id={m["statistic_id"]:m for m in list_statistic_ids(hass,set(ids))}
            series=[]
            for eid in ids:
                metadata=by_id.get(eid)
                if not metadata or metadata.get("source")!="recorder":
                    raise QualityError("statistics_unavailable")
                unit=metadata.get("display_unit_of_measurement")
                if unit not in UNITS:
                    raise QualityError("unit_mismatch")
                if op=="energy":
                    if not metadata.get("has_sum") or UNITS[unit][0]!="energy":
                        raise QualityError("unsupported_aggregation")
                elif int(metadata.get("mean_type") or 0)!=1:
                    raise QualityError("unsupported_aggregation")
                series.append(unit)
            rows=statistics_during_period(hass,window.start-timedelta(hours=1),window.end,set(ids),"hour",None,{"sum"} if op=="energy" else {op})
            if rule.operation=="balance":
                return aggregate_energy_balance([(rows.get(eid,[]),unit) for eid,unit in zip(ids,series)],window)
            return aggregate_hours(rows.get(ids[0],[]),window,op,series[0],"kWh" if op=="energy" else series[0])
        result=await recorder.async_add_executor_job(fetch)
        # Revalidate config and rights after the DB query, before returning values.
        if profile_options(entry)!=options or rule!= (await eligible(hass,context,parse_rules(options["rules"]),options)).get(rule.id):
            raise Invalid("Permission or configuration changed")
        connection.send_result(message["id"],{"route":rule.id,"start":window.start.isoformat(),"end":window.end.isoformat(),"aggregation":op,"sources":list(ids),**result})
    except (Invalid,QualityError):
        connection.send_error(message["id"],"invalid_history","Invalid period, source, permission or statistics")
    except Exception:
        connection.send_error(message["id"],"history_unavailable","Recorder statistics unavailable")
