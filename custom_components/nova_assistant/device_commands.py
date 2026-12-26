"""Registry-bound native commands matched against explicit local templates."""
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import re

from .approvals import ApprovalError, parse_catalog
from .const import DEFAULTS
from .core import CONTROL_OPS, DEVICE_COMMAND_OPS, SWITCH_OPS, Rule, command_matches, confirmation_answer, exact_read, explicit_control
from .language_fragments import frame
from .semantic_numbers import normalize_quantities, number
from .semantic_contract import identify_target, words

_SWITCH_PLATFORMS = frozenset({"shelly","tplink","hue","matter","esphome","tasmota","zha","zwave_js"})
_DURATION_UNITS = {
    1: frozenset({"sekunde","sekunden","second","seconds"}),
    60: frozenset({"minute","minuten","minutes"}),
    3600: frozenset({"stunde","stunden","hour","hours"}),
}
_PERCENT_UNITS = frozenset({"prozent","percent","%"})
_MULTI_OR_IMPLICIT = re.compile(
    r"\b(?:und|and|dann|then|oder|or|alle|all|beide|both|kein\w*|not|ohne|without|weder)\b|[;?!\n]"
)
_NUMERIC = frozenset({"volume","timer_start"})
_TARGET_DOMAINS = frozenset({"switch","light","media_player","timer"})
_GENERIC_NAMES = frozenset((
    "ein aus an on off sie es it them der die das den dem the bitte please "
    "timer licht light steckdose outlet switch radio sonos lautsprecher speaker player musik music medien media"
).split())


@dataclass(frozen=True)
class Match:
    rule: Rule
    value: int | float | None
    template: str = ""


@dataclass(frozen=True)
class Review:
    value: int | float | None
    policy: bytes
    label: str
    timer_state: tuple | None
    template: str


def _matches_template(text, rule, template):
    template=frame(template)
    if rule.operation not in _NUMERIC:
        return (None,) if text==template else ()
    units=_PERCENT_UNITS if rule.operation=="volume" else _DURATION_UNITS[rule.factor]
    unit_pattern="|".join(re.escape(unit) for unit in sorted(units))
    if (template.count("{value}")!=1
            or not re.search(r"\{value\}\s*(?:"+unit_pattern+r")(?!\w)",template)):
        return ()
    phrase=normalize_quantities(text,units)
    if _MULTI_OR_IMPLICIT.search(phrase):
        return ()
    pattern=re.escape(template).replace(re.escape("{value}"),r"([0-9]{1,5}(?:[.,][0-9]{1,2})?|[a-zäöüß]+)")
    match=re.fullmatch(pattern,phrase)
    if not match:
        return ()
    token=match[1]
    converted=Decimal(token.replace(",",".")) if token[0].isdigit() else number(token)
    return (converted,) if converted is not None else ()


def candidates(text, rules):
    """Include disabled and denied matches in the ambiguity check."""
    if not frame(text) or not explicit_control(text) or re.search(r"[;?\n]",text.rstrip()):
        return ()
    phrase=frame(text)
    matches=set()
    for rule in rules:
        if rule.operation not in DEVICE_COMMAND_OPS:
            continue
        if rule.operation not in _NUMERIC and _MULTI_OR_IMPLICIT.search(phrase):
            continue
        for template in rule.commands:
            for value in _matches_template(phrase,rule,template):
                matches.add(Match(rule,float(value) if value is not None else None,template))
    # Other control rules participate in collisions, but stay on their existing path.
    for value in {item.value for item in matches}:
        matches.update(Match(rule,value) for rule in rules if rule.operation in CONTROL_OPS-DEVICE_COMMAND_OPS
                       and command_matches(text,rule,value))
    return tuple(matches)


def _valid_value(rule, value):
    if rule.operation=="volume":
        return type(value) in (int,float) and 0<=value<=100
    if rule.operation=="timer_start":
        if type(value) not in (int,float) or not 0<value<=86400:
            return False
        seconds=Decimal(str(value))*int(rule.factor)
        return 1<=seconds<=86400 and seconds==int(seconds)
    return value is None


async def review(hass, entry, context, options, match):
    from homeassistant.components.media_player import MediaPlayerEntityFeature
    from homeassistant.helpers import device_registry as dr, entity_registry as er
    from homeassistant.util import dt as dt_util

    from .data_quality import age_seconds
    from .executor import allowed

    rule,value=match.rule,match.value
    if not _valid_value(rule,value) or not await allowed(hass,context,rule,options,device_command=True):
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
    if any(key in attrs for key in ("entity_id","members")):
        raise ApprovalError("Device groups require separate review")
    timer_state=None
    if domain=="timer":
        if row.platform!="timer" or state.state not in {"idle","active","paused"}:
            raise ApprovalError("Native timer required")
        if rule.operation=="timer_start" and state.state!="idle":
            raise ApprovalError("Timer already running or paused")
        timer_state=(state.state,state.last_changed,attrs.get("finishes_at"),attrs.get("remaining"))
    else:
        device=dr.async_get(hass).async_get(row.device_id) if row.device_id else None
        if not device or (row.area_id or device.area_id)!=grant.area:
            raise ApprovalError("Device area changed")
        if domain=="switch":
            if (rule.operation not in SWITCH_OPS or row.platform not in _SWITCH_PLATFORMS
                    or attrs.get("device_class")!="outlet" or state.state not in {"on","off"}
                    or "group_members" in attrs):
                raise ApprovalError("Direct outlet required")
        else:
            features=attrs.get("supported_features")
            required={"media_play":MediaPlayerEntityFeature.PLAY,
                      "media_pause":MediaPlayerEntityFeature.PAUSE,
                      "volume":MediaPlayerEntityFeature.VOLUME_SET}[rule.operation]
            if (row.platform!="sonos" or attrs.get("group_members") not in ([eid],(eid,))
                    or not isinstance(features,int) or isinstance(features,bool) or features<0
                    or not features & required):
                raise ApprovalError("Standalone Sonos capability required")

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
    target=identify_target(match.template.replace("{value}",""),names,
                           ignored=_GENERIC_NAMES,exact_only=True)
    if target is None or target.entity!=eid:
        raise ApprovalError("Explicit unique device name required")
    if rule.operation in SWITCH_OPS:
        start,end=target.span
        tokens=words(match.template)
        action=set(tokens[:start]+tokens[end:])
        on=bool(action & {"an","ein","on","einschalten"})
        off=bool(action & {"aus","off","ausschalten"})
        if on==off or on!=(rule.operation=="switch_on"):
            raise ApprovalError("Explicit outlet direction required")

    policy=hashlib.sha256(repr(options).encode()).digest()
    return Review(value,policy,state.name,timer_state,match.template)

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
        except ApprovalError:
            result["status"]="rejected"
        else:
            result.update(status="confirmation_required",route=match.rule.id,operation=match.rule.operation,
                          label=reviewed.label,value=match.value)
    return result
