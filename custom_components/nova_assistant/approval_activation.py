"""Local activation boundary for catalog reads and explicit native device commands."""
import hashlib
import json

from .approvals import ApprovalError, DEVICE_COMMAND_GUARD, NATIVE_GUARDS, device_command_granted, legacy_read_allowed, parse_catalog
from .approval_drafts import canonical_draft, digest
from .const import DOMAIN, DEFAULTS
from .core import CONTROL_OPS, DEVICE_COMMAND_OPS, DEVICE_READ_DOMAINS, SHOPPING_OPS, Invalid, Rule, parse_rules


def _registry_identity(hass, eid):
    from homeassistant.helpers import device_registry as dr, entity_registry as er
    row=er.async_get(hass).async_get(eid)
    if row is None or not getattr(row,"id",None) or not row.unique_id:
        return None
    device=dr.async_get(hass).async_get(row.device_id) if row.device_id else None
    area=row.area_id or (device.area_id if device else None)
    return (row.id,row.platform,row.unique_id,row.config_entry_id,row.device_id),area


def _fingerprint(identity,area):
    return hashlib.sha256(json.dumps((*identity,area),ensure_ascii=True,separators=(",",":")).encode()).hexdigest()


def binding(hass, eid):
    """Fingerprint the exact registry identity and effective area, not live values."""
    record=_registry_identity(hass,eid)
    return _fingerprint(*record) if record is not None else None


def active_digest(options):
    raw=options.get("approval_catalog")
    return digest({"catalog":raw,"bindings":options.get("approval_registry_bindings")}) if raw is not None else None


def group_members_match(hass, eid, members):
    """Verify explicitly reviewed flat groups; no member gets individual rights.

    Native scalar groups are approved aggregate readings. Light groups may
    also be reviewed by the separate explicitly armed light pilot.
    """
    from homeassistant.helpers import entity_registry as er
    registry=er.async_get(hass)
    row=registry.async_get(eid)
    state=hass.states.get(eid)
    domain=eid.split(".",1)[0]
    platforms={"sensor":{"group"},"binary_sensor":{"group"},"light":{"group","lightener"}}
    if (row is None or row.platform not in platforms.get(domain,set())
            or state is None or not members):
        return False
    actual=state.attributes.get("entity_id")
    if not isinstance(actual,(list,tuple)) or sorted(actual)!=sorted(members):
        return False
    for member in members:
        child=registry.async_get(member)
        child_state=hass.states.get(member)
        if (not member.startswith(domain+".") or child is None or child.disabled_by is not None
                or child.platform in {"group","lightener"} or child_state is None
                or isinstance(child_state.attributes.get("entity_id"),(list,tuple))):
            return False
    return True


def all_binding_ids(catalog):
    # Group member identities are tracked for group access, never individual
    # rights. The catalog check still denies every unlisted member.
    return set(catalog.entries)|{m for a in catalog.entries.values() for m in a.members}


def registry_review(hass, draft, options):
    """Fingerprint current identities and legacy rules for an explicit review."""
    catalog=parse_catalog(canonical_draft(draft))
    bindings={eid:binding(hass,eid) for eid in sorted(all_binding_ids(catalog))}
    groups={eid:group_members_match(hass,eid,a.members)
            for eid,a in catalog.entries.items() if a.members}
    return digest({"bindings":bindings,"groups":groups,"rules":options["rules"],
                   "allow_control":options["allow_control"],"exposure":options["exposure"]})


def build_active(hass, draft, options, *, enable_device_commands=False):
    """Prepare a reviewed snapshot, with a separate opt-in for native commands."""
    if options["allow_control"]:
        raise ApprovalError("Disable global device control before first activation")
    canonical=canonical_draft(draft)
    active={**canonical,"status":"active"}
    catalog=parse_catalog(active)
    guarded=any(a.guard in NATIVE_GUARDS for a in catalog.entries.values())
    if guarded!=enable_device_commands or (guarded and options["allow_routines"]):
        raise ApprovalError("Explicit native device activation required")
    if not catalog.entries:
        raise ApprovalError("Empty catalog; use suspension instead")
    bindings={}
    for eid in sorted(all_binding_ids(catalog)):
        fingerprint=binding(hass,eid)
        if fingerprint is None:
            raise ApprovalError("Catalog contains missing registry identities")
        bindings[eid]=fingerprint
    for eid,approval in catalog.entries.items():
        if approval.primary_measurement:
            state=hass.states.get(eid)
            from .dynamic_query import registered_measurement_kind
            from homeassistant.helpers import entity_registry as er
            row=er.async_get(hass).async_get(eid)
            if row is None or row.disabled_by is not None or registered_measurement_kind(row,state)!=approval.primary_measurement:
                raise ApprovalError("Invalid primary measurement profile")
    updated={**options,"approval_catalog":active,"approval_registry_bindings":bindings,
             "device_commands_enabled":enable_device_commands}
    for rule in parse_rules(options["rules"]):
        if not rule.enabled or rule.operation in CONTROL_OPS:
            continue
        granted=(device_command_granted(updated,rule) if rule.operation in DEVICE_READ_DOMAINS
                 else legacy_read_allowed(active,rule))
        if not granted or not registry_policy_matches(hass,catalog,bindings,rule):
            raise ApprovalError("Existing read route would be lost")
    return updated


def suspended(options):
    """Emergency stop remains an active default-deny policy, never legacy fallback."""
    return {**options,"device_commands_enabled":False,"approval_catalog":{"schema":"nova.phase3.approval_draft.v1",
        "status":"active","default_permission":"none","entity_permissions":{}},
        "approval_registry_bindings":{}}


def revoke(options,eid):
    """Remove one direct entitlement without broadening any other right."""
    raw=options.get("approval_catalog")
    catalog=parse_catalog(raw)
    if catalog.status!="active" or eid not in catalog.entries:
        raise ApprovalError("No active entitlement")
    updated={**raw,"entity_permissions":{k:v for k,v in raw["entity_permissions"].items() if k!=eid}}
    remaining=parse_catalog(updated)
    bindings=options.get("approval_registry_bindings",{})
    return {**options,"approval_catalog":updated,
        "approval_registry_bindings":{k:v for k,v in bindings.items() if k in all_binding_ids(remaining)}}


def current_policy_matches(hass, options, rule):
    """Reject stale permission snapshots even if an old request is still in flight."""
    manager=getattr(hass,"config_entries",None)
    entries=manager.async_entries(DOMAIN) if manager is not None else []
    # Legacy installations have no central catalog. Preserve their prior behavior.
    if len(entries)!=1:
        return not entries and "approval_catalog" not in options
    entry=entries[0]
    current={**DEFAULTS,**entry.data,**entry.options}
    if "approval_catalog" not in current and "approval_catalog" not in options:
        return True
    keys=("approval_catalog","approval_registry_bindings","allow_control","allow_routines","device_commands_enabled","exposure","rules","frigate_url","frigate_username","frigate_password")
    if any(current.get(k)!=options.get(k) for k in keys):
        return False
    if "approval_catalog" not in current or current["allow_control"]:
        return False
    bindings=current.get("approval_registry_bindings")
    if not isinstance(bindings,dict):
        return False
    try:
        catalog=parse_catalog(current["approval_catalog"])
    except ApprovalError:
        return False
    return registry_policy_matches(hass,catalog,bindings,rule)


def registry_policy_matches(hass,catalog,bindings,rule):
    """Shared runtime and pre-activation identity/group check."""
    from homeassistant.helpers import entity_registry as er
    registry=er.async_get(hass)
    for eid in rule.required_entities:
        row=registry.async_get(eid)
        if row is None or row.disabled_by is not None:
            return False
        fingerprint=binding(hass,eid)
        if fingerprint is None or bindings.get(eid)!=fingerprint:
            return False
        approval=catalog.entries.get(eid)
        if approval is None:
            return False
        if approval.members or row.platform in {"group","lightener"}:
            if not approval.members or not group_members_match(hass,eid,approval.members):
                return False
            if any(bindings.get(m)!=binding(hass,m) or bindings.get(m) is None for m in approval.members):
                return False
    return True


def commit_active(hass,entry,options):
    """No reload or device service: swap policy and invalidate transient state."""
    current={**DEFAULTS,**entry.data,**entry.options}
    if active_digest(current)!=active_digest(options):
        options={**options}
        options.pop('light_regular',None)
        options.pop('light_user_profiles',None)
        options.pop('light_wrapper_bindings',None)
    _save_active(hass,entry,options)


def _save_active(hass,entry,options):
    hass.config_entries.async_update_entry(entry,options=options)
    entry.runtime_data.options=options
    entry.runtime_data.clear_cache()
    entry.runtime_data.pending.items.clear()
    entry.runtime_data.followups.items.clear()
    entry.runtime_data.light_pilot.clear()
    if getattr(entry.runtime_data,"light_context",None) is not None:
        entry.runtime_data.light_context.clear()

def build_read_area_rebind(hass, options, eid, admin):
    """Prove a single transition from unassigned to the already approved room."""
    from homeassistant.helpers import area_registry as ar, entity_registry as er

    if not admin.is_admin or not admin.is_active or getattr(admin,"system_generated",False):
        raise ApprovalError("Active administrator required")
    if options["allow_control"] or options["allow_routines"]:
        raise ApprovalError("Disable global controls first")
    catalog=parse_catalog(options.get("approval_catalog"))
    grant=catalog.entries.get(eid)
    bindings=options.get("approval_registry_bindings")
    row=er.async_get(hass).async_get(eid)
    if (catalog.status!="active" or not grant or grant.permission!="read" or grant.members
            or not isinstance(bindings,dict) or not row or row.disabled_by is not None
            or not admin.permissions.check_entity(eid,"read")
            or any(eid in other.members for other in catalog.entries.values())
            or any(r.operation in CONTROL_OPS and eid in r.required_entities for r in parse_rules(options["rules"]))):
        raise ApprovalError("Only an independent active read identity may be rebound")
    record=_registry_identity(hass,eid)
    if record is None:
        raise ApprovalError("Registry identity unavailable")
    identity,area=record
    if (not area or area!=grant.area or ar.async_get(hass).async_get_area(area) is None
            or bindings.get(eid)!=_fingerprint(identity,None)):
        raise ApprovalError("Previous unassigned identity or approved room could not be proved")

    updated={**options,"approval_registry_bindings":{**bindings,eid:_fingerprint(identity,area)}}
    return _rebind_lighting(hass,options,updated,catalog,bindings,eid,admin)


def _rebind_lighting(hass,options,updated,catalog,bindings,eid,admin,owners=None):
    from homeassistant.helpers import entity_registry as er
    from . import light_regular, light_wrappers

    new_digest=active_digest(updated)
    old_digest=active_digest(options)
    profiles=options.get(light_regular.PROFILES,{})
    wrappers=options.get(light_wrappers.KEY,{})
    if not isinstance(profiles,dict) or not isinstance(wrappers,dict):
        raise ApprovalError("Lighting policies require manual review")
    for wrapper,saved in wrappers.items():
        if (not isinstance(saved,dict) or saved.get("source")==eid
                or light_wrappers.review(hass,options,admin,wrapper)!=saved):
            raise ApprovalError("Lighting wrapper changed or cannot be proved")

    def rebind_profile(raw, owner, scoped):
        context={**options,light_regular.KEY:raw,light_regular.PROFILES:scoped}
        profile=light_regular.active_policy(context,owner)
        if profile is None or profile!=raw or profile["catalog_sha256"]!=old_digest:
            raise ApprovalError("Lighting profile changed or cannot be proved")
        for target in profile["targets"]:
            light=catalog.entries.get(target)
            target_row=er.async_get(hass).async_get(target)
            probe=Rule("rebind_light","Light",(),"read",(target,))
            if (not light or light.permission!="control" or light.guard
                    or not registry_policy_matches(hass,catalog,bindings,probe)
                    or (target_row.platform=="switch_as_x" and target not in wrappers)):
                raise ApprovalError("Lighting target changed or cannot be proved")
        if owners is not None:
            if owner not in owners:
                raise ApprovalError("Lighting owner unavailable")
            reviewed=light_regular.build(hass,options,owners[owner],profile["targets"],delegated=True,
                                         confirmation_required=profile.get("confirmation_required",True))
            if reviewed is None or reviewed["targets"]!={target:sorted(ops) for target,ops in profile["targets"].items()}:
                raise ApprovalError("Lighting operations changed")
        return {**profile,"catalog_sha256":new_digest}

    if light_regular.KEY in options:
        raw=options[light_regular.KEY]
        owner=raw.get("owner") if isinstance(raw,dict) else None
        updated[light_regular.KEY]=rebind_profile(raw,owner,{})
    if light_regular.PROFILES in options:
        updated[light_regular.PROFILES]={owner:rebind_profile(raw,owner,profiles) for owner,raw in profiles.items()}
    if light_wrappers.KEY in options:
        updated[light_wrappers.KEY]={target:{**raw,"catalog_sha256":new_digest} for target,raw in wrappers.items()}
    return updated


def read_rebind_review(hass, entry, eid, admin):
    if getattr(entry.state,"value",None)!="loaded":
        raise ApprovalError("Configuration is not loaded")
    current={**DEFAULTS,**entry.data,**entry.options}
    updated=build_read_area_rebind(hass,current,eid,admin)
    return digest({"entry":entry.entry_id,"admin":admin.id,"entity":eid,"before":current,"after":updated}),updated


def commit_read_area_rebind(hass, entry, eid, admin, expected_review):
    """Recompute the reviewed proof immediately before an atomic local write."""
    review,updated=read_rebind_review(hass,entry,eid,admin)
    if (review!=expected_review or entry.runtime_data.native_busy or entry.runtime_data.light_pilot.running):
        raise ApprovalError("Review changed or a command is in progress")
    _save_active(hass,entry,updated)
    return active_digest(updated)



def _shopping_activation_scope(hass,options,eid,admin):
    """Validate one existing list and prove the only permission delta is its three rules."""
    from homeassistant.helpers import entity_registry as er
    from .device_types import has_feature, shopping_feature

    if (not _active_human(admin) or not admin.is_admin or options["allow_control"] or options["allow_routines"]
            or not all(admin.permissions.check_entity(eid,p) for p in ("read","control"))):
        raise ApprovalError("An active administrator and scoped controls are required")
    raw=options.get("approval_catalog")
    catalog=parse_catalog(raw)
    grant=catalog.entries.get(eid)
    registry=er.async_get(hass)
    row=registry.async_get(eid)
    state=hass.states.get(eid)
    if (catalog.status!="active" or not eid.startswith("todo.") or not grant or grant.permission!="control"
            or not grant.guard or grant.members or any(eid in other.members or other.guard in NATIVE_GUARDS
                                                       for other in catalog.entries.values())
            or row is None or row.disabled_by is not None or row.platform!="shopping_list"
            or state is None or state.state in ("unknown","unavailable")
            or any(k in state.attributes for k in ("entity_id","members","group_members"))
            or not all(has_feature(state,shopping_feature(op)) for op in SHOPPING_OPS)):
        raise ApprovalError("A previously approved native individual shopping list is required")
    bindings=options.get("approval_registry_bindings")
    if (not isinstance(bindings,dict) or not all_binding_ids(catalog)<=bindings.keys()
            or any(not saved or saved!=binding(hass,entity) for entity,saved in bindings.items())
            or any(a.members and not group_members_match(hass,entity,a.members)
                   for entity,a in catalog.entries.items())):
        raise ApprovalError("Stored registry identity, area or group membership changed")
    rules=parse_rules(options["rules"])
    selected=[r for r in rules if r.operation in DEVICE_COMMAND_OPS and eid in r.required_entities]
    if (len(selected)!=len(SHOPPING_OPS) or {r.operation for r in selected}!=SHOPPING_OPS
            or any(not r.enabled or r.required_entities!=(eid,) or r.entities!=(eid,) or not r.users
                   or len(r.users)!=len(set(r.users)) or set(r.users)!=set(selected[0].users)
                   or any(command.count("{text}")!=1 for command in r.commands) for r in selected)):
        raise ApprovalError("Three explicit shopping rules with the same authorized users are required")

    grants=raw["entity_permissions"]
    next_catalog={**raw,"entity_permissions":{**grants,eid:{**grants[eid],"implementation_guard":DEVICE_COMMAND_GUARD}}}
    updated={**options,"approval_catalog":next_catalog,"device_commands_enabled":True}
    if ({r.id for r in rules if device_command_granted(updated,r) and not device_command_granted(options,r)}
            !={r.id for r in selected}
            or any(legacy_read_allowed(raw,r)!=legacy_read_allowed(next_catalog,r) for r in rules)):
        raise ApprovalError("Unintended permission change")
    return updated,catalog,bindings,tuple(sorted(selected[0].users))


def _active_human(user):
    return user is not None and user.is_active and not getattr(user,"system_generated",False)


async def shopping_activation_review(hass,entry,eid,admin):
    """Re-read user rights and then prove the complete transition without yielding."""
    from homeassistant.components.homeassistant.exposed_entities import async_should_expose
    from . import light_regular

    runtime=entry.runtime_data
    if getattr(entry.state,"value",None)!="loaded" or not _active_human(admin) or not admin.is_admin:
        raise ApprovalError("Active administrator and loaded configuration required")
    options={**DEFAULTS,**entry.data,**entry.options}
    before=digest(options)
    _,_,_,subjects=_shopping_activation_scope(hass,options,eid,admin)
    profiles=options.get(light_regular.PROFILES,{})
    legacy=options.get(light_regular.KEY)
    if (not isinstance(profiles,dict) or len(profiles)>32
            or (light_regular.KEY in options and (not isinstance(legacy,dict)
                or not isinstance(legacy.get("owner"),str) or not legacy["owner"]))):
        raise ApprovalError("Lighting policies require manual review")
    owners=set(profiles)
    if legacy is not None:
        owners.add(legacy["owner"])
    users={uid:await hass.auth.async_get_user(uid) for uid in sorted(set(subjects)|owners|{admin.id})}
    admin=users[admin.id]
    if (any(not _active_human(user) or user.id!=uid for uid,user in users.items())
            or not admin.is_admin or entry.runtime_data is not runtime or getattr(entry.state,"value",None)!="loaded"
            or digest({**DEFAULTS,**entry.data,**entry.options})!=before):
        raise ApprovalError("Users or configuration changed during review")
    updated,catalog,bindings,subjects=_shopping_activation_scope(hass,options,eid,admin)
    if (any(not all(users[uid].permissions.check_entity(eid,p) for p in ("read","control")) for uid in subjects)
            or (options["exposure"]=="assist" and not async_should_expose(hass,"conversation",eid))):
        raise ApprovalError("Existing shopping users must have live rights on this list")
    updated=_rebind_lighting(hass,options,updated,catalog,bindings,eid,admin,owners=users)
    proof=digest({"entry":entry.entry_id,"admin":admin.id,"entity":eid,"before":options,"after":updated,
                  "scope":"shopping_list_native_v1"})
    return proof,updated


async def commit_shopping_activation(hass,entry,eid,admin,expected_review):
    """Recompute the proof, then change options once on the event loop."""
    review,updated=await shopping_activation_review(hass,entry,eid,admin)
    runtime=entry.runtime_data
    if (review!=expected_review or runtime.native_busy or runtime.light_pilot.running or runtime.light_pilot.arm):
        raise ApprovalError("Review changed or a command is in progress")
    _save_active(hass,entry,updated)
    return active_digest(updated)
