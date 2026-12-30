"""Capabilities and typed values for explicitly scoped individual devices."""
import asyncio
from dataclasses import dataclass
from datetime import time
from decimal import Decimal
from math import isfinite
import re

from .approvals import ApprovalError
from .core import VACUUM_OPS
from .data_quality import timestamp
from .shopping_intent import article_key, item_key, items, new_item_summary, possible_quantity_collision, quantity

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


def shopping_feature(operation):
    from homeassistant.components.todo import TodoListEntityFeature
    feature = {"shopping_add":"CREATE_TODO_ITEM","shopping_complete":"UPDATE_TODO_ITEM",
               "shopping_remove":"DELETE_TODO_ITEM"}[operation]
    return getattr(TodoListEntityFeature,feature,0)


async def shopping_items(hass, context, eid, *, status="needs_action"):
    """Read one native list and validate the identities of every returned row."""
    from homeassistant.exceptions import HomeAssistantError

    data={"entity_id":eid}
    if status is not None:
        data["status"]=status
    try:
        async with asyncio.timeout(5):
            result=await hass.services.async_call("todo","get_items",data,
                                                 blocking=True,return_response=True,context=context)
    except (TimeoutError,HomeAssistantError):
        raise ApprovalError("Shopping list read failed") from None
    entry=result.get(eid) if isinstance(result,dict) else None
    raw=entry.get("items") if isinstance(entry,dict) else None
    if not isinstance(raw,list) or len(raw)>200:
        raise ApprovalError("Shopping list response unavailable or too large")
    rows={}
    for item in raw:
        if (not isinstance(item,dict) or item.get("status") not in ("needs_action","completed")
                or (status is not None and item.get("status")!=status)):
            raise ApprovalError("Invalid shopping item")
        uid,summary=item.get("uid"),item.get("summary")
        # Native lists may contain longer summaries than Nova accepts as new input.
        if (not isinstance(uid,str) or not 1<=len(uid)<=128 or not uid.isprintable() or uid in rows
                or not isinstance(summary,str) or not summary or not summary.isprintable()):
            raise ApprovalError("Shopping item identity unavailable")
        rows[uid]=(summary,item["status"])
    if status is None:
        return tuple((uid,summary,item_status) for uid,(summary,item_status) in rows.items())
    return tuple((uid,summary) for uid,(summary,_) in rows.items())


@dataclass(frozen=True)
class ExistingItem:
    uid: str
    summary: str
    requested: str
    single: bool


class ShoppingDuplicate(ApprovalError):
    def __init__(self, item):
        super().__init__("Shopping item already open")
        self.item=item


class ShoppingItemUnresolved(ApprovalError):
    def __init__(self, reason):
        super().__init__("Shopping item not unique")
        self.reason=reason


def shopping_selection_key(value):
    text = item_key(value)
    definite = re.fullmatch(r"(?:der|die|das|den|dem) ([^\W\d_]+)", text)
    return definite[1] if definite else new_item_summary(text)


async def shopping_review(hass,context,eid,state,operation,value):
    feature=shopping_feature(operation)
    if not has_feature(state,feature):
        raise ApprovalError("Shopping list capability unavailable")
    rows=await shopping_items(hass,context,eid,status=None)
    open_items=tuple((uid,summary) for uid,summary,status in rows if status=="needs_action")
    matched=[]
    key=article_key if operation=="shopping_add" else shopping_selection_key
    for name in items(value):
        ids=[uid for uid,summary in open_items if key(summary)==key(name)]
        if len(ids)>1:
            raise ShoppingItemUnresolved("ambiguous")
        if operation=="shopping_add" and any(possible_quantity_collision(summary,name)
                                              for _,summary in open_items):
            raise ShoppingItemUnresolved("quantity_variant")
        if operation!="shopping_add" and not ids:
            completed=any(status=="completed" and key(summary)==key(name) for _,summary,status in rows)
            raise ShoppingItemUnresolved("completed" if completed else "missing")
        if ids and any(uid!=ids[0] and summary==ids[0] for uid,summary,_ in rows):
            # HA accepts a summary as well as a UID and returns the first match.
            raise ApprovalError("Another item summary shadows the confirmed identity")
        if operation=="shopping_add" and ids:
            existing=next(summary for uid,summary in open_items if uid==ids[0])
            raise ShoppingDuplicate(ExistingItem(ids[0],existing,name,len(items(value))==1))
        matched.append(ids[0] if ids else None)
    if operation=="shopping_add":
        return None
    return matched[0] if len(matched)==1 else tuple(matched)


def shopping_read_answer(rows,query,language):
    from .executor import msg

    if query.kind in {"count","context_count"}:
        count=len(rows)
        return msg(language,"Ein Eintrag ist noch offen." if count==1 else f"{count} Einträge sind noch offen.",
                   "One item is still open." if count==1 else f"{count} items are still open.")
    requested=shopping_selection_key(query.item)
    requested_quantity=quantity(requested)
    def matches(summary):
        key=shopping_selection_key(summary)
        if requested_quantity is not None:
            return key==requested or quantity(key)==requested_quantity
        return key==requested or article_key(key)==requested

    opened=[summary for _,summary,status in rows if status=="needs_action" and matches(summary)]
    completed=sum(status=="completed" and matches(summary) for _,summary,status in rows)
    if opened:
        labels=", ".join("„"+summary[:100]+("…" if len(summary)>100 else "")+"“" for summary in opened[:10])
        if len(opened)==1:
            return msg(language,f"Auf der Einkaufsliste ist {labels} noch offen.",
                       f"{labels} is still open on the shopping list.")
        return msg(language,f"Es gibt {len(opened)} passende offene Einträge: {labels}.",
                   f"There are {len(opened)} matching open items: {labels}.")
    if completed:
        return msg(language,"Der passende Eintrag ist bereits erledigt." if completed==1
                   else f"Alle {completed} passenden Einträge sind bereits erledigt.",
                   "The matching item is already complete." if completed==1
                   else f"All {completed} matching items are already complete.")
    return msg(language,"Dazu gibt es keinen Eintrag auf der Einkaufsliste.",
               "There is no matching item on the shopping list.")


async def execute_shopping(hass, context, rule, reviewed, options, language, *, current_turn=lambda:True):
    """Dispatch each confirmed entry once and report verified partial progress."""
    from homeassistant.exceptions import HomeAssistantError
    from .executor import allowed, msg

    eid=rule.entities[0]
    op=rule.operation
    confirmed=items(reviewed.item_uid)
    names=items(reviewed.value)
    verified_names=[]
    for i,name in enumerate(names):
        state=hass.states.get(eid)
        if not state or not await allowed(hass,context,rule,options,device_command=True):
            break
        try:
            uid=await shopping_review(hass,context,eid,state,op,name)
            expected=None if op=="shopping_add" else confirmed[i]
            if (uid!=expected or hass.states.get(eid) is not state
                    or not has_feature(state,shopping_feature(op)) or not await allowed(hass,context,rule,options,device_command=True)
                    or not current_turn()):
                break
            if op=="shopping_add":
                summary_to_add=new_item_summary(name)
                service,data="add_item",{"item":summary_to_add}
            elif op=="shopping_complete":
                service,data="update_item",{"item":uid,"status":"completed"}
            else:
                service,data="remove_item",{"item":[uid]}
            async with asyncio.timeout(5):
                await hass.services.async_call("todo",service,{"entity_id":eid,**data},
                                               blocking=True,context=context)
            if not await allowed(hass,context,rule,options,device_command=True):
                break
            status={"shopping_complete":"completed","shopping_add":"needs_action","shopping_remove":None}[op]
            current=await shopping_items(hass,context,eid,status=status)
            if op=="shopping_add":
                ok=sum(item_key(summary)==item_key(summary_to_add) for _,summary in current)==1
            elif op=="shopping_complete":
                completed_summary=next((summary for row_uid,summary in current
                                        if row_uid==uid and shopping_selection_key(summary)==shopping_selection_key(name)),None)
                ok=completed_summary is not None
            else:
                ok=all(row_uid!=uid for row_uid,_,_ in current)
            if not ok:
                break
            verified_names.append(summary_to_add if op=="shopping_add" else
                                  completed_summary if op=="shopping_complete" else name)
        except (ApprovalError,TimeoutError,HomeAssistantError):
            break
    message=""
    if verified_names:
        labels=", ".join(f"„{name}“" for name in verified_names)
        verb="wurde" if len(verified_names)==1 else "wurden"
        de,en={
            "shopping_add":(f"{labels} {verb} zur Einkaufsliste hinzugefügt.","Added to the shopping list:"),
            "shopping_complete":(f"{labels} {verb} abgehakt.","Marked complete:"),
            "shopping_remove":(f"{labels} {verb} von der Einkaufsliste entfernt.","Removed from the shopping list:"),
        }[op]
        message=msg(language,de,f"{en} {labels}.")
    verified=len(verified_names)
    if verified==len(names):
        return message,"success"
    status=msg(language,f"{verified} von {len(names)} bestätigt. Rest nicht bestätigt.",
               f"{verified} of {len(names)} verified. Remaining changes not verified.")
    return " ".join(filter(None,(message,status))),"partial_success" if verified else "unverified"


async def update_shopping_quantity(hass,context,rule,existing,value,options,current_turn):
    """Apply a previously chosen quantity using the same native update capability."""
    from homeassistant.exceptions import HomeAssistantError
    from .executor import allowed

    eid=rule.entities[0]
    state=hass.states.get(eid)
    if not state or not has_feature(state,shopping_feature("shopping_complete")):
        raise ApprovalError("Shopping quantity update unavailable")
    if not await allowed(hass,context,rule,options,device_command=True):
        raise ApprovalError("Shopping update permission changed")
    try:
        rows=await shopping_items(hass,context,eid,status=None)
        same_product=[(uid,name,status) for uid,name,status in rows
                      if status=="needs_action" and article_key(name)==article_key(existing.summary)]
        if (same_product!=[(existing.uid,existing.summary,"needs_action")]
                or any(uid!=existing.uid and name==existing.uid for uid,name,_ in rows)
                or not await allowed(hass,context,rule,options,device_command=True)
                or not current_turn() or hass.states.get(eid) is not state
                or not has_feature(state,shopping_feature("shopping_complete"))):
            raise ApprovalError("The shopping entry changed")
        async with asyncio.timeout(5):
            await hass.services.async_call("todo","update_item",{"entity_id":eid,"item":existing.uid,
                                            "rename":value},blocking=True,context=context)
        if not await allowed(hass,context,rule,options,device_command=True):
            return False
        return any(uid==existing.uid and item_key(name)==item_key(value)
                   for uid,name in await shopping_items(hass,context,eid))
    except (TimeoutError,HomeAssistantError):
        return False
