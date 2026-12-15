"""Parameterized historical measurements reuse the existing Recorder policy."""
import re
from dataclasses import dataclass

from .approvals import ApprovalError
from .dynamic_query import Request, MEASUREMENTS, _selector
from .history_query import period_window, normalize
from .data_quality import QualityError

_KINDS={alias:kind for kind,aliases in MEASUREMENTS.items() for alias in aliases}
_METRICS={"durchschnittliche":"mean","mittlere":"mean","niedrigste":"min","höchste":"max",
          "average":"mean","mean":"mean","minimum":"min","maximum":"max"}
_MEAS="|".join(re.escape(x) for x in sorted(_KINDS,key=len,reverse=True))
_METRIC="|".join(re.escape(x) for x in _METRICS)
_PATTERN=re.compile(r"(?:wie hoch war (?:die|der)|was war (?:die|der)|what was the) ("+_METRIC+r") ("+_MEAS+r") (?:im|in der|in dem|in the|in) (.+)")


@dataclass(frozen=True)
class HistoricalMeasurement:
    request: Request
    aggregation: str
    window: object


def parse_dynamic_history(text, now):
    if not isinstance(text,str) or len(text)>350 or not all(c.isprintable() for c in text):
        return None
    match=_PATTERN.fullmatch(normalize(text))
    if not match:
        return None
    metric, measurement, rest=match.groups()
    if _KINDS[measurement]=="battery":
        raise ApprovalError("Unsupported historical measurement")
    explicit=re.split(r" (?:zeitraum|period) ",rest)
    if len(explicit)>2:
        raise ApprovalError("Invalid historical period")
    if len(explicit)==2:
        candidates=[tuple(explicit)]
    else:
        tokens=rest.split()
        candidates=[(" ".join(tokens[:i])," ".join(tokens[i:])) for i in range(1,len(tokens))]
    valid=[]
    for area,period in candidates:
        try:
            window=period_window(period,now)
            valid.append((area,window))
        except (QualityError,ValueError,OverflowError):
            continue
    if not valid:
        raise ApprovalError("Invalid historical period")
    # Prefer the longest complete period suffix, not a trailing date fragment.
    area,window=min(valid,key=lambda item:len(item[0]))
    return HistoricalMeasurement(Request(_KINDS[measurement],_selector(area)),_METRICS[metric],window)
