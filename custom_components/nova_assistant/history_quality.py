"""Bounded historical aggregation of complete Recorder hourly buckets.

Coverage is statistical bucket coverage, not proof of sensor uptime inside a bucket.
Energy uses adjacent reset-normalized Recorder sums, never raw counter differences
or power samples. Partial boundary hours and missing buckets are not extrapolated.
"""
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
import math
from .data_quality import QualityError, convert, number, UNITS

HOUR=3600
MAX_HOURS=24*1830
CHUNK_HOURS=24*90

@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime

    @property
    def seconds(self):
        return self.end.timestamp()-self.start.timestamp()

def parse_window(start,end,now):
    if not all(isinstance(s,str) and len(s)<=40 for s in (start,end)):
        raise QualityError("invalid_period")
    try:
        a,b=(datetime.fromisoformat(s) for s in (start,end))
    except ValueError as err:
        raise QualityError("invalid_period") from err
    if a.tzinfo is None or b.tzinfo is None or now.tzinfo is None:
        raise QualityError("timezone_required")
    a,b=a.astimezone(timezone.utc),b.astimezone(timezone.utc)
    if a>=b or b>now or (b-a).total_seconds()>MAX_HOURS*HOUR:
        raise QualityError("invalid_period")
    return Window(a,b)

def split_window(window):
    """UTC-hour aligned internal boundaries; no duplicated or lost buckets."""
    start=window.start
    while start<window.end:
        boundary=(math.floor(start.timestamp()/HOUR)+CHUNK_HOURS)*HOUR
        end=min(window.end,datetime.fromtimestamp(boundary,timezone.utc))
        yield Window(start,end)
        start=end

def merge_chunks(chunks,window,operation):
    """Combine nonoverlapping statistics, weighting means by covered seconds."""
    if not chunks:
        raise QualityError("statistics_unavailable")
    unit=chunks[0]["unit"]
    if any(c["unit"]!=unit for c in chunks):
        raise QualityError("unit_mismatch")
    valid=[c for c in chunks if c["value"] is not None]
    covered=sum(c["covered_seconds"] for c in chunks)
    if not valid:
        value=None
    elif operation=="energy":
        value=math.fsum(c["value"] for c in valid)
    elif operation=="mean":
        value=math.fsum(c["value"]*c["covered_seconds"] for c in valid)/covered
    else:
        value=(min if operation=="min" else max)(c["value"] for c in valid)
    result={"value":value,"unit":unit,"status":"unavailable" if value is None else "complete" if covered==window.seconds else "partial",
            "coverage":covered/window.seconds,"covered_seconds":covered,"requested_seconds":window.seconds,
            "missing_hour_count":sum(c["missing_hour_count"] for c in chunks),
            "excluded_boundary_seconds":math.fsum(c["excluded_boundary_seconds"] for c in chunks),
            "coverage_kind":"recorder_hourly_buckets"}
    if all("source_coverage" in c for c in chunks):
        result["source_coverage"]=[math.fsum(c["source_coverage"][i]*c["requested_seconds"] for c in chunks)/window.seconds for i in range(len(chunks[0]["source_coverage"]))]
    return result

def hour_values(rows,window,operation,source_unit,target_unit):
    """Only exact, complete UTC hourly buckets. Negative energy changes rejected."""
    if operation not in {"energy","mean","min","max"}:
        raise QualityError("unsupported_aggregation")
    if operation=="energy" and (source_unit not in UNITS or UNITS[source_unit][0]!="energy"):
        raise QualityError("unit_mismatch")
    # Validate units even when there are no rows.
    convert(0,source_unit,target_unit)
    start=math.ceil(window.start.timestamp()/HOUR)*HOUR
    end=math.floor(window.end.timestamp()/HOUR)*HOUR
    by_start={}
    duplicates=set()
    for row in rows:
        try:
            ts=number(row.get("start"))
            stop=number(row.get("end"))
        except (AttributeError,QualityError):
            continue
        if ts%HOUR or stop-ts!=HOUR or ts<start-HOUR or ts>=end:
            continue
        if ts in by_start:
            duplicates.add(ts)
        by_start[ts]=row
    values={}
    gaps=[]
    for ts in range(start,end,HOUR):
        row=by_start.get(ts)
        try:
            if row is None or ts in duplicates:
                raise QualityError("missing_bucket")
            if operation=="energy":
                prev=by_start.get(ts-HOUR)
                if prev is None or ts-HOUR in duplicates:
                    raise QualityError("missing_baseline")
                n=number(row.get("sum"))-number(prev.get("sum"))
                if n<0:
                    raise QualityError("negative_change")
            else:
                n=number(row.get(operation))
            values[ts]=convert(n,source_unit,target_unit)
        except QualityError:
            gaps.append(ts)
    return values, len(gaps), max(0,window.seconds-max(0,end-start))

def coverage_result(values,window,operation,target_unit,gap_count,boundary):
    covered=len(values)*HOUR
    coverage=covered/window.seconds
    if not values:
        value=None
    elif operation=="energy":
        value=math.fsum(values.values())
    elif operation=="mean":
        value=math.fsum(values.values())/len(values)
    else:
        value=(min if operation=="min" else max)(values.values())
    return {"value":value,"unit":target_unit,"status":"unavailable" if value is None else "complete" if covered==window.seconds else "partial",
            "coverage":coverage,"covered_seconds":covered,"requested_seconds":window.seconds,
            "missing_hour_count":gap_count,"excluded_boundary_seconds":boundary,
            "coverage_kind":"recorder_hourly_buckets"}

def aggregate_hours(rows,window,operation,source_unit,target_unit):
    values,gaps,boundary=hour_values(rows,window,operation,source_unit,target_unit)
    return coverage_result(values,window,operation,target_unit,gaps,boundary)

def aggregate_energy_balance(series,window):
    """Import + production - export only over the common valid hours."""
    if len(series)!=3:
        raise QualityError("invalid_balance")
    per_source=[hour_values(rows,window,"energy",unit,"kWh") for rows,unit in series]
    imports,production,exports=(x[0] for x in per_source)
    shared=imports.keys() & production.keys() & exports.keys()
    values={}
    for ts in shared:
        net=imports[ts]+production[ts]-exports[ts]
        if math.isfinite(net) and net>=0:
            values[ts]=net
    boundary=per_source[0][2]
    count=int((window.seconds-boundary)/HOUR)
    result=coverage_result(values,window,"energy","kWh",count-len(values),boundary)
    result["source_coverage"]=[len(x[0])*HOUR/window.seconds for x in per_source]
    return result
