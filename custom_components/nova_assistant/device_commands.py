"""Registry-bound native commands matched against explicit local templates."""
from dataclasses import dataclass, field
from decimal import Decimal
import hashlib
from math import ceil, isfinite
import re

from .approvals import ApprovalError, parse_catalog
from .const import DEFAULTS
from .core import (
    CONTROL_OPS, DEVICE_COMMAND_OPS, DEVICE_PREVIEW_OPS, DEVICE_READ_DOMAINS, DEVICE_TYPE_PREVIEWS,
    SWITCH_OPS, RELAY_OPS, SHOPPING_OPS, VACUUM_OPS,
    Rule, command_matches, confirmation_answer, exact_read, explicit_control, looks_like_read_command,
)
from .data_quality import age_seconds, timestamp
from .device_types import ShoppingDuplicate, ShoppingItemUnresolved, has_feature, shopping_feature, shopping_items, shopping_review, type_preview, vacuum_review
from .shopping_intent import followup_items, implicit_items, interpret as shopping_intent, shopping_frame, valid_items
from .language_fragments import frame
from .semantic_numbers import normalize_quantities, number
from .semantic_contract import identify_target, words
from .read_names import aliases_for_read

_SWITCH_PLATFORMS = frozenset({"shelly","tplink","hue","matter","esphome","tasmota","zha","zwave_js"})
_DURATION_UNITS = {
    1: frozenset({"sekunde","sekunden","second","seconds"}),
    60: frozenset({"minute","minuten","minutes"}),
    3600: frozenset({"stunde","stunden","hour","hours"}),
}
_PERCENT_UNITS = frozenset({"prozent","percent","%"})
_MULTI_OR_IMPLICIT = re.compile(
    r"\b(?:und|and|dann|then|oder|or|alle|all|beide|both|kein\w*|nicht|not|ohne|without|weder)\b|[;?!\n]"
)
_NUMERIC = frozenset({"volume","timer_start","climate_setpoint_preview","number_preview"})
_TEXT_SLOTS = {**dict.fromkeys(SHOPPING_OPS|{"select_preview"},"{text}"),"time_preview":"{time}"}
_CELSIUS_UNITS = frozenset({"grad","grad celsius","°c","celsius"})
_TRACK_OPS = frozenset({"media_next_track","media_previous_track"})
_TARGET_DOMAINS = frozenset({"switch","light","media_player","timer","climate","todo","vacuum",
                             "select","number","time","button","cover"})
_GENERIC_NAMES = frozenset((
    "ein aus an on off sie es it them der die das den dem the bitte please "
    "timer licht light steckdose outlet switch radio sonos lautsprecher speaker player musik music medien media thermostat thermometers sauger staubsauger vacuum liste list taste button relais"
).split())


class AmbiguousCommand(ApprovalError):
    """More than one configured rule or registry target fits."""


@dataclass(frozen=True)
class Match:
    rule: Rule
    value: int | float | str | tuple[str, ...] | None
    template: str = ""
    spoken: str = field(default="",compare=False)
    semantic_read: bool = False
    shopping_origin: str = ""


@dataclass(frozen=True)
class Review:
    value: int | float | str | tuple[str, ...] | None
    policy: bytes
    label: str
    state_stamp: tuple | None
    template: str
    reading: tuple[str, str] | None = None
    spoken: str = ""
    item_uid: str | tuple[str, ...] | None = None
    shopping_origin: str = ""


def _polite_phrase(phrase):
    """Normalize courtesy at the edges or right after a known imperative."""
    plain=re.sub(r"^bitte(?:,? )", "", phrase, count=1)
    plain=re.sub(r"(?:,? )bitte$", "", plain, count=1)
    return re.sub(r"^(schalte|mach|mache|stelle|starte|pausiere|stoppe|setze|wechsle) bitte ",
                  lambda match: match[1]+" ",plain,count=1)


def _matches_template(text, rule, template):
    template=_polite_phrase(shopping_frame(template) if rule.operation in SHOPPING_OPS else frame(template))
    if rule.operation in _TEXT_SLOTS:
        placeholder=_TEXT_SLOTS[rule.operation]
        if template.count(placeholder)!=1:
            return ()
        value_pattern=(r"([0-9]{2}:[0-9]{2}(?::[0-9]{2})?)" if placeholder=="{time}"
                       else r"([\w][\w -]{0,79})")
        match=re.fullmatch(re.escape(template).replace(re.escape(placeholder),value_pattern),text)
        return (match[1].strip(),) if match else ()
    if rule.operation=="number_preview":
        slot=r"([0-9]{1,5}(?:[.,][0-9]{1,2})?)"
        if template.count("{value}")!=1:
            return ()
        if rule.unit and not re.match(r" "+re.escape(frame(rule.unit))+r"(?!\w)",
                                      template.partition("{value}")[2]):
            return ()
        match=re.fullmatch(re.escape(template).replace(re.escape("{value}"),slot),text)
        return (Decimal(match[1].replace(",",".")),) if match else ()
    if rule.operation not in _NUMERIC:
        return (None,) if text==template else ()
    units={"volume":_PERCENT_UNITS,"climate_setpoint_preview":_CELSIUS_UNITS}.get(rule.operation)
    if units is None:
        units=_DURATION_UNITS[rule.factor]
    unit_pattern="|".join(re.escape(unit) for unit in sorted(units))
    if (template.count("{value}")!=1
            or not re.search(r"\{value\}\s*(?:"+unit_pattern+r")(?!\w)",template)):
        return ()
    phrase=normalize_quantities(text,units)
    if _MULTI_OR_IMPLICIT.search(phrase):
        return ()
    slot=r"([0-9]{1,5}(?:[.,][0-9]{1,2})?|[a-zäöüß]+)"
    percent=re.search(r"\{value\}\s*(?:prozent|%)(?!\w)",template) if rule.operation=="volume" else None
    if percent:
        pattern=re.escape(template[:percent.start()])+slot+r"(?: prozent| ?%)"+re.escape(template[percent.end():])
    else:
        pattern=re.escape(template).replace(re.escape("{value}"),slot)
    match=re.fullmatch(pattern,phrase)
    if not match:
        return ()
    token=match[1]
    converted=Decimal(token.replace(",",".")) if token[0].isdigit() else number(token)
    return (converted,) if converted is not None else ()


def candidates(text, rules):
    """Include disabled and denied matches in the ambiguity check."""
    if not frame(text) or re.search(r"[;\n]",text):
        return ()
    spoken=frame(text)
    phrase=_polite_phrase(spoken)
    matches={}
    for rule in rules:
        if rule.operation not in DEVICE_COMMAND_OPS:
            continue
        if rule.operation in SHOPPING_OPS | {"shopping_status"} and rule.commands:
            natural=shopping_intent(text,rule.label)
            if natural and natural[0]==rule.operation:
                value=natural[1]
                matches.setdefault((rule,value),Match(rule,value,rule.commands[0],shopping_frame(text)))
                continue
        if rule.operation in DEVICE_READ_DOMAINS:
            if (looks_like_read_command(text) or looks_like_read_command(phrase)
                    or explicit_control(phrase,scoped=True)):
                continue
        elif "?" in text or not explicit_control(phrase,scoped=True):
            continue
        if rule.operation not in _NUMERIC and _MULTI_OR_IMPLICIT.search(phrase):
            continue
        literal_phrase=_polite_phrase(shopping_frame(text)) if rule.operation in SHOPPING_OPS else phrase
        for template in rule.commands:
            for value in _matches_template(literal_phrase,rule,template):
                value=float(value) if isinstance(value,(Decimal,int)) else value
                # Equivalent wording within one rule does not name another action.
                matches.setdefault((rule,value),Match(rule,value,template,spoken))
    # Other control rules participate in collisions, but stay on their existing path.
    legacy_matches=(Match(rule,value) for value in {item.value for item in matches.values()} for rule in rules
                    if rule.operation in CONTROL_OPS-DEVICE_COMMAND_OPS
                    and (command_matches(text,rule,value) or ("?" not in text and command_matches(phrase,rule,value))))
    return (*matches.values(),*legacy_matches)


def _valid_value(rule, value):
    if rule.operation in SHOPPING_OPS:
        return valid_items(value)
    if rule.operation=="shopping_status":
        return value in (None,"items")
    if rule.operation in _TEXT_SLOTS:
        return isinstance(value,str) and 1<=len(value)<=80 and value.isprintable()
    if rule.operation in {"climate_setpoint_preview","number_preview"}:
        return type(value) in (int,float) and isfinite(value)
    if rule.operation=="volume":
        return type(value) in (int,float) and 0<=value<=100
    if rule.operation=="timer_start":
        if type(value) not in (int,float) or not 0<value<=86400:
            return False
        seconds=Decimal(str(value))*int(rule.factor)
        return 1<=seconds<=86400 and seconds==int(seconds)
    return value is None


def _remaining(state, now):
    if state.state=="active":
        deadline=timestamp(state.attributes.get("finishes_at"))
        remaining=age_seconds(deadline,now)
    else:
        raw=state.attributes.get("remaining")
        match=re.fullmatch(r"([0-9]{1,2}):([0-5][0-9]):([0-5][0-9])",raw) if isinstance(raw,str) else None
        remaining=sum(int(part)*factor for part,factor in zip(match.groups(),(3600,60,1))) if match else None
    if remaining is None or not 0<remaining<=86400:
        raise ApprovalError("Timer remaining time unavailable")
    return ceil(remaining)


def _climate_reading(hass, state, operation, value):
    attrs=state.attributes
    unit=getattr(getattr(getattr(hass,"config",None),"units",None),"temperature_unit",None)
    if unit not in {"°C","°F"}:
        raise ApprovalError("Thermostat temperature unit unavailable")
    if operation=="climate_status":
        statuses={"off":("Aus","Off"),"heat":("Heizen","Heating mode"),"cool":("Kühlen","Cooling mode"),
                  "heat_cool":("Heizen oder kühlen","Heating or cooling"),"auto":("Automatik","Automatic")}
        if state.state not in statuses:
            raise ApprovalError("Thermostat mode unavailable")
        return tuple(label+"." for label in statuses[state.state])
    if operation=="climate_temperature":
        current=attrs.get("current_temperature")
        if type(current) not in (int,float) or not isfinite(current):
            raise ApprovalError("Thermostat reading unavailable")
        return (f"Aktuell {current:g} {unit}.",f"Currently {current:g} {unit}.")

    from homeassistant.components.climate import ClimateEntityFeature
    features=attrs.get("supported_features")
    low,high,step=(attrs.get(key) for key in ("min_temp","max_temp","target_temp_step"))
    if (unit!="°C" or state.state not in {"heat","cool"} or attrs.get("target_temp_low") is not None
            or attrs.get("target_temp_high") is not None or not isinstance(features,int) or isinstance(features,bool)
            or features<0 or not features & ClimateEntityFeature.TARGET_TEMPERATURE
            or not all(type(n) in (int,float) and isfinite(n) for n in (low,high,step,attrs.get("temperature")))
            or not low<=value<=high or step<=0):
        raise ApprovalError("Single Celsius setpoint unavailable or outside limits")
    offset=(Decimal(str(value))-Decimal(str(low)))/Decimal(str(step))
    if offset!=offset.to_integral_value():
        raise ApprovalError("Temperature is off the device step")
    return (f"{value:g} °C liegt im Bereich {low:g}–{high:g} °C bei Schrittweite {step:g}.",
            f"{value:g} °C is within {low:g}–{high:g} °C with a step of {step:g}.")


async def review(hass, entry, context, options, match, *, shopping_snapshot=True):
    from homeassistant.components.media_player import MediaPlayerEntityFeature
    from homeassistant.helpers import device_registry as dr, entity_registry as er
    from homeassistant.util import dt as dt_util

    from .executor import allowed

    rule,value=match.rule,match.value
    if not _valid_value(rule,value):
        raise ApprovalError("invalid_command_value")
    if rule.operation in SHOPPING_OPS:
        from .executor import permission_denial

        denial=await permission_denial(hass,context,rule,options,device_command=True)
        if denial is not None:
            raise ApprovalError(denial)
    elif not await allowed(hass,context,rule,options,device_command=True):
        raise ApprovalError("Device command not permitted")
    if ({**DEFAULTS,**entry.data,**entry.options}!=options
            or getattr(entry.state,"value",None)!="loaded"):
        raise ApprovalError("Device policy changed")

    eid=rule.entities[0]
    registry=er.async_get(hass)
    row=registry.async_get(eid)
    state=hass.states.get(eid)
    if row is None or state is None or state.state in {"unknown","unavailable"}:
        raise ApprovalError("Device unavailable")
    if rule.max_age:
        age=age_seconds(dt_util.utcnow(),state.last_updated)
        if age is None or not 0<=age<=rule.max_age:
            raise ApprovalError("Device state is stale")

    domain=eid.split(".",1)[0]
    grant=parse_catalog(options["approval_catalog"]).entries[eid]
    attrs=state.attributes
    if any(key in attrs for key in ("entity_id","members")) or ("group_members" in attrs and domain!="media_player"):
        raise ApprovalError("Device groups require separate review")
    if attrs.get("assumed_state") is True and rule.operation in (
            DEVICE_READ_DOMAINS.keys() | RELAY_OPS | VACUUM_OPS.keys()):
        raise ApprovalError("Device state is assumed")
    state_stamp=None
    item_uid=None
    reading=None
    if domain=="timer":
        if row.platform!="timer" or state.state not in {"idle","active","paused"}:
            raise ApprovalError("Native timer required")
        if rule.operation=="timer_start" and state.state!="idle":
            raise ApprovalError("Timer already running or paused")
        if rule.operation=="timer_pause" and state.state!="active":
            raise ApprovalError("Only an active timer can be paused")
        if rule.operation=="timer_resume" and state.state!="paused":
            raise ApprovalError("Only a paused timer can be resumed")
        if rule.operation in {"timer_pause","timer_resume"}:
            _remaining(state,dt_util.utcnow())
        if rule.operation=="timer_remaining":
            if state.state=="idle":
                reading=("Der Timer ist inaktiv.","The timer is idle.")
            else:
                remaining=_remaining(state,dt_util.utcnow())
                de,en=("Pausiert","Paused") if state.state=="paused" else ("Läuft","Running")
                minutes,seconds=divmod(remaining,60)
                reading=(f"{de}, noch {minutes} Min. {seconds} Sek.",f"{en}, {minutes} min {seconds} sec remaining.")
        state_stamp=(state.state,state.last_changed,attrs.get("finishes_at"),attrs.get("remaining"))
    elif domain=="todo":
        if row.platform!="shopping_list":
            raise ApprovalError("Local shopping list required")
        if rule.operation=="shopping_status":
            text=state.state
            if not isinstance(text,str) or not re.fullmatch(r"[0-9]{1,5}",text):
                raise ApprovalError("Shopping count unavailable")
            reading=(f"Offene Einkäufe: {text}.",f"Open shopping items: {text}.")
    else:
        device=dr.async_get(hass).async_get(row.device_id) if row.device_id else None
        if not device or (row.area_id or device.area_id)!=grant.area:
            raise ApprovalError("Device area changed")
        if domain=="switch":
            relay=rule.operation in RELAY_OPS | {"relay_status"}
            supported=({"shelly","mqtt"} if relay else _SWITCH_PLATFORMS)
            expected_class={"switch","outlet",None} if relay else {"outlet"}
            if (row.platform not in supported or attrs.get("device_class") not in expected_class
                    or state.state not in {"on","off"}):
                raise ApprovalError("Reviewed direct switch required")
            if relay and rule.operation in RELAY_OPS:
                if any(({**item.data,**item.options}).get("entity_id")==eid
                       for item in hass.config_entries.async_entries("switch_as_x")):
                    raise ApprovalError("Relay also belongs to a switch-as-x wrapper")
                state_stamp=(state.state,state.last_changed)
            if rule.operation in {"switch_status","relay_status"}:
                reading=("Eingeschaltet.","On.") if state.state=="on" else ("Ausgeschaltet.","Off.")
        elif domain=="media_player":
            members=attrs.get("group_members")
            if rule.operation=="tv_status":
                if (row.platform not in {"cast","sony_bravia"} or attrs.get("device_class")!="tv"
                        or members not in (None,[eid],(eid,)) or state.state not in
                        {"on","off","idle","playing","paused","buffering","standby"}):
                    raise ApprovalError("Known TV state required")
                de={"on":"Ein","off":"Aus","idle":"Bereit","playing":"Spielt","paused":"Pausiert",
                    "buffering":"Puffert","standby":"Bereitschaft"}
                reading=(de[state.state]+".",state.state.capitalize()+".")
            elif row.platform!="sonos" or members not in ([eid],(eid,)):
                raise ApprovalError("Standalone Sonos required")
            elif rule.operation=="media_status":
                statuses={"playing":("Spielt.","Playing."),"paused":("Pausiert.","Paused."),
                          "idle":("Keine Wiedergabe.","Idle."),"buffering":("Puffert.","Buffering.")}
                reading=statuses.get(state.state)
                if reading is None:
                    raise ApprovalError("Playback status unavailable")
            elif rule.operation=="media_volume_status":
                level=attrs.get("volume_level")
                if type(level) not in (int,float) or not 0<=level<=1:
                    raise ApprovalError("Volume status unavailable")
                percent=format((Decimal(str(level))*100).normalize(),"f")
                de=f"Eingestellte Lautstärke {percent.replace('.',',')} Prozent."
                en=f"Volume setting {percent} percent."
                if attrs.get("is_volume_muted") is True:
                    de+=" Stummgeschaltet."
                    en+=" Muted."
                reading=(de,en)
            else:
                feature_names={"media_play":"PLAY","media_resume":"PLAY","media_pause":"PAUSE","volume":"VOLUME_SET",
                               "media_next_track":"NEXT_TRACK","media_previous_track":"PREVIOUS_TRACK"}
                required=getattr(MediaPlayerEntityFeature,feature_names[rule.operation],0)
                features=attrs.get("supported_features")
                if not isinstance(features,int) or isinstance(features,bool) or features<0 or not features & required:
                    raise ApprovalError("Sonos capability unavailable")
                if ((rule.operation=="media_resume" and state.state!="paused")
                        or (rule.operation in _TRACK_OPS and state.state!="playing")):
                    raise ApprovalError("Playback state does not support this operation")
                if rule.operation in DEVICE_PREVIEW_OPS:
                    # HA may retain an old group list while resolving unknown
                    # members. New queue controls must never dispatch from it.
                    reading={
                        "media_resume":("Wiedergabe fortsetzen.","Resume playback."),
                        "media_next_track":("Nächster Titel.","Next track."),
                        "media_previous_track":("Vorheriger Titel.","Previous track."),
                    }[rule.operation]
        elif domain=="vacuum":
            reading=vacuum_review(row,state,rule.operation)
            state_stamp=(state.state,state.last_changed)
        elif rule.operation in DEVICE_TYPE_PREVIEWS:
            if row.platform in {"group","template"}:
                raise ApprovalError("Individual device required for simulation")
            reading=type_preview(state,rule.operation,value,rule.unit)
        else:
            if (row.platform=="group"
                    or (row.platform in {"template","generic_thermostat"} and rule.operation in DEVICE_PREVIEW_OPS)):
                raise ApprovalError("Individual thermostat required")
            reading=_climate_reading(hass,state,rule.operation,value)

    # Include other names even if they are disabled, unavailable or read-only.
    names={}
    for candidate in registry.entities.values():
        other=candidate.entity_id
        if other.split(".",1)[0] not in _TARGET_DOMAINS:
            continue
        live=hass.states.get(other)
        aliases=(candidate.name,candidate.original_name,live.name if live else None,
                 *(getattr(candidate,"aliases",()) or ()))
        names[other]=tuple(a for a in aliases if isinstance(a,str) and 1<=len(a)<=120)
    for live in hass.states.async_all():
        if live.entity_id not in names and live.entity_id.split(".",1)[0] in _TARGET_DOMAINS and 1<=len(live.name)<=120:
            names[live.entity_id]=(live.name,)
    try:
        label_template=re.sub(r"\{(?:value|text|time)\}","",match.template)
        target=identify_target(label_template,names,
                               ignored=_GENERIC_NAMES,exact_only=True)
        qualified=aliases_for_read(frame(match.spoken),names,{})[0] if match.semantic_read else ()
        spoken_target=identify_target(match.spoken,names,ignored=_GENERIC_NAMES,
                                      qualified=qualified,exact_only=not match.semantic_read) if match.spoken else target
    except ApprovalError as err:
        raise AmbiguousCommand("Ambiguous device name") from err
    list_intent=shopping_intent(match.spoken,rule.label) if domain=="todo" else None
    shopper={"implicit":implicit_items,"followup":followup_items}.get(match.shopping_origin)
    inferred_list=shopper is not None and rule.operation=="shopping_add" and shopper(match.spoken)==value
    generic_list=((list_intent==(rule.operation,value) or inferred_list) and spoken_target is None
                  and {row.entity_id for row in registry.entities.values()
                       if row.entity_id.startswith("todo.") and row.platform=="shopping_list"}=={eid})
    if target is None or target.entity!=eid or (not generic_list and
                                                (spoken_target is None or spoken_target.entity!=eid)):
        raise ApprovalError("Explicit unique device name required")
    if rule.operation in SWITCH_OPS | RELAY_OPS:
        start,end=target.span
        tokens=words(match.template)
        action=set(tokens[:start]+tokens[end:])
        on=bool(action & {"an","ein","on","einschalten"})
        off=bool(action & {"aus","off","ausschalten"})
        if on==off or on!=rule.operation.endswith("_on"):
            raise ApprovalError("Explicit outlet direction required")

    duplicate=None
    if rule.operation in SHOPPING_OPS:
        if not has_feature(state,shopping_feature(rule.operation)):
            raise ApprovalError("Shopping list capability unavailable")
        if shopping_snapshot:
            try:
                item_uid=await shopping_review(hass,context,eid,state,rule.operation,value)
            except ShoppingDuplicate as err:
                duplicate=err
    elif rule.operation=="shopping_status" and value=="items" and shopping_snapshot:
        open_items=await shopping_items(hass,context,eid)
        entries=", ".join(summary for _,summary in open_items[:20])
        if len(open_items)>20:
            entries+=f" (+{len(open_items)-20})"
        reading=(f"Offene Einkäufe: {entries}.",f"Open shopping items: {entries}.") if entries else (
            "Die Einkaufsliste ist leer.","The shopping list is empty.")
    if rule.operation in SHOPPING_OPS or (rule.operation=="shopping_status" and value=="items"):
        if (not await allowed(hass,context,rule,options,device_command=True)
                or {**DEFAULTS,**entry.data,**entry.options}!=options
                or getattr(entry.state,"value",None)!="loaded" or hass.states.get(eid) is not state
                or (rule.operation in SHOPPING_OPS and not has_feature(state,shopping_feature(rule.operation)))):
            raise ApprovalError("Shopping list permission or state changed")

    if duplicate:
        raise duplicate
    policy=hashlib.sha256(repr(options).encode()).digest()
    return Review(value,policy,state.name,state_stamp,match.template,reading,match.spoken,item_uid,match.shopping_origin)

async def preview(hass, entry, context, options, rules, text):
    """Run the Test Lab review without arming confirmation or dispatching."""
    matches=candidates(text,rules)
    result={"simulation":True,"status":"unresolved"}
    if confirmation_answer(text) is not None:
        result["status"]="no_confirmation"
    elif len(matches)>1 or (matches and exact_read(text,{r.id:r for r in rules if r.enabled})):
        result["status"]="ambiguous"
    elif matches:
        match=matches[0]
        try:
            reviewed=await review(hass,entry,context,options,match)
        except AmbiguousCommand:
            result["status"]="ambiguous"
        except ApprovalError:
            result["status"]="rejected"
        else:
            status="ready" if match.rule.operation=="shopping_add" else "confirmation_required"
            if match.rule.operation in DEVICE_PREVIEW_OPS:
                status="simulation_only"
            elif reviewed.reading is not None:
                status="read_only"
            result.update(status=status,route=match.rule.id,operation=match.rule.operation,
                          label=reviewed.label,value=match.value)
            if reviewed.reading is not None:
                result["reading"]={"de":reviewed.reading[0],"en":reviewed.reading[1]}
    return result
