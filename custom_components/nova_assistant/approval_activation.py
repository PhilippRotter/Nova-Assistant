"""Local activation boundary. The first active-catalog release is read-only."""
import hashlib
import json

from .approvals import ApprovalError, legacy_read_allowed, parse_catalog
from .approval_drafts import canonical_draft, digest
from .const import DOMAIN, DEFAULTS
from .core import CONTROL_OPS, parse_rules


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


def registry_review(hass, draft, options):
    """Fingerprint current identities and legacy rules for an explicit review."""
    catalog=parse_catalog(canonical_draft(draft))
    bindings={eid:binding(hass,eid) for eid in catalog.entries}
    return digest({"bindings":bindings,"rules":options["rules"],
                   "allow_control":options["allow_control"],"exposure":options["exposure"]})


def build_active(hass, draft, options):
    """Prepare an exact active snapshot; never enable a new service operation."""
    if options["allow_control"]:
        raise ApprovalError("Disable global device control before first activation")
    canonical=canonical_draft(draft)
    active={**canonical,"status":"active"}
    catalog=parse_catalog(active)
    if not catalog.entries:
        raise ApprovalError("Empty catalog; use suspension instead")
    bindings={}
    for eid in catalog.entries:
        fingerprint=binding(hass,eid)
        if fingerprint is None:
            raise ApprovalError("Catalog contains missing registry identities")
        bindings[eid]=fingerprint
    for rule in parse_rules(options["rules"]):
        if rule.enabled and rule.operation not in CONTROL_OPS and not legacy_read_allowed(active,rule):
            raise ApprovalError("Existing read route would be lost")
    return {**options,"approval_catalog":active,"approval_registry_bindings":bindings}


def suspended(options):
    """Emergency stop remains an active default-deny policy, never legacy fallback."""
    return {**options,"approval_catalog":{"schema":"nova.phase3.approval_draft.v1",
        "status":"active","default_permission":"none","entity_permissions":{}},
        "approval_registry_bindings":{}}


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
    keys=("approval_catalog","approval_registry_bindings","allow_control","exposure","rules")
    if any(current.get(k)!=options.get(k) for k in keys):
        return False
    if "approval_catalog" not in current or current["allow_control"]:
        return False
    bindings=current.get("approval_registry_bindings")
    if not isinstance(bindings,dict):
        return False
    from homeassistant.helpers import entity_registry as er
    registry=er.async_get(hass)
    for eid in rule.required_entities:
        row=registry.async_get(eid)
        if row is None or row.disabled_by is not None:
            return False
        fingerprint=binding(hass,eid)
        if fingerprint is None or bindings.get(eid)!=fingerprint:
            return False
    return True


def commit_active(hass,entry,options):
    """No reload or device service: swap policy and invalidate transient state."""
    hass.config_entries.async_update_entry(entry,options=options)
    entry.runtime_data.options=options
    entry.runtime_data.clear_cache()
    entry.runtime_data.pending.items.clear()
