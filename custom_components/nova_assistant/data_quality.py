"""Deterministic, opt-in numeric source quality. No HA access or model calls."""
from dataclasses import dataclass
import math
from datetime import datetime
import re

# Explicit dimensional conversion only; no guessing from labels.
UNITS = {"W":("power",1,0),"kW":("power",1000,0),
         "Wh":("energy",1,0),"kWh":("energy",1000,0),"MWh":("energy",1000000,0),
         "°C":("temperature",1,0),"°F":("temperature",5/9,-32*5/9),
         "%":("percent",1,0),"EUR/kWh":("price",1,0),"ct/kWh":("price",.01,0)}
KINDS={"measured","reported","estimated"}
ENTITY=re.compile(r"^(sensor|input_number)\.[a-z0-9_]+$")

class QualityError(ValueError):
    pass

def number(value):
    if isinstance(value,bool):
        raise QualityError("not_numeric")
    try:
        n=float(value)
    except (ValueError,TypeError,OverflowError) as err:
        raise QualityError("not_numeric") from err
    if not math.isfinite(n):
        raise QualityError("not_numeric")
    return n

def convert(value,source,target):
    if source not in UNITS or target not in UNITS or UNITS[source][0]!=UNITS[target][0]:
        raise QualityError("unit_mismatch")
    _,scale,offset=UNITS[source]
    _,ts,to=UNITS[target]
    return number((number(value)*scale+offset-to)/ts)

@dataclass(frozen=True)
class Source:
    entity_id: str
    max_age: int
    kind: str
    clock: str

@dataclass(frozen=True)
class Quality:
    unit: str
    minimum: float
    maximum: float
    tolerance: float
    sources: tuple[Source,...]

@dataclass(frozen=True)
class Sample:
    value: object
    unit: str
    reported: datetime | None
    updated: datetime | None

@dataclass(frozen=True)
class Result:
    value: float | None
    source: str | None
    kind: str | None
    age_seconds: float | None
    status: str
    sources: tuple[tuple[str,str],...]

def parse_quality(raw,primary):
    if raw is None:
        return None
    if not isinstance(raw,dict) or set(raw)!={"unit","minimum","maximum","tolerance","sources"}:
        raise QualityError("invalid_quality_config")
    unit=raw["unit"]
    if not isinstance(unit,str) or unit not in UNITS:
        raise QualityError("invalid_quality_unit")
    low,high,tolerance=map(number,(raw["minimum"],raw["maximum"],raw["tolerance"]))
    if low>=high or tolerance<0 or tolerance>high-low:
        raise QualityError("invalid_quality_bounds")
    if UNITS[unit][0]=="percent" and (low<0 or high>100):
        raise QualityError("invalid_percent_bounds")
    rows=raw["sources"]
    if not isinstance(rows,list) or not 1<=len(rows)<=5:
        raise QualityError("invalid_quality_sources")
    sources=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"entity_id","max_age","kind","clock"}:
            raise QualityError("invalid_quality_source")
        eid,age,kind,clock=(row[k] for k in ("entity_id","max_age","kind","clock"))
        if (not isinstance(eid,str) or not ENTITY.fullmatch(eid) or
            type(age) is not int or not 1<=age<=604800 or
            not isinstance(kind,str) or kind not in KINDS or clock not in ("reported","updated")):
            raise QualityError("invalid_quality_source")
        sources.append(Source(eid,age,kind,clock))
    if sources[0].entity_id!=primary or len({s.entity_id for s in sources})!=len(sources):
        raise QualityError("invalid_quality_primary")
    return Quality(unit,low,high,tolerance,tuple(sources))

def select_quality(config,samples,now):
    """Sources ordered by explicitly reviewed reliability, never by LLM choice.
    HA timestamps describe HA reports/updates, not necessarily physical measurement age.
    A conflict is disclosed; an ordered valid source wins, never averaged.
    """
    valid=[]
    statuses=[]
    for source in config.sources:
        sample=samples.get(source.entity_id)
        if sample is None or sample.value in (None,"","unknown","unavailable"):
            statuses.append((source.entity_id,"unavailable"))
            continue
        stamp=sample.reported if source.clock=="reported" else sample.updated
        if not isinstance(stamp,datetime) or stamp.tzinfo is None or now.tzinfo is None:
            statuses.append((source.entity_id,"missing_timestamp"))
            continue
        age=(now-stamp).total_seconds()
        if age<0 or age>source.max_age:
            statuses.append((source.entity_id,"future_timestamp" if age<0 else "stale"))
            continue
        try:
            n=convert(sample.value,sample.unit,config.unit)
        except QualityError as err:
            statuses.append((source.entity_id,str(err)))
            continue
        if not config.minimum<=n<=config.maximum:
            statuses.append((source.entity_id,"out_of_range"))
            continue
        statuses.append((source.entity_id,"valid"))
        valid.append((source,n,age))
    if not valid:
        return Result(None,None,None,None,"unavailable",tuple(statuses))
    source,value,age=valid[0]
    conflict=any(abs(value-other)>config.tolerance for _,other,_ in valid[1:])
    status="conflict" if conflict else "fallback" if source!=config.sources[0] else "ok"
    return Result(value,source.entity_id,source.kind,age,status,tuple(statuses))
