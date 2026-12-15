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
_PATTERN=re.compile(r"(?:wie hoch war (?:die|der)|was war (?:die|der)|what was the) ("+_METRIC+r") ("+_MEAS+r") (?:im|in der|in dem|in the|in) (.+?) (?:zeitraum|period) (.+)")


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
    metric, measurement, area, period=match.groups()
    if _KINDS[measurement]=="battery":
        raise ApprovalError("Unsupported historical measurement")
    try:
        window=period_window(period,now)
    except (QualityError,ValueError,OverflowError) as err:
        raise ApprovalError("Invalid historical period") from err
    return HistoricalMeasurement(Request(_KINDS[measurement],_selector(area)),_METRICS[metric],window)
