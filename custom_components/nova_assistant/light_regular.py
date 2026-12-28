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
from .light_pilot import review,request_key,canonical_value,DIRECT_PLATFORMS,GROUP_PLATFORMS,PLATFORMS,DIM_MODES,color_mode
from .light_settings import OPERATIONS,feature,components
from . import light_wrappers as wrappers
from . import light_curves as curves

KEY="light_regular"
PROFILES="light_user_profiles"
ALLOWED=frozenset(OPERATIONS)-{"flash","combined","on_settings"}|{"transition"}
LIMIT=128

def options_for(entry):
    return {**DEFAULTS,**entry.data,**entry.options}

def policy_digest(options):
    return digest({"legacy":options.get(KEY),"users":options.get(PROFILES)})


def active_policy(options,user_id=None):
    raw=options.get(KEY)
    profiles=options.get(PROFILES,{})
    if not isinstance(profiles,dict) or len(profiles)>32:
        return None
    if user_id is not None:
        raw=profiles.get(user_id,raw if isinstance(raw,dict) and raw.get("owner")==user_id else None)
    if (not isinstance(raw,dict) or set(raw)-{"owner","catalog_sha256","targets","confirmation_required"}
            or not isinstance(raw.get("owner"),str) or not raw["owner"]
            or (user_id is not None and raw["owner"]!=user_id)
            or raw.get("catalog_sha256")!=active_digest(options)
            or not isinstance(raw.get("targets"),dict) or not 1<=len(raw["targets"])<=LIMIT
            or type(raw.get("confirmation_required",True)) is not bool
            or options["allow_control"] or options["allow_routines"]):
        return None
    if any(not isinstance(eid,str) or not eid.startswith("light.") or not isinstance(ops,list)
           or not ops or any(not isinstance(op,str) or op not in ALLOWED for op in ops)
           or len(set(ops))!=len(ops) for eid,ops in raw["targets"].items()):
        return None
    return raw


def permitted(options,user_id,eid,operation,value,transition=None):
    policy=active_policy(options,user_id)
    if not policy:
        return False
    allowed=policy["targets"].get(eid,[])
    required={op for op,_ in components(operation,value)}
    return required.issubset(allowed) and (transition is None or "transition" in allowed)


def requires_confirmation(options,user_id,reviewed):
    policy=active_policy(options,user_id)
    # Effects may be dynamic or flashing; always require confirmation.
    return (not reviewed.regular or policy is None or policy.get("confirmation_required",True)
            or reviewed.operation in ("effect","flash"))


def status(options,user_id=None):
    policy=active_policy(options,user_id)
    return {"enabled":policy is not None,"policy_sha256":policy_digest(options),
            "catalog_sha256":active_digest(options),"targets":policy["targets"] if policy else {},
            "confirmation_required":policy.get("confirmation_required",True) if policy else True,
            "flash_pilot_only":True}


def store_profile(options,user_id,policy):
    profiles=options.get(PROFILES,{})
    if not isinstance(profiles,dict):
        raise ApprovalError("Invalid user profile storage")
    profiles=dict(profiles)
    legacy=options.get(KEY)
    if isinstance(legacy,dict) and legacy.get("owner")==user_id:
        options.pop(KEY,None)
    if policy is None:
        profiles.pop(user_id,None)
    else:
        profiles[user_id]=policy
    if len(profiles)>32:
        raise ApprovalError("Too many user profiles")
    if profiles:
        options[PROFILES]=profiles
    else:
        options.pop(PROFILES,None)


def remove_target(options,eid):
    def without(profile):
        if not isinstance(profile,dict) or not isinstance(profile.get("targets"),dict):
            return None
        targets={k:v for k,v in profile["targets"].items() if k!=eid}
        return {**profile,"targets":targets} if targets else None
    if KEY in options:
        profile=without(options[KEY])
        if profile: options[KEY]=profile
        else: options.pop(KEY,None)
    if PROFILES in options:
        profiles={uid:p for uid,raw in options[PROFILES].items() if (p:=without(raw))}
        if profiles: options[PROFILES]=profiles
        else: options.pop(PROFILES,None)


def capabilities(hass,options,user,eid,grant,row):
    from homeassistant.helpers import entity_registry as er,device_registry as dr
    states=[]
    registry=er.async_get(hass)
    devices=dr.async_get(hass)
    if grant.members:
        if not group_members_match(hass,eid,grant.members):
            return [],[],None
        if row.platform=='lightener':
            curves.curves(hass,row,grant.members)
        catalog=parse_catalog(options["approval_catalog"])
        for mid in grant.members:
            child=registry.async_get(mid)
            device=devices.async_get(child.device_id) if child and child.device_id else None
            direct=catalog.entries.get(mid)
            area=(child.area_id or (device.area_id if device else None)) if child else None
            identity=binding(hass,mid)
            if (not child or child.disabled_by is not None or child.platform not in PLATFORMS or not device
                    or not area or not identity or options.get("approval_registry_bindings",{}).get(mid)!=identity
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
    if None not in color_modes:
        ops+=["color","rgb"]
    for native in ("rgbw","rgbww"):
        if all(native in m for m in modes):
            ops.append(native)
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
            build(hass,options,user,{eid:["on"]},delegated=not user.is_admin)
            item["operations"],item["effects"],item["kelvin"]=capabilities(hass,options,user,eid,grant,row)
        except ApprovalError:
            pass
        rows.append(item)
    return rows


def build(hass,options,user,targets,delegated=False,confirmation_required=True):
    """Validate an explicit admin selection; actual capability checks are live."""
    if not isinstance(targets,dict) or len(targets)>LIMIT or (not user.is_admin and not delegated) or not user.is_active or getattr(user,'system_generated',False) or type(confirmation_required) is not bool:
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
            wrappers.approved(hass,options,user,eid,delegated=delegated)
            if set(ops)-{'on','off','toggle'}:
                raise ApprovalError('Relay supports switching only')
        if row.platform=='reolink' and set(ops)-{'on','off','toggle','brightness','brightness_step'}:
            raise ApprovalError('Camera light supports switching and brightness only')
        available,_,_=capabilities(hass,options,user,eid,grant,row)
        if set(ops)-set(available) or set(ops)=={'transition'}:
            raise ApprovalError('Operation not supported by every target')
        reviewed[eid]=sorted(ops)
    return {"owner":user.id,"catalog_sha256":active_digest(options),"targets":reviewed,"confirmation_required":confirmation_required}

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
    if len(found)==1:
        return next(iter(found))
    if found:
        return None
    # Explicit room qualification, using registry area names and aliases only.
    # No room-wide fan-out and no first-match guessing.
    match=re.fullmatch(r"(?:das |die |den |the )?(.+) (?:im|in der|in dem|in the|in) (.+)",label)
    if not match:
        return None
    from homeassistant.helpers import area_registry as ar,device_registry as dr
    areas=[a.id for a in ar.async_get(hass).async_list_areas() if any(isinstance(v,str) and normalize(v)==match[2] for v in (a.name,*(getattr(a,"aliases",()) or ())))]
    if len(areas)!=1:
        return None
    devices=dr.async_get(hass)
    registry=er.async_get(hass)
    found=set()
    for eid in candidates(match[1])|candidates(match[1]+" "+match[2])|candidates(match[2]+" "+match[1]):
        row=registry.async_get(eid)
        device=devices.async_get(row.device_id) if row and row.device_id else None
        if row and (row.area_id or (device.area_id if device else None))==areas[0]:
            found.add(eid)
    return next(iter(found)) if len(found)==1 else None


async def review_regular_request(hass,entry,user_id,parsed,expected_entity=None,*,allow_absolute_wake=True):
    options=options_for(entry)
    label,op=parsed[:2]
    value=parsed[2] if len(parsed)>=3 else None
    transition=parsed[3] if len(parsed)==4 else None
    # Match the exact current friendly name, not IDs, guesses or broad rooms.
    eid=resolve_label(hass,label)
    if not eid or (expected_entity is not None and eid!=expected_entity):
        raise ApprovalError("Ambiguous light target")
    value=canonical_value(op,value)
    if not permitted(options,user_id,eid,op,value,transition):
        raise ApprovalError("Regular light operation not enabled")
    reviewed=await review(hass,entry,user_id,eid,op,value,transition,regular=True,
                          allow_absolute_wake=allow_absolute_wake)
    if resolve_label(hass,label)!=eid or request_key(label,op,value,transition)[1:]!=request_key(
            label,reviewed.operation,reviewed.value,reviewed.transition)[1:]:
        raise ApprovalError("Regular light review changed")
    return reviewed


async def prepare_regular(hass,entry,pilot,key,generation,parsed,expected_entity=None,*,allow_absolute_wake=True):
    options=options_for(entry)
    policy=active_policy(options,key[0])
    if (policy is None or not key[0] or not key[1] or key[0]!=policy["owner"]
            or generation!=pilot.seq or pilot.arm is not None or pilot.running):
        raise ApprovalError("Regular light control not enabled")
    reviewed=await review_regular_request(hass,entry,key[0],parsed,expected_entity,
                                           allow_absolute_wake=allow_absolute_wake)
    if (generation!=pilot.seq or pilot.arm is not None or pilot.running
            or getattr(entry.runtime_data,"light_pilot",None) is not pilot
            or policy!=active_policy(options_for(entry),key[0])):
        raise ApprovalError("Regular light review changed")
    if reviewed.already_satisfied:
        return reviewed  # fully authorized and already matched; no arm or service
    pilot.enable(key[0],reviewed)
    seq,_=pilot.begin(key)
    pilot.challenge(key,seq,reviewed)
    return reviewed
