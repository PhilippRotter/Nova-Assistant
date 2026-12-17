"""One-shot, administrator-armed direct Shelly light pilot.

Separate from the legacy router and read catalogue. No model-selected target,
no group, no arbitrary service, no persisted write entitlement.
"""
import asyncio
from dataclasses import dataclass
import hashlib
import re
import time

from .approvals import ApprovalError, parse_catalog
from .followups import normalize
from .approval_activation import binding
from .const import DEFAULTS

ARM_TTL=120
CONFIRM_TTL=30


def command(text):
    if not isinstance(text,str) or len(text)>160 or "?" in text or not all(c.isprintable() for c in text):
        return None
    phrase=normalize(text)
    m=re.fullmatch(r"(?:bitte )?schalte (.+) (ein|aus)",phrase)
    if m:
        return (m[1],"on" if m[2]=="ein" else "off")
    m=re.fullmatch(r"(?:please )?turn (.+) (on|off)",phrase)
    return (m[1],m[2]) if m else None


@dataclass(frozen=True)
class Review:
    entity: str
    label: str
    before: str
    operation: str
    digest: str


async def review(hass,entry,user_id,eid,operation):
    """Recheck authenticated admin, active registry-bound control designation,
    direct supported integration, exact unique name and current state."""
    from homeassistant.helpers import entity_registry as er, device_registry as dr
    from homeassistant.components.homeassistant.exposed_entities import async_should_expose
    user=await hass.auth.async_get_user(user_id) if user_id else None
    if (user is None or not user.is_active or not user.is_admin
            or not user.permissions.check_entity(eid,"read")
            or not user.permissions.check_entity(eid,"control")):
        raise ApprovalError("Pilot not permitted")
    options={**DEFAULTS,**entry.data,**entry.options}
    if (getattr(entry.state,"value",None)!="loaded" or options["allow_control"] or options["allow_routines"] or operation not in {"on","off"}
            or not eid.startswith("light.") or "approval_catalog" not in options):
        raise ApprovalError("Pilot not permitted")
    catalog=parse_catalog(options["approval_catalog"])
    grant=catalog.entries.get(eid)
    row=er.async_get(hass).async_get(eid)
    state=hass.states.get(eid)
    device=dr.async_get(hass).async_get(row.device_id) if row is not None and row.device_id else None
    area=(row.area_id or (device.area_id if device else None)) if row is not None else None
    fingerprint=binding(hass,eid)
    if (catalog.status!="active" or grant is None or grant.permission!="control"
            or grant.guard or grant.members or row is None or row.disabled_by is not None
            or row.platform!="shelly" or device is None or area!=grant.area or fingerprint is None
            or options.get("approval_registry_bindings",{}).get(eid)!=fingerprint
            or state is None or state.state not in {"on","off"} or state.state==operation
            or isinstance(state.attributes.get("entity_id"),(list,tuple,set))
            or (options["exposure"]=="assist" and not async_should_expose(hass,"conversation",eid))):
        raise ApprovalError("Pilot target not permitted or unavailable")
    label=normalize(state.name)
    if (not label or len(label)>100 or not re.fullmatch(r"[\w äöüß()\-]+",label)
            or re.search(r"\b(?:und|and|dann|then|nicht|not|alle|all)\b",label)):
        raise ApprovalError("Pilot label not supported")
    # Include other registered lights, even denied, disabled or unavailable.
    matches=set()
    for candidate in er.async_get(hass).entities.values():
        if not candidate.entity_id.startswith("light."):
            continue
        live=hass.states.get(candidate.entity_id)
        names=[candidate.name,candidate.original_name,live.name if live else None,
               *(getattr(candidate,"aliases",()) or ())]
        if any(isinstance(n,str) and normalize(n)==label for n in names):
            matches.add(candidate.entity_id)
    matches.update(s.entity_id for s in hass.states.async_all("light") if normalize(s.name)==label)
    if matches!={eid}:
        raise ApprovalError("Ambiguous light label")
    # Bind entire current configuration, registry identity and state. No
    # credentials or option values are returned to the caller.
    digest=hashlib.sha256(repr((options,user_id,eid,operation,fingerprint,label,state.state,
                                state.last_changed)).encode()).hexdigest()
    return Review(eid,label,state.state,operation,digest)


class Pilot:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.arm=None
        self.pending=None
        self.seq=0
        self.running=False

    def clear(self):
        self.arm=None
        self.pending=None
        self.seq+=1

    def clean(self):
        if self.arm is not None and self.clock()>=self.arm[0]:
            self.clear()
        if self.pending is not None and self.clock()>=self.pending[0]:
            self.clear()

    def status(self):
        self.clean()
        return {"armed":self.arm is not None,"confirmation_pending":self.pending is not None,
                "running":self.running}

    def enable(self,user,review):
        self.clean()
        if self.running or self.arm is not None:
            raise ApprovalError("Pilot busy")
        self.clear()
        self.arm=(self.clock()+ARM_TTL,user,review)

    def begin(self,key):
        self.clean()
        if not self.arm or key[0]!=self.arm[1]:
            return None,None
        # Any new owner turn invalidates a concurrent older turn.
        self.seq+=1
        pending=self.pending
        self.pending=None
        if pending and pending[1]!=key:
            self.clear()
            return None,None
        return self.seq,pending

    def target(self,key,seq,parsed):
        self.clean()
        if (self.arm is None or self.running or seq!=self.seq or not key[0] or not key[1]
                or key[0]!=self.arm[1] or parsed!=(self.arm[2].label,self.arm[2].operation)):
            raise ApprovalError("Pilot not armed for this request")
        return self.arm[2]

    def challenge(self,key,seq,reviewed):
        if self.target(key,seq,(reviewed.label,reviewed.operation))!=reviewed:
            raise ApprovalError("Pilot changed")
        self.pending=(min(self.clock()+CONFIRM_TTL,self.arm[0]),key,reviewed)

    def consume(self,key,seq,pending,reviewed):
        if (pending is None or pending[1]!=key or pending[2]!=reviewed or self.clock()>=pending[0]
                or self.target(key,seq,(reviewed.label,reviewed.operation))!=reviewed):
            raise ApprovalError("Pilot confirmation changed")
        self.clear()
        self.running=True


async def prepare(hass,entry,pilot,key,seq,parsed):
    wanted=pilot.target(key,seq,parsed)
    current=await review(hass,entry,key[0],wanted.entity,wanted.operation)
    if current!=wanted or getattr(entry.runtime_data,"light_pilot",None) is not pilot:
        pilot.clear()
        raise ApprovalError("Pilot target changed")
    pilot.challenge(key,seq,current)
    return current


async def execute_confirmed(hass,entry,pilot,key,seq,pending,context):
    if pending is None or getattr(context,"user_id",None)!=key[0]:
        raise ApprovalError("Confirmation identity changed")
    wanted=pending[2]
    current=await review(hass,entry,key[0],wanted.entity,wanted.operation)
    if current!=wanted or getattr(entry.runtime_data,"light_pilot",None) is not pilot:
        pilot.clear()
        raise ApprovalError("Pilot target changed")
    pilot.consume(key,seq,pending,current)
    try:
        # No await between final policy/state review, consumption and service
        # invocation. One allowed service, one explicit entity; no retry.
        try:
            await hass.services.async_call("light","turn_"+current.operation,
                {"entity_id":current.entity},blocking=True,context=context)
        except Exception:
            return False
        for _ in range(10):
            state=hass.states.get(current.entity)
            if state is not None and state.state==current.operation:
                return True
            await asyncio.sleep(.2)
        return False
    finally:
        pilot.running=False
