"""Explicit persistent light-only profile; default deny, never enables legacy writes.

The saved owner and approved catalog digest bound regular use. Every request
still goes through the same volatile confirmation and full live pilot review.
"""
from .approval_activation import active_digest,binding
from .approval_drafts import digest
from .approvals import ApprovalError,parse_catalog
from .const import DEFAULTS
from .followups import normalize
from .light_pilot import review,request_key,DIRECT_PLATFORMS,GROUP_PLATFORMS
from .light_settings import OPERATIONS
from . import light_wrappers as wrappers

KEY="light_regular"
ALLOWED=frozenset(OPERATIONS)-{"flash"}|{"transition"}
LIMIT=128

def options_for(entry):
    return {**DEFAULTS,**entry.data,**entry.options}

def policy_digest(options):
    return digest(options.get(KEY))

def active_policy(options):
    raw=options.get(KEY)
    if (not isinstance(raw,dict) or set(raw)!={"owner","catalog_sha256","targets"}
            or not isinstance(raw["owner"],str) or not raw["owner"]
            or raw["catalog_sha256"]!=active_digest(options)
            or not isinstance(raw["targets"],dict) or not 1<=len(raw["targets"])<=LIMIT
            or options["allow_control"] or options["allow_routines"]):
        return None
    if any(not isinstance(eid,str) or not eid.startswith("light.") or not isinstance(ops,list)
           or not ops or any(not isinstance(op,str) or op not in ALLOWED for op in ops)
           or len(set(ops))!=len(ops) for eid,ops in raw["targets"].items()):
        return None
    return raw

def status(options):
    policy=active_policy(options)
    return {"enabled":policy is not None,"policy_sha256":policy_digest(options),
            "catalog_sha256":active_digest(options),"targets":policy["targets"] if policy else {},
            "confirmation_required":True,"flash_pilot_only":True}

def build(hass,options,user,targets):
    """Validate an explicit admin selection; actual capability checks are live."""
    if not isinstance(targets,dict) or len(targets)>LIMIT or not user.is_admin or not user.is_active:
        raise ApprovalError("Invalid regular light profile")
    if not targets:
        return None
    if options["allow_control"] or options["allow_routines"]:
        raise ApprovalError("Legacy control must remain off")
    catalog=parse_catalog(options.get("approval_catalog"))
    if catalog.status!="active":
        raise ApprovalError("Active catalog required")
    from homeassistant.helpers import entity_registry as er
    registry=er.async_get(hass)
    reviewed={}
    for eid,ops in targets.items():
        grant=catalog.entries.get(eid)
        row=registry.async_get(eid)
        if (not isinstance(eid,str) or not eid.startswith("light.") or grant is None
                or grant.permission!="control" or grant.guard or row is None or row.disabled_by is not None
                or row.platform not in (GROUP_PLATFORMS if grant.members else DIRECT_PLATFORMS)
                or not user.permissions.check_entity(eid,"read") or not user.permissions.check_entity(eid,"control")
                or not binding(hass,eid) or options.get("approval_registry_bindings",{}).get(eid)!=binding(hass,eid)
                or not isinstance(ops,list) or not ops or len(ops)>len(ALLOWED)
                or any(not isinstance(op,str) or op not in ALLOWED for op in ops)
                or len(set(ops))!=len(ops)):
            raise ApprovalError("Invalid regular light target or operation")
        if row.platform=='switch_as_x':
            wrappers.approved(hass,options,user,eid)
            if set(ops)-{'on','off','toggle'}:
                raise ApprovalError('Relay supports switching only')
        if row.platform=='reolink' and set(ops)-{'on','off','toggle','brightness','brightness_step'}:
            raise ApprovalError('Camera light supports switching and brightness only')
        reviewed[eid]=sorted(ops)
    return {"owner":user.id,"catalog_sha256":active_digest(options),"targets":reviewed}

async def prepare_regular(hass,entry,pilot,key,generation,parsed):
    options=options_for(entry)
    policy=active_policy(options)
    if (policy is None or not key[0] or not key[1] or key[0]!=policy["owner"]
            or generation!=pilot.seq or pilot.arm is not None or pilot.running):
        raise ApprovalError("Regular light control not enabled")
    label,op=parsed[:2]
    value=parsed[2] if len(parsed)>=3 else None
    transition=parsed[3] if len(parsed)==4 else None
    # Match the exact current friendly name, not IDs, guesses or broad rooms.
    candidates=[s.entity_id for s in hass.states.async_all("light") if normalize(s.name)==label]
    if len(candidates)!=1:
        raise ApprovalError("Ambiguous light target")
    eid=candidates[0]
    allowed=policy["targets"].get(eid,[])
    if op not in allowed or (transition is not None and "transition" not in allowed):
        raise ApprovalError("Regular light operation not enabled")
    reviewed=await review(hass,entry,key[0],eid,op,value,transition)
    if (generation!=pilot.seq or pilot.arm is not None or pilot.running
            or getattr(entry.runtime_data,"light_pilot",None) is not pilot
            or policy!=active_policy(options_for(entry))
            or parsed!=request_key(reviewed.label,reviewed.operation,reviewed.value,reviewed.transition)):
        raise ApprovalError("Regular light review changed")
    pilot.enable(key[0],reviewed)
    seq,_=pilot.begin(key)
    pilot.challenge(key,seq,reviewed)
    return reviewed
