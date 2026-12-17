"""Explicit Switch-as-X source binding for light-only relay semantics."""
from .approval_activation import active_digest,binding
from .approval_drafts import digest
from .approvals import ApprovalError,parse_catalog

KEY="light_wrapper_bindings"

def review(hass,options,user,eid,delegated=False):
    from homeassistant.helpers import entity_registry as er,device_registry as dr
    from homeassistant.components.homeassistant.exposed_entities import async_should_expose
    catalog=parse_catalog(options.get("approval_catalog"))
    grant=catalog.entries.get(eid)
    registry=er.async_get(hass)
    row=registry.async_get(eid)
    if (catalog.status!="active" or (not user.is_admin and not delegated) or not user.is_active
            or options["allow_control"] or options["allow_routines"]
            or not eid.startswith("light.") or not grant or grant.permission!="control" or grant.guard or grant.members
            or not row or row.platform!="switch_as_x" or row.disabled_by is not None
            or not row.device_id or not getattr(row,"config_entry_id",None)):
        raise ApprovalError("Wrapper not eligible")
    entry=hass.config_entries.async_get_entry(row.config_entry_id)
    if (entry is None or entry.domain!="switch_as_x" or getattr(entry.state,"value",None)!="loaded"):
        raise ApprovalError("Wrapper config entry not loaded")
    config={**entry.data,**entry.options}
    source=config.get("entity_id")
    if (not isinstance(source,str) or not source.startswith("switch.")
            or config.get("target_domain")!="light" or config.get("invert") is not False):
        raise ApprovalError("Only non-inverted light relay wrappers supported")
    child=registry.async_get(source)
    devices=dr.async_get(hass)
    device=devices.async_get(row.device_id)
    area=row.area_id or (device.area_id if device else None)
    child_area=(child.area_id or (device.area_id if device else None)) if child else None
    own,relay=binding(hass,eid),binding(hass,source)
    child_grant=catalog.entries.get(source)
    if (not child or child.disabled_by is not None or child.platform!="shelly"
            or child.device_id!=row.device_id or device is None or area!=grant.area or child_area!=area
            or not own or not relay or options.get("approval_registry_bindings",{}).get(eid)!=own
            or (child_grant is not None and (child_grant.permission!="control" or child_grant.guard or child_grant.members or child_grant.area!=area))
            or not all(user.permissions.check_entity(target,permission) for target in (eid,source) for permission in ("read","control"))
            or (options["exposure"]=="assist" and not async_should_expose(hass,"conversation",eid))):
        raise ApprovalError("Relay identity, room or rights not verified")
    return {"entity_id":eid,"source":source,"wrapper_identity":own,"source_identity":relay,
            "config_entry_id":row.config_entry_id,"catalog_sha256":active_digest(options)}

def approved(hass,options,user,eid,delegated=False):
    current=review(hass,options,user,eid,delegated=delegated)
    saved=options.get(KEY,{})
    if not isinstance(saved,dict) or saved.get(eid)!=current:
        raise ApprovalError("Explicit relay binding required")
    state=hass.states.get(eid)
    source=hass.states.get(current["source"])
    if (state is None or source is None or state.state not in ("on","off") or state.state!=source.state
            or set(state.attributes.get("supported_color_modes") or [])!={"onoff"}):
        raise ApprovalError("Wrapper and relay state not verified")
    return current

def preview(hass,options,user,eid):
    reviewed=review(hass,options,user,eid)
    return {"entity_id":eid,"source":reviewed["source"],"sha256":digest(reviewed),
            "binding_sha256":digest(options.get(KEY,{}).get(eid)),
            "catalog_sha256":reviewed["catalog_sha256"],
            "approved":isinstance(options.get(KEY),dict) and options[KEY].get(eid)==reviewed}


def relation_matches(hass,eid,source):
    from homeassistant.helpers import entity_registry as er
    row=er.async_get(hass).async_get(eid)
    entry=hass.config_entries.async_get_entry(row.config_entry_id) if row and row.config_entry_id else None
    if entry is None or entry.domain!="switch_as_x" or getattr(entry.state,"value",None)!="loaded":
        return False
    config={**entry.data,**entry.options}
    return config.get("entity_id")==source and config.get("invert") is False and config.get("target_domain")=="light"
