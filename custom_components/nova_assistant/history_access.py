"""Shared permission-checked Recorder access for diagnostics and voice."""
from datetime import timedelta
from .const import DEFAULTS
from .core import Invalid
from .executor import allowed
from .data_quality import UNITS, QualityError
from .history_quality import aggregate_hours, aggregate_energy_balance, split_window, merge_chunks

def history_sources(rule,op):
    if not rule or rule.attribute or rule.operation not in {"read","balance"}:
        raise Invalid("History requires an approved numeric read or balance")
    if rule.operation=="balance":
        if op!="energy" or len(rule.history_sources)!=3:
            raise Invalid("Historical balance requires three approved energy counters")
        ids=rule.history_sources
    elif op=="energy" and rule.history_sources:
        ids=rule.history_sources
    else:
        ids=rule.entities
    if any(not eid.startswith("sensor.") for eid in ids):
        raise Invalid("History requires approved sensors")
    return ids


async def read_history(hass,entry,context,rule,window,op,options):
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import list_statistic_ids, statistics_during_period
    def current():
        return {**DEFAULTS,**entry.data,**entry.options}
    if not rule or current()!=options or not rule.enabled or not await allowed(hass,context,rule,options):
        raise Invalid("Permission denied")
    ids=history_sources(rule,op)
    recorder=get_instance(hass)
    def fetch():
        by_id={m["statistic_id"]:m for m in list_statistic_ids(hass,set(ids))}
        series=[]
        for eid in ids:
            metadata=by_id.get(eid)
            if not metadata or metadata.get("source")!="recorder":
                raise QualityError("statistics_unavailable")
            unit=metadata.get("display_unit_of_measurement")
            if unit not in UNITS:
                raise QualityError("unit_mismatch")
            if op=="energy":
                if not metadata.get("has_sum") or UNITS[unit][0]!="energy":
                    raise QualityError("unsupported_aggregation")
            elif int(metadata.get("mean_type") or 0)!=1:
                raise QualityError("unsupported_aggregation")
            series.append(unit)
        chunks=[]
        for part in split_window(window):
            rows=statistics_during_period(hass,part.start-timedelta(hours=1),part.end,set(ids),"hour",None,{"sum"} if op=="energy" else {op})
            if rule.operation=="balance":
                chunks.append(aggregate_energy_balance([(rows.get(eid,[]),unit) for eid,unit in zip(ids,series)],part))
            else:
                chunks.append(aggregate_hours(rows.get(ids[0],[]),part,op,series[0],"kWh" if op=="energy" else series[0]))
        return merge_chunks(chunks,window,op)
    result=await recorder.async_add_executor_job(fetch)

    if current()!=options or not await allowed(hass,context,rule,options):
        raise Invalid("Permission or configuration changed")
    return {"route":rule.id,"start":window.start.isoformat(),"end":window.end.isoformat(),"aggregation":op,"sources":list(ids),**result}
