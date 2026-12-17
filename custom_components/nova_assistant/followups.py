"""Short-lived, single-session context for deterministic READ follow-ups only.

No raw transcript, readings, service names, model output or persistent storage.
Every follow-up still goes through the normal registry and authorization gates.
"""
from dataclasses import dataclass
import re
import time
import unicodedata

from .dynamic_query import Request, _selector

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
    return isinstance(text, str) and bool(re.match(r"^\s*(?:und|and)\b", text.casefold()))


def resolve_followup(text, previous):
    """Only explicit ellipses; never inherit a device or infer a control."""
    if (previous is None or previous.device is not None
            or previous.measurement not in ROOM_MEASUREMENTS
            or not isinstance(text, str) or len(text) > 160
            or not all(c.isprintable() for c in text)):
        return None
    phrase = normalize(text)
    m = re.fullmatch(r"(?:und|and) (?:(?:die|der|the) )?(.+)", phrase)
    if m and m[1] in _MEASUREMENTS:
        return Request(_MEASUREMENTS[m[1]], previous.area, floor=previous.floor)
    m = re.fullmatch(r"(?:und|and) (?:im|in der|in dem|in the|in|bei) (.+)", phrase)
    if m:
        return Request(previous.measurement, _selector(m[1]))
    return None


@dataclass(frozen=True)
class Anchor:
    request: Request
    entity_id: str
    fingerprint: bytes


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

    def remember(self, key, token, request, entity_id, fingerprint):
        self._clean()
        item = self.items.get(key)
        if (token is None or item is None or item[1] is not token
                or request.device is not None or request.measurement not in ROOM_MEASUREMENTS):
            return
        self.items[key] = (self.clock()+TTL, token, Anchor(request, entity_id, fingerprint))
