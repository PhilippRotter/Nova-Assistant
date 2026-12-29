"""Parameterized historical measurements reuse the existing Recorder policy."""
import re
from dataclasses import dataclass

from .approvals import ApprovalError
from .dynamic_query import Request, MEASUREMENTS, _selector
from .history_query import period_window, normalize
from .data_quality import QualityError
from .language_fragments import frame
from .semantic_query import candidate as scoped_measurement

_KINDS={alias:kind for kind,aliases in MEASUREMENTS.items() for alias in aliases}
_METRICS={"durchschnittliche":"mean","mittlere":"mean","niedrigste":"min","höchste":"max",
          "maximale":"max","minimale":"min","durchschnittlichen":"mean","mittleren":"mean",
          "average":"mean","mean":"mean","minimum":"min","maximum":"max"}
_MEAS="|".join(re.escape(x) for x in sorted(_KINDS,key=len,reverse=True))
_METRIC="|".join(re.escape(x) for x in _METRICS)
_PATTERN=re.compile(r"(?:wie hoch war (?:die|der)|was war (?:die|der)|what was the) ("+_METRIC+r") ("+_MEAS+r") (?:im|in der|in dem|in the|in) (.+)")


@dataclass(frozen=True)
class HistoricalMeasurement:
    request: Request
    aggregation: str
    window: object
    grounded_day: bool = False


def parse_dynamic_history(text, now):
    if not isinstance(text,str) or len(text)>350 or not all(c.isprintable() for c in text):
        return None
    phrase=normalize(text).replace(","," ")
    phrase=" ".join(phrase.split())
    # Explicit compounds carry both measurement and aggregation.
    # Expand only these fixed phrases, not arbitrary room or device labels.
    phrase=re.sub(r"^((?:wie hoch war|was war)(?: .+?)? (?:die|der)) (mindesttemperatur|höchsttemperatur) (?=(?:im|in der|in dem|in) )",
                  lambda m: m[1]+(" niedrigste temperatur " if m[2]=="mindesttemperatur" else " höchste temperatur "),phrase)
    match=_PATTERN.fullmatch(phrase)
    # A complete time phrase before the measurement, e.g. "Was war gestern
    # die höchste Temperatur im Raum?". No arbitrary tokens are dropped.
    if not match:
        front=re.fullmatch(r"(?:wie hoch war|was war) (.+?) (?:die|der) ("+_METRIC+r") ("+_MEAS+r") (?:im|in der|in dem|in) (.+)",phrase)
        if front:
            period,metric,measurement,area=front.groups()
            if _KINDS[measurement]=="battery":
                raise ApprovalError("Unsupported historical measurement")
            try:
                window=period_window(period,now)
            except (QualityError,ValueError,OverflowError) as err:
                raise ApprovalError("Invalid historical period") from err
            return HistoricalMeasurement(Request(_KINDS[measurement],_selector(area)),_METRICS[metric],window)
    if not match:
        # Closed flexible word-order variants for temperature. Every token
        # must be accounted for as a literal, a period or an exact room.
        metric_words={"durchschnittlich":"mean","im durchschnitt":"mean",
                      "maximal":"max","minimal":"min"}
        metrics="|".join(re.escape(x) for x in sorted(metric_words,key=len,reverse=True))
        prefix=r"(?:wie (?:warm|kalt) war es|(?:sag|sage) mir(?: bitte)? wie (?:warm|kalt) es)"
        scope=r"(?:im|in der|in dem|in)"
        body=re.sub(r" war$","",phrase)
        m=re.fullmatch(prefix+r" (.+?) ("+metrics+r") "+scope+r" (.+)",body)
        if m:
            period,metric,area=m.groups()
        else:
            m=re.fullmatch(prefix+r" "+scope+r" (.+?) ("+metrics+r") (.+)",body)
            if m:
                area,metric,period=m.groups()
            else:
                m=re.fullmatch(prefix+r" (.+?) "+scope+r" (.+?) ("+metrics+r")",body)
                if not m:
                    return None
                period,area,metric=m.groups()
        try:
            window=period_window(period,now)
        except (QualityError,ValueError,OverflowError) as err:
            raise ApprovalError("Invalid historical period") from err
        return HistoricalMeasurement(Request("temperature",_selector(area)),metric_words[metric],window)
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


_WORD_ORDER_PERIOD = re.compile(r"\b(?:gestern|(?:vom|am) vortag|yesterday)\b")
_WORD_ORDER_AGGREGATION = re.compile(
    r"\b(?:(?P<mean>tagesmittel(?:wert)?|durchschnitt\w*|mittelwert|im (?:mittel|schnitt)|average|mean)"
    r"|(?P<min>minimum|tiefstwert|minimal\w*|niedrigst\w*)"
    r"|(?P<max>maximum|höchstwert|maximal\w*|höchst\w*))\b"
)


def grounded_history(text, profiles, now):
    """Recover an explicit day and aggregate in a grounded room question."""
    phrase=frame(text)
    periods=tuple(_WORD_ORDER_PERIOD.finditer(phrase))
    operations=tuple(_WORD_ORDER_AGGREGATION.finditer(phrase))
    if len(periods)!=1 or len(operations)!=1:
        return None
    left,right=sorted((periods[0].span(),operations[0].span()))
    remainder=phrase[:left[0]]+" "+phrase[left[1]:right[0]]+" "+phrase[right[1]:]
    request=scoped_measurement(remainder.strip()+"?",profiles,historical=True)
    if request is None or request.measurement not in {"temperature","humidity","pressure"}:
        return None
    return HistoricalMeasurement(request,operations[0].lastgroup,period_window("gestern",now),grounded_day=True)
