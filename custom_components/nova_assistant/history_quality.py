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
MAX_HOURS=24*366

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

def aggregate_hours(rows,window,operation,source_unit,target_unit):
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
    values=[]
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
            values.append(convert(n,source_unit,target_unit))
        except QualityError:
            gaps.append(ts)
    covered=len(values)*HOUR
    coverage=covered/window.seconds
    if not values:
        value=None
    elif operation=="energy":
        value=math.fsum(values)
    elif operation=="mean":
        value=math.fsum(values)/len(values)
    else:
        value=(min if operation=="min" else max)(values)
    return {"value":value,"unit":target_unit,"status":"unavailable" if value is None else "complete" if covered==window.seconds else "partial",
            "coverage":coverage,"covered_seconds":covered,"requested_seconds":window.seconds,
            "missing_hour_count":len(gaps),"excluded_boundary_seconds":max(0,window.seconds-max(0,end-start)),
            "coverage_kind":"recorder_hourly_buckets"}
