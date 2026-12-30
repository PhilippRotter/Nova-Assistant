"""Trusted HA execution. The caller must pass validated Rule objects."""
import asyncio
from homeassistant.auth.permissions.const import POLICY_READ, POLICY_CONTROL
from homeassistant.helpers import entity_registry as er
from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.util import dt as dt_util
from datetime import date, timedelta, timezone
from decimal import Decimal
from .core import CONTROL_OPS, CONFIRMABLE_OPS, SWITCH_OPS, RELAY_OPS, VACUUM_OPS, SCOPED_ONLY_OPS, DEVICE_COMMAND_OPS, Invalid, calculate, command_matches
from .frigate import query_events
from .frigate_auth import auth_ready
from .approvals import legacy_read_allowed, device_command_granted
from .approval_activation import current_policy_matches
from .data_quality import Sample, select_quality, timestamp, age_seconds
from .module_state import state_stamp, translated_state, read_attribute_problem

def msg(language,de,en):
    return de if language.startswith("de") else en

def local_event_start(value,language):
    """Format a date-only calendar event or a timezone-aware timestamp."""
    if isinstance(value,str) and len(value)==10:
        try:
            day=date.fromisoformat(value)
            return day.strftime("%d.%m.%Y (ganztägig)" if language.startswith("de") else "%Y-%m-%d (all day)")
        except ValueError:
            pass
    stamp=timestamp(value)
    if stamp is not None:
        return dt_util.as_local(stamp).strftime("%d.%m.%Y um %H:%M Uhr" if language.startswith("de") else "%Y-%m-%d %H:%M")
    return msg(language,"Zeit unbekannt","Time unknown")


def quality_failure(rule,err,details,language):
    """Explain only known quality failures, never raw exception text."""
    if not isinstance(err,Invalid):
        return None
    if rule.module and str(err) in {"State is too old","Unavailable entity","Invalid timestamp value","Invalid Frigate event response","Frigate authentication or event request failed","Frigate TLS verification failed","Frigate connection timed out","Frigate connection or response failed","Frigate login refused","Frigate login token missing","Frigate scope refused","Frigate redirect refused","Frigate rate limited","Frigate login endpoint unavailable","Frigate profile unavailable","Frigate events unavailable","Light is off","Invalid brightness value","Unavailable attribute"}:
        reasons={"State is too old":("HA-Datenstand veraltet oder ungültig.","HA timestamp stale or invalid."),
                 "Unavailable entity":("Datenquelle nicht verfügbar.","Data source unavailable."),
                 "Invalid timestamp value":("Zeitangabe fehlt oder ist ungültig.","Timestamp missing or invalid."),
                 "Invalid Frigate event response":("Ereignisdaten nicht zuverlässig verfügbar.","Event data not reliably available."),
                 "Frigate authentication or event request failed":("Geschützter Frigate-Zugriff nicht verfügbar.","Authenticated Frigate access unavailable."),
                 "Frigate TLS verification failed":("Frigate-TLS-Zertifikat konnte nicht verifiziert werden. Vertrauenswürdige HTTPS-Adresse erforderlich.","Frigate TLS certificate verification failed. A trusted HTTPS endpoint is required."),
                 "Frigate connection timed out":("Frigate-Verbindung hat das Zeitlimit überschritten.","Frigate connection timed out."),
                 "Frigate connection or response failed":("Frigate-Verbindung oder API-Antwort fehlgeschlagen.","Frigate connection or API response failed."),
                 "Frigate login refused":("Frigate-Anmeldung verweigert.","Frigate login refused."),
                 "Frigate login token missing":("Frigate liefert keinen gültigen Anmeldungstoken.","Frigate did not issue a valid login token."),
                 "Frigate scope refused":("Frigate-Lesebenutzer oder Kamerafreigabe nicht bestätigt.","Frigate read-only user or camera scope not confirmed."),
                 "Frigate redirect refused":("Frigate leitet die API-Anfrage um; Weiterleitung verweigert.","Frigate API redirected the request; redirect refused."),
                 "Frigate rate limited":("Frigate begrenzt die Anfragen.","Frigate rate limit reached."),
                 "Frigate login endpoint unavailable":("Frigate-Anmelde-Endpunkt nicht verfügbar.","Frigate login endpoint unavailable."),
                 "Frigate profile unavailable":("Frigate-Benutzerprofil nicht verfügbar.","Frigate user profile unavailable."),
                 "Frigate events unavailable":("Frigate-Ereignisabfrage nicht verfügbar.","Frigate event endpoint unavailable."),
                 "Light is off":("Licht ist aus; keine aktive Helligkeit verfügbar.","Light is off; no active brightness available."),
                 "Invalid brightness value":("Helligkeitswert ungültig.","Invalid brightness value."),
                 "Unavailable attribute":("Das erforderliche Attribut ist nicht verfügbar.","Required attribute unavailable.")}
        return rule.label+": "+msg(language,*reasons[str(err)])
    if not (rule.quality or rule.operand_quality):
        return None
    if str(err)=="Source timestamps differ":
        return rule.label+": "+msg(language,"Messwerte zeitlich nicht vergleichbar; keine Berechnung.","Source timestamps are not comparable; no calculation.")
    if str(err)=="Inconsistent power balance":
        return rule.label+": "+msg(language,"Messwerte ergeben keine plausible Bilanz.","Source values do not form a plausible balance.")
    if str(err)!="Unavailable data":
        return None
    parts=[]
    labels=(msg(language,"Netzbezug","Grid import"),msg(language,"PV-Erzeugung","PV generation"),msg(language,"Einspeisung","Grid export"))
    for d in details:
        if d.get("route")!=rule.id or d.get("status") not in {"unavailable","conflict_unresolved"}:
            continue
        index=d.get("operand",0)
        label=labels[index] if rule.operation=="balance" and 0<=index<3 else rule.label
        statuses={x.get("status") for x in d.get("sources",[])}
        reason=msg(language,"Quellen widersprechen sich; kein sicherer Wert","Sources disagree; no reliable value") if d["status"]=="conflict_unresolved" else msg(language,"Daten veraltet","Data stale") if statuses=={"stale"} else msg(language,"keine gültige Datenquelle verfügbar","no valid data source available")
        parts.append(label+": "+reason)
    if not parts:
        return None
    return "; ".join(parts)+(msg(language,"; Bilanz nicht berechnet.","; balance not calculated.") if rule.operand_quality else ".")

async def permission_denial(hass, context, rule, options, *, preview=False, device_command=False):
    """Return a fixed authorization category, or None if allowed."""
    # An explicitly installed catalog is authoritative. A malformed/draft
    # catalog never falls back to legacy permissions.
    if getattr(rule,"module","") and "approval_catalog" not in options:
        return "catalog_missing"
    if device_command:
        if not device_command_granted(options,rule):
            return "device_grant"
    elif rule.operation in SCOPED_ONLY_OPS or (
            "approval_catalog" in options and not legacy_read_allowed(options["approval_catalog"], rule)):
        return "catalog_policy"
    # Fail closed for callers without an authenticated HA user.
    if not context or not context.user_id:
        return "missing_user_context"
    user = await hass.auth.async_get_user(context.user_id)
    if not user or not user.is_active:
        return "inactive_or_unknown_user"
    if rule.users and user.id not in rule.users:
        return "user_outside_rule_scope"
    if device_command and getattr(user,"system_generated",False):
        return "system_user"
    if rule.operation=="routine" and (not user.is_admin or not options["allow_routines"]):
        return "routine_policy"
    if rule.operation=="frigate_events" and (not options["frigate_url"] or (rule.module and not auth_ready(options)) or (not user.is_admin and not rule.users)):
        return "camera_policy"
    entities=rule.required_entities
    for index,entity in enumerate(entities):
        if options["exposure"] == "assist" and not async_should_expose(hass,"conversation",entity):
            return "exposure_policy"
        if not user.permissions.check_entity(entity,POLICY_READ) or (rule.operation in CONTROL_OPS and (rule.operation!="routine" or index==0) and not user.permissions.check_entity(entity,POLICY_CONTROL)):
            return "ha_entity_permission"
    if not preview and not current_policy_matches(hass,options,rule):
        return "registry_policy"
    return None

async def allowed(hass, context, rule, options, *, preview=False, device_command=False):
    return await permission_denial(hass,context,rule,options,preview=preview,
                                   device_command=device_command) is None


async def execute_native_device(hass, context, rule, value, language, *, already_satisfied=False):
    """Dispatch a validated action. Callers apply their own permission boundary."""
    op=rule.operation
    eid=rule.entities[0]
    domain=eid.split(".",1)[0]
    data={"entity_id":eid}
    if op in SWITCH_OPS | RELAY_OPS:
        target=op.rsplit("_",1)[1]
        service="turn_"+target
        verify=lambda s: s.state==target
    elif op in {"media_play","media_pause"}:
        service=op
        target="paused" if op=="media_pause" else "playing"
        verify=lambda s: s.state==target
    elif op in {"timer_pause","timer_resume"}:
        service="pause" if op=="timer_pause" else "start"
        target="paused" if op=="timer_pause" else "active"
        verify=lambda s: s.state==target
    elif op in VACUUM_OPS:
        service=VACUUM_OPS[op]
        states={"vacuum_start":{"cleaning"},"vacuum_pause":{"paused"},"vacuum_dock":{"returning","docked"}}
        verify=lambda s: s.state in states[op]
    elif op=="volume":
        service="volume_set"
        data["volume_level"]=value/100
        # Preserve device tolerance for feedback. A request for silence must
        # actually reach zero, and a merely close value needs dispatch first.
        tolerance=0.02 if value else 0
        def verify(state, *, exact=False):
            volume=state.attributes.get("volume_level")
            return (type(volume) in (int,float)
                    and abs(volume-data["volume_level"])<=(0 if exact else tolerance))
    elif op=="timer_start":
        seconds=int(Decimal(str(value))*int(rule.factor))
        if not 1<=seconds<=86400:
            raise Invalid("Duration outside limits")
        hours,remainder=divmod(seconds,3600)
        minutes,seconds=divmod(remainder,60)
        service="start"
        data["duration"]=f"{hours}:{minutes:02}:{seconds:02}"
        verify=lambda s: s.state=="active" and s.attributes.get("duration")==data["duration"]
    elif op=="timer_cancel":
        service="cancel"
        verify=lambda s: s.state=="idle"
    else:
        raise Invalid("Unsupported device action")
    state=hass.states.get(eid)
    if already_satisfied and state is not None and (verify(state,exact=True) if op=="volume" else verify(state)):
        return rule.label+": "+msg(language,"Zielzustand bereits erreicht.","Target state already reached.")
    await hass.services.async_call(domain,service,data,blocking=True,context=context)
    for _ in range(10):
        state=hass.states.get(eid)
        if state is not None and verify(state):
            return rule.label+": "+msg(language,"Zielzustand bestätigt.","Target state verified.")
        await asyncio.sleep(.2)
    return rule.label+": "+msg(language,"Zielzustand nicht bestätigt.","Target state not verified.")


async def eligible(hass, context, rules, options):
    return {r.id:r for r in rules if r.enabled and (r.operation not in CONTROL_OPS or options["allow_control"]) and await allowed(hass,context,r,options)}

async def execute(hass, context, rule, value, options, text, language, *, confirmed=False, quality_details=None):
    if not await allowed(hass,context,rule,options):
        raise Invalid("Permission denied")
    op = rule.operation
    eid = rule.entities[0]
    profiles=(rule.quality,) if rule.quality else rule.operand_quality
    if profiles:
        now=dt_util.utcnow()
        results=[]
        notes=[]
        for index,profile in enumerate(profiles):
            samples={}
            for source in profile.sources:
                state=hass.states.get(source.entity_id)
                status=hass.states.get(source.status_entity) if source.status_entity else None
                receipt=hass.states.get(source.receipt_entity) if source.receipt_entity else None
                if state is not None:
                    samples[source.entity_id]=Sample(state.state,state.attributes.get("unit_of_measurement",""),
                        getattr(state,"last_reported",None),state.last_updated,
                        timestamp(state.attributes.get("data_captured_at")),
                        status.state if status else None,timestamp(receipt.state) if receipt else None,
                        getattr(status,"last_reported",None) if status else None)
            result=select_quality(profile,samples,now)
            results.append(result)
            if quality_details is not None:
                source_status=dict(result.sources)
                source_details=[]
                for source in profile.sources:
                    sample=samples.get(source.entity_id)
                    stamp=getattr(sample,source.clock,None) if sample else None
                    age=age_seconds(now,stamp)
                    source_details.append({"entity":source.entity_id,"status":source_status[source.entity_id],"age_seconds":age,
                                           "max_age":source.max_age,"clock":source.clock,"kind":source.kind})
                quality_details.append({"route":rule.id,"operand":index,"status":result.status,"source":result.source,
                    "kind":result.kind,"clock":result.clock,"age_seconds":result.age_seconds,"sources":source_details})
            if result.value is None:
                continue
            if result.status=="pv_zero_assumed":
                notes.append(msg(language,"PV-Erzeugung mit 0 W angenommen" if rule.operand_quality else "0 W angenommen, nicht gemessen","PV generation assumed 0 W" if rule.operand_quality else "0 W assumed, not measured"))
                continue
            if result.status!="ok" or result.kind!="measured":
                source_state=hass.states.get(result.source)
                name=source_state.name if source_state else result.source
                details=[msg(language,"Quelle: ","Source: ")+name]
                details.append((msg(language,"Messung vor ","Measured ") if result.clock=="captured" else
                    msg(language,"HA-Datenstand vor ","HA timestamp age "))+str(round(result.age_seconds/60,1))+msg(language," Minuten"," minutes"))
                if result.kind=="estimated":
                    details.append(msg(language,"geschätzt, keine bestätigte aktuelle Messung","estimated, current measurement not confirmed"))
                elif result.kind=="reported" and result.clock!="captured":
                    details.append(msg(language,"zuletzt gemeldet, Messzeit nicht bestätigt","last reported, measurement time unverified"))
                if result.status=="conflict":
                    details.append(msg(language,"Quellen widersprechen sich; bevorzugte Quelle","sources disagree; preferred source"))
                if result.source!=profile.sources[0].entity_id:
                    details.append(msg(language,"Ersatzquelle","fallback source"))
                notes.append(", ".join(details))
        if any(r.value is None for r in results):
            raise Invalid("Unavailable data")
        if rule.operand_quality:
            ages=[r.age_seconds for r in results if r.status!="pv_zero_assumed"]
            if ages and max(ages)-min(ages)>rule.max_skew_seconds:
                if quality_details is not None:
                    for d in quality_details:
                        if d["route"]==rule.id:
                            d["status"]="time_skew"
                raise Invalid("Source timestamps differ")
            try:
                value_text=calculate(rule,[r.value for r in results])
            except Invalid:
                if quality_details is not None:
                    for d in quality_details:
                        if d["route"]==rule.id:
                            d["status"]="inconsistent_balance"
                raise
        else:
            value_text=f"{results[0].value:.{rule.decimals}f}"
        if language.startswith("de"):
            value_text=value_text.replace(".",",")
        return f"{rule.label}: {value_text} {profiles[0].unit}"+("; "+"; ".join(notes) if notes else "")+"."
    states = [hass.states.get(e) for e in rule.entities]
    if any(s is None or s.state=="unavailable" or (s.state=="unknown" and not (op=="routine" and i==0 and eid.startswith("scene."))) for i,s in enumerate(states)):
        raise Invalid("Unavailable entity")
    if rule.max_age:
        ages=[age_seconds(dt_util.utcnow(),state_stamp(s, bool(rule.module))) for s in states]
        if any(age is None or not 0<=age<=rule.max_age for age in ages):
            raise Invalid("State is too old")
    if op in CONTROL_OPS:
        if not options["allow_control"] or not (command_matches(text,rule,value) or (confirmed and options["confirm_semantic_writes"] and rule.operation in CONFIRMABLE_OPS)):
            raise Invalid("Action not explicitly allowed")
        domain = eid.split(".")[0]
        data = {"entity_id":eid}
        if op=="routine":
            expected=dict(zip(rule.entities[1:],rule.verify_states))
            def matches():
                return all((s:=hass.states.get(e)) is not None and s.state==v for e,v in expected.items())
            if matches():
                return rule.label+": "+msg(language,"Zielzustand bereits vorhanden; Routine nicht erneut ausgeführt.","Target state already present; routine not repeated.")
            service="trigger" if domain=="automation" else "turn_on"
            if domain=="automation":
                data["skip_condition"]=False
            await hass.services.async_call(domain,service,data,blocking=True,context=context)
            for _ in range(25):
                if matches():
                    return rule.label+": "+msg(language,"Konfigurierter Zielzustand bestätigt.","Configured target state verified.")
                await asyncio.sleep(.2)
            return rule.label+": "+msg(language,"Zielzustand nicht bestätigt.","Target state not verified.")
        if op in {"on","off"}:
            service = "turn_"+op
            verify = lambda s: s.state == op
        elif op == "brightness":
            service="turn_on"
            data["brightness_pct"]=value
            verify=lambda s: s.state=="on" and abs((s.attributes.get("brightness") or 0)*100/255-value)<=2
        elif op == "dim_relative":
            brightness=states[0].attributes.get("brightness")
            if states[0].state!="on" or not isinstance(brightness,(int,float)):
                raise Invalid("Current brightness unavailable")
            target=max(1,min(100,brightness*100/255+rule.factor))
            service="turn_on"
            data["brightness_pct"]=round(target)
            verify=lambda s: s.state=="on" and abs((s.attributes.get("brightness") or 0)*100/255-target)<=2
        elif op in DEVICE_COMMAND_OPS:
            return await execute_native_device(hass,context,rule,value,language)
        elif op == "todo_add":
            async def count_item():
                result=await hass.services.async_call("todo","get_items",{"entity_id":eid,"status":"needs_action"},blocking=True,return_response=True,context=context)
                items=(result or {}).get(eid,{}).get("items",[])
                return sum(str(i.get("summary","")).casefold()==value.casefold() for i in items)
            before=await count_item()
            await hass.services.async_call("todo","add_item",{"entity_id":eid,"item":value},blocking=True,context=context)
            if await count_item()>before:
                return rule.label+": "+msg(language,"Eintrag bestätigt.","Item verified.")
            return rule.label+": "+msg(language,"Zielzustand nicht bestätigt.","Target state not verified.")
        elif op == "temperature":
            state=states[0]
            if not state.attributes.get("min_temp",10)<=value<=state.attributes.get("max_temp",30):
                raise Invalid("Outside thermostat limits")
            service="set_temperature"
            data["temperature"]=value
            verify=lambda s: abs(s.attributes.get("temperature",-100)-value)<=0.2
        await hass.services.async_call(domain,service,data,blocking=True,context=context)
        for _ in range(10):
            s=hass.states.get(eid)
            if s and verify(s):
                return rule.label+": "+msg(language,"Zielzustand bestätigt.","Target state verified.")
            await asyncio.sleep(.2)
        return rule.label+": "+msg(language,"Zielzustand nicht bestätigt.","Target state not verified.")
    if op == "forecast":
        result=await hass.services.async_call("weather","get_forecasts",{"entity_id":eid,"type":"daily"},blocking=True,return_response=True,context=context)
        if not await allowed(hass,context,rule,options):
            raise Invalid("Permission denied")
        day=dt_util.now().date()+timedelta(days=rule.period=="tomorrow")
        for f in (result or {}).get(eid,{}).get("forecast",[]):
            dt=dt_util.parse_datetime(f.get("datetime",""))
            if dt and dt_util.as_local(dt).date()==day:
                conditions={"snowy-rainy":"Schneeregen","snowy":"Schnee","rainy":"Regen","cloudy":"bewölkt","sunny":"sonnig","fog":"Nebel","partlycloudy":"teilweise bewölkt"}
                condition=f.get("condition","unknown")
                if language.startswith("de"):
                    condition=conditions.get(condition,condition)
                unit=states[0].attributes.get("temperature_unit","")
                return f"{rule.label}: {condition}, {f.get('templow','–')} bis {f.get('temperature','–')} {unit}." if language.startswith("de") else f"{rule.label}: {condition}, {f.get('templow','–')} to {f.get('temperature','–')} {unit}."
        raise Invalid("No forecast for requested day")
    if op == "list":
        from .device_types import shopping_items, shopping_read_answer
        from .shopping_intent import ShoppingRead

        if isinstance(value,ShoppingRead):
            rows=await shopping_items(hass,context,eid,status=None if value.kind=="item" else "needs_action")
            if not await allowed(hass,context,rule,options):
                raise Invalid("Permission denied")
            return shopping_read_answer(rows,value,language)
        result=await hass.services.async_call("todo","get_items",{"entity_id":eid,"status":"needs_action"},blocking=True,return_response=True,context=context)
        if not await allowed(hass,context,rule,options):
            raise Invalid("Permission denied")
        items=(result or {}).get(eid,{}).get("items",[])
        return rule.label+": "+(", ".join(str(i.get("summary",""))[:100] for i in items[:10]) or msg(language,"Keine offenen Einträge.","No open items."))
    if op == "frigate_events":
        result=await query_events(hass,rule,options,language)
        if not await allowed(hass,context,rule,options):
            raise Invalid("Permission denied")
        return result
    if op == "events":
        start=dt_util.now()
        if rule.period in {"today","tomorrow"}:
            start=start.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=rule.period=="tomorrow")
        end=(start.astimezone(timezone.utc)+timedelta(days=7 if rule.period=="next7d" else 1)) if rule.period in {"next24h","next7d"} else start+timedelta(days=1)
        result=await hass.services.async_call("calendar","get_events",{"entity_id":eid,"start_date_time":start.isoformat(),"end_date_time":end.isoformat()},blocking=True,return_response=True,context=context)
        if not await allowed(hass,context,rule,options):
            raise Invalid("Permission denied")
        items=(result or {}).get(eid,{}).get("events",[])
        return rule.label+": "+("; ".join((local_event_start(i.get("start"),language) if rule.module else str(i.get("start","")))+" "+str(i.get("summary",""))[:100] for i in items[:5]) or msg(language,"Keine Termine im gewählten Zeitraum.","No events in the selected period."))
    if rule.module and op=="read" and rule.attribute:
        problem=read_attribute_problem(eid.split(".",1)[0],rule.attribute,states[0].state,states[0].attributes.get(rule.attribute))
        if problem:
            raise Invalid(problem)
    values=[s.attributes.get(rule.attribute) if rule.attribute else s.state for s in states]
    units=[s.attributes.get("unit_of_measurement","") for s in states]
    if op in {"sum","balance"} and (not units[0] or len(set(units))!=1):
        raise Invalid("Source units differ")
    if op=="balance" and units[0] not in {"W","kW"}:
        raise Invalid("Power units required")
    result=calculate(rule,values)
    if language.startswith("de"):
        try:
            float(result)
            result=result.replace(".",",")
        except ValueError:
            pass
    if rule.module and op=="read" and not rule.attribute and states[0].attributes.get("device_class")=="timestamp":
        event_time=timestamp(values[0])
        if event_time is None:
            raise Invalid("Invalid timestamp value")
        result=dt_util.as_local(event_time).strftime("%d.%m.%Y um %H:%M Uhr" if language.startswith("de") else "%Y-%m-%d %H:%M")
    elif rule.module and op=="read" and language.startswith("de"):
        result=dict(rule.state_labels).get(str(values[0]),translated_state(eid.split(".",1)[0], states[0].attributes.get("device_class",""),rule.attribute,result))
    unit=rule.unit or (units[0] if not rule.attribute else "")
    stamp=dt_util.as_local(state_stamp(states[0],bool(rule.module))).strftime("%d.%m. %H:%M")
    suffix=("; "+msg(language,"HA-Stand","HA timestamp")+" "+stamp) if rule.module or states[0].attributes.get("device_class")=="battery" else ""
    if rule.response_template:
        import re
        values={"label":rule.label,"value":result,"unit":unit,"timestamp":stamp}
        response=re.sub(r"\{(label|value|unit|timestamp)\}",lambda match:values[match.group(1)],rule.response_template)
        if suffix and "{timestamp}" not in rule.response_template:
            response+=suffix
        return response
    return f"{rule.label}: {result}"+(f" {unit}" if unit else "")+suffix+"."
