"""Deterministic, opt-in numeric source quality. No HA access or model calls."""
from dataclasses import dataclass
import math
from datetime import datetime
import re

# Explicit dimensional conversion only; no guessing from labels.
UNITS = {"W":("power",1,0),"kW":("power",1000,0),
         "Wh":("energy",1,0),"kWh":("energy",1000,0),"MWh":("energy",1000000,0),
         "°C":("temperature",1,0),"°F":("temperature",5/9,-32*5/9),
         "%":("percent",1,0),"K":("temperature",1,-273.15),
         "Pa":("pressure",1,0),"hPa":("pressure",100,0),"kPa":("pressure",1000,0),
         "mbar":("pressure",100,0),"bar":("pressure",100000,0),
         "psi":("pressure",6894.757293168,0),"MPa":("pressure",1000000,0),
         "inHg":("pressure",3386.389,0),"mmHg":("pressure",133.322387415,0),"EUR/kWh":("price",1,0),"ct/kWh":("price",.01,0),
         "EUR":("currency_eur",1,0),"€":("currency_eur",1,0),
         "COP":("coefficient_of_performance",1,0),
         "L":("volume",1,0),"mL":("volume",.001,0),"m³":("volume",1000,0)}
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
    status_entity: str = ""
    status_value: str = ""
    receipt_entity: str = ""
    receipt_max_age: int = 0
    status_max_age: int = 0

@dataclass(frozen=True)
class Quality:
    unit: str
    minimum: float
    maximum: float
    tolerance: float
    sources: tuple[Source,...]
    conflict_policy: str = "prefer"
    pv_missing_zero: bool = False

@dataclass(frozen=True)
class Sample:
    value: object
    unit: str
    reported: datetime | None
    updated: datetime | None
    captured: datetime | None = None
    status: str | None = None
    receipt: datetime | None = None
    status_reported: datetime | None = None

@dataclass(frozen=True)
class Result:
    value: float | None
    source: str | None
    kind: str | None
    age_seconds: float | None
    status: str
    sources: tuple[tuple[str,str],...]
    clock: str | None = None

def parse_quality(raw,primary):
    if raw is None:
        return None
    required_fields={"unit","minimum","maximum","tolerance","sources"}
    if not isinstance(raw,dict) or not required_fields<=set(raw) or set(raw)-required_fields-{"conflict_policy","pv_missing_zero"}:
        raise QualityError("invalid_quality_config")
    policy=raw.get("conflict_policy","prefer")
    if policy not in ("prefer","reject"):
        raise QualityError("invalid_conflict_policy")
    unit=raw["unit"]
    if not isinstance(unit,str) or unit not in UNITS:
        raise QualityError("invalid_quality_unit")
    low,high,tolerance=map(number,(raw["minimum"],raw["maximum"],raw["tolerance"]))
    if low>=high or tolerance<0 or tolerance>high-low:
        raise QualityError("invalid_quality_bounds")
    if UNITS[unit][0]=="percent" and (low<0 or high>100):
        raise QualityError("invalid_percent_bounds")
    pv_zero=raw.get("pv_missing_zero",False)
    if type(pv_zero) is not bool or (pv_zero and (UNITS[unit][0]!="power" or low!=0)):
        raise QualityError("invalid_pv_zero_policy")
    rows=raw["sources"]
    if not isinstance(rows,list) or not 1<=len(rows)<=5:
        raise QualityError("invalid_quality_sources")
    sources=[]
    for row in rows:
        required={"entity_id","max_age","kind","clock"}
        if not isinstance(row,dict) or not required<=set(row) or set(row)-required-{"status_entity","status_value","receipt_entity","receipt_max_age","status_max_age"}:
            raise QualityError("invalid_quality_source")
        eid,age,kind,clock=(row[k] for k in ("entity_id","max_age","kind","clock"))
        if (not isinstance(eid,str) or not ENTITY.fullmatch(eid) or
            type(age) is not int or not 1<=age<=604800 or
            not isinstance(kind,str) or kind not in KINDS or clock not in ("reported","updated","captured")):
            raise QualityError("invalid_quality_source")
        status_entity=row.get("status_entity","")
        status_value=row.get("status_value","")
        receipt_entity=row.get("receipt_entity","")
        receipt_max_age=row.get("receipt_max_age",0)
        status_max_age=row.get("status_max_age",0)
        if type(status_max_age) is not int or not 0<=status_max_age<=604800 or (status_max_age and not status_entity):
            raise QualityError("invalid_quality_guard")
        if (not isinstance(status_entity,str) or not isinstance(status_value,str) or
            bool(status_entity)!=bool(status_value) or
            (status_entity and (not ENTITY.fullmatch(status_entity) or not status_entity.startswith("sensor.") or
                                len(status_value)>40 or not re.fullmatch(r"[a-zA-Z0-9_ .-]+",status_value))) or
            not isinstance(receipt_entity,str) or type(receipt_max_age) is not int or
            bool(receipt_entity)!=bool(receipt_max_age) or
            (receipt_entity and (not ENTITY.fullmatch(receipt_entity) or not receipt_entity.startswith("sensor.") or
                                 not 1<=receipt_max_age<=604800))):
            raise QualityError("invalid_quality_guard")
        if (status_entity and status_entity==eid) or (receipt_entity and receipt_entity in (eid,status_entity)):
            raise QualityError("invalid_quality_guard")
        sources.append(Source(eid,age,kind,clock,status_entity,status_value,receipt_entity,receipt_max_age,status_max_age))
    if sources[0].entity_id!=primary or len({s.entity_id for s in sources})!=len(sources):
        raise QualityError("invalid_quality_primary")
    return Quality(unit,low,high,tolerance,tuple(sources),policy,pv_zero)

def quality_entities(config):
    """Include explicit validation inputs in the same read authorization boundary."""
    return tuple(dict.fromkeys(e for s in config.sources for e in (s.entity_id,s.status_entity,s.receipt_entity) if e))

def timestamp(value):
    """Only explicit timezone-aware ISO timestamps, no assumption about local time."""
    if not isinstance(value,str) or len(value)>80:
        return None
    try:
        stamp=datetime.fromisoformat(value)
        return stamp if stamp.tzinfo is not None and stamp.utcoffset() is not None else None
    except (ValueError,TypeError,OverflowError):
        return None

def age_seconds(now,stamp):
    if not isinstance(stamp,datetime) or stamp.tzinfo is None or now.tzinfo is None or stamp.utcoffset() is None or now.utcoffset() is None:
        return None
    # Compare physical UTC instants, including both occurrences of a repeated local hour.
    return now.timestamp()-stamp.timestamp()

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
        if source.status_entity and sample.status!=source.status_value:
            statuses.append((source.entity_id,"invalid_source_status"))
            continue
        if source.status_max_age:
            status_age=age_seconds(now,sample.status_reported)
            if status_age is None or not 0<=status_age<=source.status_max_age:
                statuses.append((source.entity_id,"stale_source_status"))
                continue
        if source.receipt_entity:
            receipt_age=age_seconds(now,sample.receipt)
            if receipt_age is None or not 0<=receipt_age<=source.receipt_max_age:
                statuses.append((source.entity_id,"invalid_receipt"))
                continue
        stamp={"reported":sample.reported,"updated":sample.updated,"captured":sample.captured}[source.clock]
        age=age_seconds(now,stamp)
        if age is None:
            statuses.append((source.entity_id,"missing_timestamp"))
            continue
        if source.clock=="captured" and source.receipt_entity and stamp.timestamp()>sample.receipt.timestamp():
            statuses.append((source.entity_id,"invalid_receipt"))
            continue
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
        if config.pv_missing_zero:
            # Explicit installation policy, not a measured zero or a historical sample.
            return Result(0.0,None,"estimated",None,"pv_zero_assumed",tuple(statuses))
        return Result(None,None,None,None,"unavailable",tuple(statuses))
    source,value,age=valid[0]
    conflict=any(abs(value-other)>config.tolerance for _,other,_ in valid[1:])
    if conflict and config.conflict_policy=="reject":
        return Result(None,None,None,None,"conflict_unresolved",tuple(statuses))
    status="conflict" if conflict else "fallback" if source!=config.sources[0] else "ok"
    return Result(value,source.entity_id,source.kind,age,status,tuple(statuses),source.clock)
