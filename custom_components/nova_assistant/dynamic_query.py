"""Small, deterministic current-measurement grammar; no model-supplied IDs."""
from dataclasses import dataclass
import re
import unicodedata

from .approvals import ApprovalError, Profile, resolve_read

MEASUREMENTS = {
    "temperature": ("temperatur", "raumtemperatur", "temperature", "room temperature"),
    "humidity": ("luftfeuchtigkeit", "feuchtigkeit", "humidity"),
    "pressure": ("luftdruck", "atmosphärischer druck", "air pressure", "atmospheric pressure"),
    "technical_pressure": ("technischer druck", "heizungsdruck", "wasserdruck", "technical pressure", "heating pressure"),
    "battery": ("batteriestand", "batterieladestand", "battery level"),
}
UNITS = {
    "temperature": frozenset({"°C", "°F", "K"}),
    "humidity": frozenset({"%"}),
    "pressure": frozenset({"hPa", "Pa", "kPa", "mbar", "bar", "inHg", "mmHg"}),
    "technical_pressure": frozenset({"hPa", "Pa", "kPa", "mbar", "bar", "psi", "MPa"}),
    "battery": frozenset({"%"}),
}
LABELS = {
    "temperature": ("Temperatur", "Temperature"),
    "humidity": ("Luftfeuchtigkeit", "Humidity"),
    "pressure": ("Luftdruck", "Air pressure"),
    "technical_pressure": ("Technischer Druck", "Technical pressure"),
    "battery": ("Batteriestand", "Battery level"),
}
OUTDOOR_AREAS = frozenset({"draußen","draussen","außen","aussen","outside","outdoor","outdoors"})
DEVICE_CLASSES = {"temperature":"temperature", "humidity":"humidity",
                  "atmospheric_pressure":"pressure", "pressure":"technical_pressure", "battery":"battery"}


def measurement_kind(device_class):
    return DEVICE_CLASSES.get(device_class)


def registered_measurement_kind(row,state):
    live=state.attributes.get("device_class") if state is not None else None
    return measurement_kind(live or getattr(row,"device_class",None) or getattr(row,"original_device_class",None))


_WORDS = "|".join(sorted((re.escape(v) for a in MEASUREMENTS.values() for v in a),
                         key=len, reverse=True))
_KIND = {alias: key for key, aliases in MEASUREMENTS.items() for alias in aliases}
_PATTERNS = (
    (re.compile(r"(?:wie (?:warm|kalt) ist es|(?:warm|kalt)(?: ist es)?|ist es (?:warm|kalt)) (?:(?:gerade|aktuell|momentan|jetzt) )?((?:im|in der|in dem|in|bei|vom|von|des) .+)"), "temperature"),
    (re.compile(r"(?:wie )?feucht ist es (?:(?:gerade|aktuell|momentan|jetzt) )?((?:im|in der|in dem|in|bei) .+)"), "humidity"),
    (re.compile(r"wie viele grad (?:haben wir|sind es|hat es) ((?:im|in der|in dem|in) .+)"), "temperature"),
    (re.compile(r"how (?:warm|cold) is it (?:right now )?(in (?:the )?.+)"), "temperature"),
    (re.compile(r"(?:wie (?:hoch )?ist|was ist) (?:(?:aktuell|gerade) )?(?:die|der) (?:aktuelle[rn]? )?("+_WORDS+r") (.+)"), None),
    (re.compile(r"(?:kannst|könntest) du mir (?:bitte )?(?:die|den) ("+_WORDS+r") (.+?) (?:nennen|sagen)"), None),
    (re.compile(r"(?:what is the|what's the) ("+_WORDS+r") (.+)"), None),
)
# No statements, compound requests, raw IDs or arbitrary model-produced selectors.
_OUTDOOR_TEMPERATURE = re.compile(
    r"(?:wie (?:warm|kalt) ist es|(?:warm|kalt) ist es|"
    r"wie viele grad (?:haben wir|sind es|hat es)|(?:die )?temperatur|"
    r"how (?:warm|cold) is it|what is the temperature) "
    r"(?:(?:gerade|aktuell|jetzt|right now) )?(?:"+"|".join(sorted(OUTDOOR_AREAS))+r")"
)
_SELECTOR = re.compile(r"[\w äöüß\-()]+", re.UNICODE)


@dataclass(frozen=True)
class Request:
    measurement: str
    area: str
    device: str | None = None
    floor: str | None = None


def _selector(value):
    value = value.strip()
    if (not value or len(value) > 120 or not _SELECTOR.fullmatch(value)
            or re.search(r"\b(?:und|and|dann|then|gestern|yesterday|morgen|tomorrow|letzte[nr]?|last|durchschnitt|average|nicht|not)\b", value)):
        raise ApprovalError("Invalid measurement selector")
    return value


def parse_request(text):
    """Recognize only full, explicit current-reading questions.

    None means this grammar does not apply; a recognized but invalid query
    raises rather than falling through to an unrelated legacy intent.
    """
    if not isinstance(text, str) or len(text) > 350:
        return None
    text = " ".join(unicodedata.normalize("NFC", text).casefold().strip().split())
    text = text.removesuffix("?").removesuffix(".").strip()
    if _OUTDOOR_TEMPERATURE.fullmatch(text):
        return Request("temperature","außen")
    for pattern, fixed in _PATTERNS:
        match = pattern.fullmatch(text)
        if not match:
            continue
        if fixed:
            kind, rest = fixed, match[1]
        else:
            kind, rest = _KIND[match[1]], match[2]
            rest = re.sub(r"^(?:gerade|aktuell|currently|right now) ", "", rest)
        floor = None
        parts = re.split(r" (?:auf der etage|auf etage|on floor) ", rest)
        if len(parts) > 2:
            raise ApprovalError("Invalid measurement selector")
        rest = parts[0]
        if len(parts) == 2:
            floor = _selector(parts[1])
        device = None
        m = re.fullmatch(r"(?:vom|von|des|of) (.+?) (?:im|in der|in dem|in the|in) (.+)", rest)
        if m:
            device, rest = _selector(m[1]), m[2]
        else:
            m = re.fullmatch(r"(?:im|in der|in dem|in the|in|bei) (.+)", rest)
            if not m:
                return None
            rest = m[1]
        return Request(kind, _selector(rest), device, floor)
    return None


def resolve_request(catalog, profiles, request):
    if request.measurement=="technical_pressure" and request.device is None:
        raise ApprovalError("Specify the technical pressure device")
    return resolve_read(catalog, profiles, area=request.area, floor=request.floor,
                        device=request.device, measurement=request.measurement)
