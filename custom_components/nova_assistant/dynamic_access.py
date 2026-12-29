"""Trusted HA registry adapter and bounded dynamic scalar reads.

No service calls, model-selected entity identifiers or attribute access.
Only the four explicitly supported numeric device classes are handled here.
"""
from dataclasses import dataclass
import hashlib

from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, floor_registry as fr
from homeassistant.util import dt as dt_util

from .approvals import ApprovalError, Profile, parse_catalog
from .core import Invalid, Rule, finite
from .dynamic_query import LABELS, MEASUREMENTS, OUTDOOR_AREAS, UNITS, Request, resolve_request, measurement_kind, registered_measurement_kind
from .executor import allowed, execute


def labels(*values):
    return tuple(dict.fromkeys(v.strip() for v in values
                               if isinstance(v, str) and 0 < len(v.strip()) <= 120))


def profiles(hass):
    """Include denied, disabled and unavailable registry rows in ambiguity checks.

    Prefer live device class, otherwise use registered metadata. No label-based
    guess of the measurement type and no unregistered entity as a target.
    """
    entities = er.async_get(hass)
    devices = dr.async_get(hass)
    areas = ar.async_get(hass)
    floors = fr.async_get(hass)
    for row in entities.entities.values():
        if not row.entity_id.startswith("sensor."):
            continue
        state = hass.states.get(row.entity_id)
        kind = registered_measurement_kind(row,state)
        if kind not in MEASUREMENTS:
            continue
        device = devices.async_get(row.device_id) if row.device_id else None
        area_id = row.area_id or (device.area_id if device else None)
        area = areas.async_get_area(area_id) if area_id else None
        if area is None:
            continue
        floor_id = getattr(area, "floor_id", None)
        floor = floors.async_get_floor(floor_id) if floor_id else None
        area_labels=labels(area.name,*(getattr(area,"aliases",()) or ()))
        if any(label.casefold() in OUTDOOR_AREAS for label in area_labels):
            area_labels=labels(*area_labels,"außen")
        yield Profile(
            row.entity_id, area_id,area_labels,
            labels(floor.name, *(getattr(floor, "aliases", ()) or ())) if floor else (),
            labels(row.name, row.original_name, state.name if state is not None else None,
                   *(getattr(row, "aliases", ()) or ()),
                   getattr(device, "name_by_user", None), getattr(device, "name", None)),
            (kind,),
        )


def resolve_target(hass, catalog, request):
    if request.measurement=="technical_pressure" and request.device is None:
        raise ApprovalError("Specify the technical pressure device")
    eid = resolve_request(catalog, profiles(hass), request)
    row = er.async_get(hass).async_get(eid)
    if row is None or row.disabled_by is not None:
        raise ApprovalError("Target not available")
    return eid


def fixed_read_request(hass, catalog, rule):
    """Derive a reusable room anchor from an exact, successful scalar route."""
    if (rule.operation!="read" or len(rule.entities)!=1 or rule.attribute
            or rule.factor!=1 or not rule.entities[0].startswith("sensor.")):
        return None
    eid=rule.entities[0]
    profile=next((p for p in profiles(hass) if p.entity==eid),None)
    if profile is not None and profile.measurements[0] in {"temperature","humidity","pressure"}:
        # Try the unqualified room first. A floor can disambiguate identical
        # room names, but never changes which sensor a fixed route read.
        for floor in (None,*profile.floors):
            request=Request(profile.measurements[0],profile.areas[0],floor=floor)
            try:
                if resolve_target(hass,catalog,request)==eid:
                    return request
            except ApprovalError:
                continue
    return None


def legacy_dependencies(rules, eid):
    """Do not bypass a dedicated legacy quality profile or rule restriction."""
    related = tuple(r for r in rules if eid in r.required_entities)
    if any(not r.enabled or r.operation != "read" or r.entities != (eid,)
           or r.operand_quality or r.attribute or r.factor != 1
           or r.response_template for r in related):
        raise ApprovalError("Target requires a dedicated verified profile")
    if sum(bool(r.quality) for r in related)>1 or any(
            r.quality and (len(r.quality.sources)!=1 or r.quality.sources[0].entity_id!=eid)
            for r in related):
        raise ApprovalError("Target requires a dedicated verified profile")
    return related


@dataclass(frozen=True)
class DynamicRead:
    route: str
    entity_id: str
    label: str
    value: float
    unit: str
    reported: str
    answer: str | None = None
    history_route: str | None = None


async def authorize_dynamic(hass,entry,context,request,options,rules,*,history=False):
    """Bind and authorize a source before state or Recorder evaluation."""
    from .const import DEFAULTS

    catalog=parse_catalog(options.get("approval_catalog"))
    eid=resolve_target(hass,catalog,request)
    dependencies=legacy_dependencies(rules,eid)
    if history and any(r.history_phrases or r.history_topics or r.history_sources for r in dependencies):
        raise ApprovalError("Target requires a dedicated verified profile")
    route="dynamic_"+hashlib.sha256(eid.encode()).hexdigest()[:20]
    check=Rule(route,"Dynamic history" if history else "Dynamic measurement",(),"read",(eid,))
    for rule in (*dependencies,check):
        if not await allowed(hass,context,rule,options):
            raise Invalid("Permission denied")
    if {**DEFAULTS,**entry.data,**entry.options}!=options or resolve_target(hass,catalog,request)!=eid:
        raise Invalid("Permission denied")
    return catalog,check,dependencies


async def confirm_semantic_measurement(hass,entry,provider,context,text,request,options,rules):
    """Expose the bounded measurement choice only after source authorization."""
    _,check,_=await authorize_dynamic(hass,entry,context,request,options,rules)
    if not await provider.classify_measurement(text,request.measurement):
        return None
    return check.entities[0]


async def plan_measurement(hass,entry,context,request,options,rules,*,expected_entity=None):
    """Validate a live scalar without executing a rule or reading Recorder."""
    catalog,check,dependencies=await authorize_dynamic(hass,entry,context,request,options,rules)
    eid=check.entities[0]
    if expected_entity is not None and eid!=expected_entity:
        raise Invalid("Permission denied")
    histories=[rule.id for rule in dependencies if rule.history_phrases and set(rule.history_sources)<={eid}]
    history_route=histories[0] if len(histories)==1 else None
    state = hass.states.get(eid)
    if state is None or state.state in ("unknown", "unavailable"):
        raise Invalid("Unavailable entity")
    if measurement_kind(state.attributes.get("device_class")) != request.measurement:
        raise Invalid("Unavailable data")
    unit = state.attributes.get("unit_of_measurement")
    if unit not in UNITS[request.measurement]:
        raise Invalid("Source units differ")
    quality_rule=next((r for r in dependencies if r.quality),None)
    if quality_rule:
        return catalog,check,history_route,state,unit,quality_rule,None,None
    number = finite(state.state)
    if request.measurement in ("humidity", "battery") and not 0 <= number <= 100:
        raise Invalid("Unavailable data")
    if request.measurement == "pressure" and number <= 0:
        raise Invalid("Unavailable data")
    stamp = getattr(state, "last_reported", None) or state.last_updated
    now = dt_util.utcnow()
    # Dedicated legacy rules may require a tighter bound using last_updated.
    if any(r.max_age and (now - state.last_updated).total_seconds() > r.max_age
           for r in dependencies):
        raise Invalid("State is too old")
    age = (now - stamp).total_seconds()
    max_age = 7 * 86400 if request.measurement == "battery" else 86400
    if age < -60 or age > max_age:
        raise Invalid("State is too old")
    return catalog,check,history_route,state,unit,None,number,stamp


async def read_dynamic(hass,entry,context,request,options,rules,language,*,expected_entity=None):
    from .const import DEFAULTS

    catalog,check,history_route,state,unit,quality_rule,number,stamp=await plan_measurement(
        hass,entry,context,request,options,rules,expected_entity=expected_entity)
    eid=check.entities[0]
    route=check.id
    if quality_rule:
        # Use the existing quality executor, including its validated unit,
        # range and freshness policy, rather than weakening a legacy rule.
        answer=await execute(hass,context,quality_rule,None,options,"",language)
        if ({**DEFAULTS, **entry.data, **entry.options} != options
                or resolve_target(hass,catalog,request)!=eid):
            raise Invalid("Permission denied")
        return DynamicRead(quality_rule.id,eid,"",0.0,unit,"",answer,history_route)
    label = LABELS[request.measurement][0 if language.startswith("de") else 1]
    # Use the trusted registry name in the response, not a model guess.
    label = f"{label} – {state.name[:100]}"
    return DynamicRead(route,eid,label,number,unit,dt_util.as_local(stamp).strftime("%d.%m. %H:%M"),
                       history_route=history_route)


async def plan_dynamic_history(hass,entry,context,query,options,rules):
    """Resolve the existing dedicated route for a recovered explicit day."""
    catalog,check,dependencies=await authorize_dynamic(
        hass,entry,context,query.request,options,rules,history=not query.grounded_day)
    if query.grounded_day:
        from .history_access import history_sources
        profiled=tuple(r for r in dependencies if r.history_phrases or r.history_topics or r.history_sources)
        if profiled:
            matches=[r for r in profiled if r.enabled and any(
                p.aggregation==query.aggregation for p in r.history_phrases
            ) and history_sources(r,query.aggregation)==check.entities]
            if len(matches)!=1:
                raise ApprovalError("Target requires a dedicated verified profile")
            check=matches[0]
    return catalog,check,dependencies


async def read_dynamic_history(hass, entry, context, query, options, rules):
    """Use exactly one approved sensor and the existing Recorder access layer."""
    from .const import DEFAULTS
    from .history_access import read_history
    catalog,check,dependencies=await plan_dynamic_history(hass,entry,context,query,options,rules)
    eid=check.entities[0]
    result = await read_history(hass,entry,context,check,query.window,query.aggregation,options)
    for rule in dependencies:
        if not await allowed(hass,context,rule,options):
            raise Invalid("Permission denied")
    if {**DEFAULTS, **entry.data, **entry.options} != options or resolve_target(hass, catalog, query.request) != eid:
        raise Invalid("Permission denied")
    if result["unit"] not in UNITS[query.request.measurement]:
        raise Invalid("Source units differ")
    return result
