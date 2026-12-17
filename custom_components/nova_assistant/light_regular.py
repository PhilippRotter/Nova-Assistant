"""Explicit persistent light-only profile; default deny, never enables legacy writes.

The saved owner and approved catalog digest bound regular use. Every request
still goes through the same volatile confirmation and full live pilot review.
"""
import re
from .approval_activation import active_digest,binding,group_members_match
from .approval_drafts import digest
from .approvals import ApprovalError,parse_catalog
from .const import DEFAULTS
from .followups import normalize
from .light_pilot import review,request_key,DIRECT_PLATFORMS,GROUP_PLATFORMS,PLATFORMS,DIM_MODES,color_mode
from .light_settings import OPERATIONS,feature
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

def capabilities(hass,options,user,eid,grant,row):
    from homeassistant.helpers import entity_registry as er,device_registry as dr
    states=[]
    registry=er.async_get(hass)
    devices=dr.async_get(hass)
    if grant.members:
        if not group_members_match(hass,eid,grant.members):
            return [],[],None
        catalog=parse_catalog(options["approval_catalog"])
        for mid in grant.members:
            child=registry.async_get(mid)
            device=devices.async_get(child.device_id) if child and child.device_id else None
            direct=catalog.entries.get(mid)
            area=(child.area_id or (device.area_id if device else None)) if child else None
            identity=binding(hass,mid)
            if (not child or child.disabled_by is not None or child.platform not in PLATFORMS or not device
                    or area!=grant.area or not identity or options.get("approval_registry_bindings",{}).get(mid)!=identity
                    or (direct and (direct.permission!="control" or direct.guard or direct.members or direct.area!=area))
                    or not user.permissions.check_entity(mid,"read") or not user.permissions.check_entity(mid,"control")):
                return [],[],None
            states.append(hass.states.get(mid))
    else:
        states=[hass.states.get(eid)]
    if not states or any(s is None or s.state not in ("on","off") for s in states):
        return [],[],None
    ops=["on","off","toggle"]
    if row.platform=="switch_as_x":
        return ops,[],None
    modes=[set(s.attributes.get("supported_color_modes") or []) for s in states]
    if all(m&DIM_MODES for m in modes):
        ops+=["brightness","brightness_step"]
    if row.platform=="reolink":
        return ops,[],None
    limits=None
    if all("color_temp" in m for m in modes):
        lows=[s.attributes.get("min_color_temp_kelvin") for s in states]
        highs=[s.attributes.get("max_color_temp_kelvin") for s in states]
        if all(type(x) in (int,float) for x in lows+highs) and max(lows)<=min(highs):
            ops.append("kelvin")
            limits=[max(lows),min(highs)]
    color_modes={color_mode(s) for s in states}
    if len(color_modes)==1 and None not in color_modes:
        ops+=["color","rgb"]
    effects=[]
    if all(feature(s,4) and isinstance(s.attributes.get("effect_list"),(list,tuple)) for s in states):
        effects=sorted(set.intersection(*(set(e for e in s.attributes["effect_list"] if isinstance(e,str)) for s in states)))
        if effects:
            ops.append("effect")
    if all(feature(s,32) for s in states):
        ops.append("transition")
    return ops,effects,limits


def inventory(hass,options,user):
    from homeassistant.helpers import entity_registry as er
    try:
        catalog=parse_catalog(options.get("approval_catalog"))
    except ApprovalError:
        return []
    if catalog.status!="active":
        return []
    rows=[]
    for eid,grant in sorted(catalog.entries.items()):
        if not eid.startswith("light.") or grant.permission!="control":
            continue
        row=er.async_get(hass).async_get(eid)
        state=hass.states.get(eid)
        if not row or not user.permissions.check_entity(eid,"read"):
            continue
        item={"entity_id":eid,"label":state.name if state else row.name or row.original_name or eid,
              "area":grant.area,"platform":row.platform,"state":state.state if state else "unavailable",
              "members":list(grant.members),"operations":[],"effects":[],"kelvin":None,"wrapper":None}
        if row.platform=="switch_as_x":
            try:
                item["wrapper"]=wrappers.preview(hass,options,user,eid)
            except ApprovalError:
                pass
        try:
            build(hass,options,user,{eid:["on"]})
            item["operations"],item["effects"],item["kelvin"]=capabilities(hass,options,user,eid,grant,row)
        except ApprovalError:
            pass
        rows.append(item)
    return rows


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
        available,_,_=capabilities(hass,options,user,eid,grant,row)
        if set(ops)-set(available) or set(ops)=={'transition'}:
            raise ApprovalError('Operation not supported by every target')
        reviewed[eid]=sorted(ops)
    return {"owner":user.id,"catalog_sha256":active_digest(options),"targets":reviewed}

def resolve_label(hass,label):
    from homeassistant.helpers import entity_registry as er
    if not isinstance(label,str) or len(label)>100 or re.fullmatch(r"[a-z_]+\.[a-z0-9_]+",label) or re.search(r"\b(?:und|and|dann|then|nicht|not|alle|all)\b",label):
        return None
    def candidates(name):
        found=set(s.entity_id for s in hass.states.async_all("light") if normalize(s.name)==name)
        for row in er.async_get(hass).entities.values():
            if row.entity_id.startswith("light.") and any(isinstance(v,str) and normalize(v)==name
                    for v in (row.name,row.original_name,*(getattr(row,"aliases",()) or ()))):
                found.add(row.entity_id)
        return found
    found=candidates(label)
    if not found:
        match=re.fullmatch(r"(?:das|die|den|the) (.+)",label)
        if match:
            found=candidates(match[1])
    return next(iter(found)) if len(found)==1 else None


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
    eid=resolve_label(hass,label)
    if not eid:
        raise ApprovalError("Ambiguous light target")
    allowed=policy["targets"].get(eid,[])
    if op not in allowed or (transition is not None and "transition" not in allowed):
        raise ApprovalError("Regular light operation not enabled")
    reviewed=await review(hass,entry,key[0],eid,op,value,transition)
    if (generation!=pilot.seq or pilot.arm is not None or pilot.running
            or getattr(entry.runtime_data,"light_pilot",None) is not pilot
            or policy!=active_policy(options_for(entry))
            or resolve_label(hass,label)!=eid
            or parsed[1:]!=request_key(label,reviewed.operation,reviewed.value,reviewed.transition)[1:]):
        raise ApprovalError("Regular light review changed")
    pilot.enable(key[0],reviewed)
    seq,_=pilot.begin(key)
    pilot.challenge(key,seq,reviewed)
    return reviewed
