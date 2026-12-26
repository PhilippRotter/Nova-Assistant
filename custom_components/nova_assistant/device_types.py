"""Capabilities and typed values for explicitly scoped individual devices."""
import asyncio
from datetime import time
from decimal import Decimal
from math import isfinite
import re

from .approvals import ApprovalError
from .core import VACUUM_OPS
from .data_quality import timestamp

VACUUM_PLATFORMS = frozenset({"roborock", "ecovacs", "xiaomi_miio", "irobot"})
_VACUUM_STATES = {
    "docked": ("An der Ladestation.", "Docked."),
    "idle": ("Bereit.", "Idle."),
    "cleaning": ("Reinigt.", "Cleaning."),
    "paused": ("Pausiert.", "Paused."),
    "returning": ("Auf dem Rückweg.", "Returning."),
    "error": ("Meldet einen Fehler.", "Reports an error."),
}
VACUUM_PRECONDITIONS = {
    "vacuum_start": {"docked", "idle"},
    "vacuum_pause": {"cleaning"},
    "vacuum_dock": {"idle", "paused", "cleaning"},
}


def vacuum_review(row, state, operation):
    if row.platform not in VACUUM_PLATFORMS or state.state not in _VACUUM_STATES:
        raise ApprovalError("Individual native vacuum required")
    if operation=="vacuum_status":
        return _VACUUM_STATES[state.state]
    from homeassistant.components.vacuum import VacuumEntityFeature

    required=getattr(VacuumEntityFeature,VACUUM_OPS[operation].upper(),0)
    if not has_feature(state,required) or state.state not in VACUUM_PRECONDITIONS[operation]:
        raise ApprovalError("Vacuum capability or prerequisite state unavailable")
    return None


def has_feature(state, feature):
    mask=state.attributes.get("supported_features")
    return isinstance(mask,int) and not isinstance(mask,bool) and mask>=0 and bool(mask & feature)


def type_preview(state, operation, value, unit):
    attrs=state.attributes
    if operation=="number_preview":
        low,high,step=(attrs.get(name) for name in ("min","max","step"))
        recorded_unit=attrs.get("unit_of_measurement") or ""
        if (not all(type(n) in (int,float) and isfinite(n) for n in (low,high,step))
                or not low<=value<=high or step<=0 or not isinstance(recorded_unit,str)
                or recorded_unit.casefold()!=unit.casefold()):
            raise ApprovalError("Number boundaries or unit unavailable")
        offset=(Decimal(str(value))-Decimal(str(low)))/Decimal(str(step))
        if offset!=offset.to_integral_value():
            raise ApprovalError("Number is off the device step")
        return (f"Wert {value:g} {unit} liegt im Gerätebereich.".replace("  "," "),
                f"Value {value:g} {unit} is within the device range.".replace("  "," "))
    if operation=="select_preview":
        options=attrs.get("options")
        if not isinstance(options,(tuple,list)) or len(options)>100:
            raise ApprovalError("Select options unavailable")
        matches=[label for label in options if isinstance(label,str) and label.casefold()==value]
        if len(matches)!=1:
            raise ApprovalError("Select option must exist uniquely")
        return (f"Option {matches[0]}.",f"Option {matches[0]}.")
    if operation=="time_preview":
        if not re.fullmatch(r"[0-9]{2}:[0-9]{2}(?::[0-9]{2})?",value):
            raise ApprovalError("Explicit clock time required")
        try:
            local=time.fromisoformat(value)
        except ValueError:
            raise ApprovalError("Invalid clock time") from None
        return (f"Uhrzeit {local.isoformat()}.",f"Clock time {local.isoformat()}.")
    if operation=="button_preview":
        if not timestamp(state.state):
            raise ApprovalError("Known individual button state required")
        return ("Tastendruck simuliert.","Button press simulated.")
    from homeassistant.components.cover import CoverEntityFeature

    opening=operation=="cover_open_preview"
    required=CoverEntityFeature.OPEN if opening else CoverEntityFeature.CLOSE
    if state.state not in {"open","closed"} or not has_feature(state,required):
        raise ApprovalError("Cover capability or state unavailable")
    return ("Öffnen simuliert.","Opening simulated.") if opening else ("Schließen simuliert.","Closing simulated.")


async def shopping_matches(hass, context, eid, value, *, status="needs_action"):
    """Return exact matching stable IDs from the reviewed local list only."""
    from homeassistant.exceptions import HomeAssistantError

    try:
        async with asyncio.timeout(5):
            result=await hass.services.async_call("todo","get_items",{"entity_id":eid,"status":status},
                                                 blocking=True,return_response=True,context=context)
    except (TimeoutError,HomeAssistantError):
        raise ApprovalError("Shopping list read failed") from None
    entry=result.get(eid) if isinstance(result,dict) else None
    items=entry.get("items") if isinstance(entry,dict) else None
    if not isinstance(items,list) or len(items)>200:
        raise ApprovalError("Shopping list response unavailable or too large")
    matches=[]
    for item in items:
        if not isinstance(item,dict) or not isinstance(item.get("summary"),str) or item.get("status")!=status:
            raise ApprovalError("Invalid shopping item")
        if " ".join(item["summary"].casefold().split())!=value:
            continue
        uid=item.get("uid")
        if not isinstance(uid,str) or not 1<=len(uid)<=128 or not uid.isprintable() or uid in matches:
            raise ApprovalError("Shopping item identity unavailable")
        matches.append(uid)
    return tuple(matches)

async def execute_shopping(hass, context, rule, reviewed, options, language):
    """Use the confirmed item UID. Only the approved local list may be written."""
    from .executor import allowed, msg

    eid=rule.entities[0]
    if rule.operation=="shopping_add":
        await hass.services.async_call("todo","add_item",{"entity_id":eid,"item":reviewed.value},
                                       blocking=True,context=context)
        status="needs_action"
    elif rule.operation=="shopping_complete" and reviewed.item_uid:
        await hass.services.async_call("todo","update_item",{"entity_id":eid,"item":reviewed.item_uid,
                                                            "status":"completed"},blocking=True,context=context)
        status="completed"
    else:
        raise ApprovalError("Shopping confirmation missing")
    verified=False
    if await allowed(hass,context,rule,options,device_command=True):
        try:
            matches=await shopping_matches(hass,context,eid,reviewed.value,status=status)
            verified=(len(matches)==1 if rule.operation=="shopping_add" else reviewed.item_uid in matches)
        except ApprovalError:
            pass
    return rule.label+": "+(msg(language,"Zielzustand bestätigt.","Target state verified.") if verified
                            else msg(language,"Zielzustand nicht bestätigt.","Target state not verified."))
