"""Local activation boundary for catalog reads and explicit native device commands."""
import hashlib
import json

from .approvals import ApprovalError, DEVICE_COMMAND_GUARD, device_command_granted, legacy_read_allowed, parse_catalog
from .approval_drafts import canonical_draft, digest
from .const import DOMAIN, DEFAULTS
from .core import CONTROL_OPS, DEVICE_READ_DOMAINS, parse_rules


def binding(hass, eid):
    """Fingerprint the exact registry identity and effective area, not live values."""
    from homeassistant.helpers import device_registry as dr, entity_registry as er
    row=er.async_get(hass).async_get(eid)
    if row is None:
        return None
    device=dr.async_get(hass).async_get(row.device_id) if row.device_id else None
    identity=(getattr(row,"id",None),row.platform,row.unique_id,row.config_entry_id,
              row.device_id,row.area_id or (device.area_id if device else None))
    if not identity[0] or not identity[2]:
        return None
    return hashlib.sha256(json.dumps(identity,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()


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
    guarded=any(a.guard==DEVICE_COMMAND_GUARD for a in catalog.entries.values())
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
    hass.config_entries.async_update_entry(entry,options=options)
    entry.runtime_data.options=options
    entry.runtime_data.clear_cache()
    entry.runtime_data.pending.items.clear()
    entry.runtime_data.followups.items.clear()
    entry.runtime_data.light_pilot.clear()
    if getattr(entry.runtime_data,"light_context",None) is not None:
        entry.runtime_data.light_context.clear()
