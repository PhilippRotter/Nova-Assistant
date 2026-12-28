"""Synthetic outcomes for conversation replay. These are never HA state."""
from dataclasses import dataclass

from .core import Invalid
from .dynamic_query import UNITS
from .data_quality import UNITS as RECORDER_UNITS


@dataclass(frozen=True)
class RecorderResult:
    targets: tuple[str,...]
    operation: str
    period: str
    value: int | float | None
    unit: str
    coverage: int | float

    def accepts(self,plan,measurement):
        units=UNITS.get(measurement,RECORDER_UNITS)
        if self.operation=="history_energy":
            units=("kWh",)
        return (self.value is not None and self.coverage>0 and self.targets==tuple(plan["targets"])
                and self.operation==plan["operation"] and self.period==plan["period"]
                and self.unit in units)


@dataclass(frozen=True)
class QualityResult:
    target: str
    status: str
    value: int | float | None
    unit: str

    def accepts(self,target,policy):
        return (self.target==target and self.status in {"ok","fallback"} and self.value is not None
                and self.unit==policy.unit and policy.minimum<=self.value<=policy.maximum)


@dataclass(frozen=True)
class LightResult:
    target: str
    operation: str
    status: str
    value: int | str | None
    transition: int | None

    def accepts(self,reviewed):
        return (self.status=="verified" and (self.target,self.operation,self.value,self.transition)==
                (reviewed.entity,reviewed.operation,reviewed.value,reviewed.transition))


def _number(value):
    return type(value) in (int,float) and -10**15<=value<=10**15


def _text(value,limit=255):
    return isinstance(value,str) and 0<len(value)<=limit and value.isprintable()


def parse_replay_result(raw):
    if raw is None:
        return None
    if not isinstance(raw,dict):
        raise Invalid("Invalid replay result")
    kind=raw.get("kind")
    fields={key:value for key,value in raw.items() if key!="kind"}
    if kind=="recorder" and set(fields)=={"targets","operation","period","value","unit","coverage"}:
        targets=fields["targets"]
        if (isinstance(targets,list) and 1<=len(targets)<=5 and all(_text(x) for x in targets)
                and all(_text(fields[key],100) for key in ("operation","period","unit"))
                and (fields["value"] is None or _number(fields["value"]))
                and _number(fields["coverage"]) and 0<=fields["coverage"]<=1
                and (fields["value"] is None)==(fields["coverage"]==0)):
            return RecorderResult(**{**fields,"targets":tuple(targets)})
    if kind=="quality" and set(fields)=={"target","status","value","unit"}:
        if (all(_text(fields[key]) for key in ("target","status","unit"))
                and fields["status"] in ("ok","fallback","unavailable","conflict")
                and (fields["value"] is None or _number(fields["value"]))):
            return QualityResult(**fields)
    if kind=="light" and set(fields)=={"target","operation","status","value","transition"}:
        if (all(_text(fields[key]) for key in ("target","operation","status"))
                and fields["status"] in ("verified","failed","unverified")
                and (fields["value"] is None or type(fields["value"]) is int or _text(fields["value"]))
                and (fields["transition"] is None or type(fields["transition"]) is int)):
            return LightResult(**fields)
    raise Invalid("Invalid replay result")
