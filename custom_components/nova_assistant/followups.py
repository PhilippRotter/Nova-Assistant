"""Short-lived, single-session context for deterministic READ follow-ups only.

No raw transcript, readings, service names, model output or persistent storage.
Every follow-up still goes through the normal registry and authorization gates.
"""
from dataclasses import dataclass
import re
import time
import unicodedata

from .approvals import ApprovalError
from .dynamic_query import Request, _selector
from .dynamic_history import HistoricalMeasurement
from .history_query import period_window
from .history_quality import Window
from .data_quality import QualityError
from .language_fragments import fragment, joined, measurement_fragment

TTL = 90
LIMIT = 100
ROOM_MEASUREMENTS = frozenset({"temperature", "humidity", "pressure"})
_MEASUREMENTS = {
    "temperatur": "temperature", "raumtemperatur": "temperature",
    "luftfeuchtigkeit": "humidity", "feuchtigkeit": "humidity",
    "luftdruck": "pressure", "temperature": "temperature",
    "room temperature": "temperature", "humidity": "humidity",
    "air pressure": "pressure",
}


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().strip().split()).rstrip("?.!").strip()


def is_followup(text):
    return joined(text)


def resolve_followup(text, previous):
    """Only explicit ellipses; never inherit a device or infer a control."""
    if (previous is None or previous.device is not None
            or previous.measurement not in ROOM_MEASUREMENTS
            or not isinstance(text, str) or len(text) > 160
            or not all(c.isprintable() for c in text)):
        return None
    phrase = fragment(text)
    topic=measurement_fragment(text)
    if topic in _MEASUREMENTS:
        return Request(_MEASUREMENTS[topic], previous.area, floor=previous.floor)
    m = re.fullmatch(r"(?:im|in der|in dem|in the|in|bei) (.+)", phrase)
    if m:
        return Request(previous.measurement, _selector(m[1]))
    return None


_AGGREGATIONS = {
    "im durchschnitt": "mean", "durchschnittlich": "mean", "mittelwert": "mean",
    "average": "mean", "on average": "mean", "mean": "mean",
    "maximal": "max", "maximum": "max", "höchstwert": "max",
    "minimal": "min", "minimum": "min", "tiefstwert": "min",
}
_ROOM_QUESTIONS = {
    "wie warm ist es": "temperature", "wie kalt ist es": "temperature",
    "wie hoch ist die temperatur": "temperature", "wie hoch ist die raumtemperatur": "temperature",
    "wie feucht ist es": "humidity", "wie hoch ist die luftfeuchtigkeit": "humidity",
    "wie hoch ist der luftdruck": "pressure",
    "how warm is it": "temperature", "how cold is it": "temperature",
    "what is the temperature": "temperature", "what is the humidity": "humidity",
    "what is the air pressure": "pressure",
}


def _short(text):
    return isinstance(text,str) and 0 < len(text) <= 160 and all(c.isprintable() for c in text)


def missing_room(text):
    if not _short(text):
        return None
    phrase=fragment(text)
    if re.fullmatch(r"wie (?:hoch )?ist (?:(?:aktuell|gerade) )?der (?:aktuelle |atmosphärische )?luftdruck",phrase):
        return "pressure"
    if re.fullmatch(r"(?:(?:warm|kalt) ist es|ist es (?:warm|kalt))(?: gerade| aktuell)?",phrase):
        return "temperature"
    return _ROOM_QUESTIONS.get(phrase)


def room_reply(text, measurement):
    if not _short(text) or measurement not in ROOM_MEASUREMENTS:
        return None
    match=re.fullmatch(r"(?:im|in der|in dem|in the|in|bei) (.+)",fragment(text))
    if match:
        return Request(measurement,_selector(match[1]))
    return None


def is_topic_reply(text):
    return _short(text) and measurement_fragment(text) in _MEASUREMENTS


def is_room_reply(text):
    return _short(text) and bool(re.match(r"^(?:im|in der|in dem|in the|in|bei) ",fragment(text)))


def known_room_reply(text,profiles):
    if not is_room_reply(text):
        return False
    try:
        fragment=room_reply(text,"temperature")
        return fragment is not None and any(fragment.area==normalize(label)
            for profile in profiles for label in profile.areas)
    except ApprovalError:
        return False


@dataclass(frozen=True)
class PeriodClarification:
    window: Window


def historical_followup(text, request, now, previous_history=None):
    """A complete explicit period, with an explicit or already established metric.

    Never default a current-to-historical question to a guessed aggregation.
    """
    if (request is None or request.device is not None
            or request.measurement not in ROOM_MEASUREMENTS or not _short(text)):
        return None
    body=fragment(text)
    if not body:
        return None
    aggregation=None
    for term in sorted(_AGGREGATIONS,key=len,reverse=True):
        if body.startswith(term+" "):
            aggregation,body=_AGGREGATIONS[term],body[len(term)+1:]
            break
        if body.endswith(" "+term):
            aggregation,body=_AGGREGATIONS[term],body[:-len(term)-1]
            break
    if previous_history is not None and body in _AGGREGATIONS:
        return HistoricalMeasurement(request,_AGGREGATIONS[body],previous_history.window)
    try:
        window=period_window(body,now)
    except (QualityError,ValueError,OverflowError):
        return None
    aggregation=aggregation or (previous_history.aggregation if previous_history else None)
    if aggregation is None:
        return PeriodClarification(window)
    return HistoricalMeasurement(request,aggregation,window)


def is_period_reply(text,now):
    if not _short(text):
        return False
    try:
        body=fragment(text)
        for term in sorted(_AGGREGATIONS,key=len,reverse=True):
            if body.startswith(term+" "):
                body=body[len(term)+1:];break
            if body.endswith(" "+term):
                body=body[:-len(term)-1];break
        period_window(body,now)
        return True
    except (QualityError,ValueError,OverflowError):
        return False


def is_aggregation_reply(text):
    return _short(text) and fragment(text) in _AGGREGATIONS


def aggregation_reply(text,request,window):
    if not _short(text) or request is None or request.measurement not in ROOM_MEASUREMENTS:
        return None
    aggregation=_AGGREGATIONS.get(fragment(text))
    return HistoricalMeasurement(request,aggregation,window) if aggregation else None


@dataclass(frozen=True)
class Clarification:
    measurement: str
    fingerprint: bytes


@dataclass(frozen=True)
class Anchor:
    request: Request
    entity_id: str
    fingerprint: bytes
    history: HistoricalMeasurement | None = None
    period: Window | None = None
    route: str | None = None


class Followups:
    """Bounded ephemeral turn slots; overlapping turns cannot restore old context."""
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.items = {}

    def _clean(self):
        now = self.clock()
        self.items = {k:v for k,v in self.items.items() if v[0] > now}

    def begin(self, key, fingerprint):
        self._clean()
        if not key[0] or not key[1]:
            return None, None
        previous = self.items.pop(key, None)
        anchor = previous[2] if previous else None
        if anchor is not None and anchor.fingerprint != fingerprint:
            anchor = None
        if len(self.items) >= LIMIT:
            self.items.pop(next(iter(self.items)))
        token = object()
        self.items[key] = (self.clock()+TTL, token, None)
        return token, anchor

    def is_current(self, key, token):
        item=self.items.get(key)
        return token is not None and item is not None and item[1] is token and item[0]>self.clock()

    def remember(self, key, token, request, entity_id, fingerprint, *, history=None, period=None, route=None):
        self._clean()
        item = self.items.get(key)
        if (token is None or item is None or item[1] is not token
                or request.device is not None or request.measurement not in ROOM_MEASUREMENTS):
            return
        self.items[key] = (self.clock()+TTL, token, Anchor(request, entity_id, fingerprint, history, period, route))

    def clarify_room(self,key,token,measurement,fingerprint):
        self._clean()
        item=self.items.get(key)
        if token is not None and item is not None and item[1] is token and measurement in ROOM_MEASUREMENTS:
            self.items[key]=(self.clock()+TTL,token,Clarification(measurement,fingerprint))


    def remember_shopping(self,key,token,anchor):
        if self.is_current(key,token):
            self.items[key]=(self.clock()+45,token,anchor)
