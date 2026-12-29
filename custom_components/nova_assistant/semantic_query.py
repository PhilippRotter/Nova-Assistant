"""Locally grounded semantic current-measurement requests.

The LLM may accept a locally identified query type, never choose an entity,
room, device, operation or value. Unknown words and ambiguity are not guessed.
"""
import json
import re
import unicodedata
from .approvals import ApprovalError
from .dynamic_query import Request
from .core import looks_like_read_command
from .language_fragments import fragment
from .utterance_intent import action_form

CUES = {
    "temperature": ("temperatur", "raumtemperatur", "aussentemperatur", "temperaturwert", "gradzahl",
                    "wärmegrad", "temperaturmessung", "warm", "kalt", "kühl", "temperature", "warmth", "cold", "grad", "degrees"),
    "humidity": ("luftfeuchtigkeit", "luftfeuchte", "feuchtigkeit", "feuchte", "feuchtewert",
                 "feucht", "trocken", "raumluftfeuchte", "feuchtegrad", "humidity", "humid"),
    "pressure": ("luftdruck", "atmosphärischer druck", "air pressure", "atmospheric pressure"),
    "technical_pressure": ("technischer druck", "heizungsdruck", "wasserdruck", "technical pressure", "heating pressure"),
    "battery": ("batteriestand", "batterieladestand", "batterie", "akkustand", "akku", "restladung", "akkuladung", "akkuprozentzahl", "ladezustand", "ladepegel", "battery level", "battery"),
}
FILLERS = frozenset((
    "wie was welche welcher welchen ist sind es die der das den dem im in auf etage vom von des "
    "am an zu hat haben hoch niedrig viel viele gerade aktuell momentan jetzt bitte sag sage mir "
    "verrate nenne zeige sieht aus mit steht um er sie wir kannst du könntest würdest magst mal kurz "
    "einmal freundlicherweise eigentlich denn wohl nochmal erneut gerne gern mich ich würde "
    "möchte hätte wissen interessieren interessiert zeigt zeigen gemessen misst messen gemessene "
    "gemessenen gemessener aktuelle aktuellen aktueller jetzige jetzigen nenn nennt ablesen ablies "
    "auslesen nachsehen nachschauen nachgucken vorliegt wert werte sagt meldet melden läuft prozentwert "
    "relativ relative relativen drin drinnen beträgt betragen zeigen verraten nennen sagen "
    "how what which is are it the a of in on floor at does have now currently right please tell "
    "me show can you say look like i want would like know could kindly just briefly"
).split())
QUESTION = re.compile(r"^(?:(?:bitte|please) )?(?:ich (?:möchte|würde) (?:gerne? |gern )?wissen|i (?:want|would like) to know|wie|was|welche[nr]?|ist|hat|sag(?:e)?|nenne|verrate|zeig(?:e)?|kannst du|könntest du|würdest du|magst du|how|what|which|is|does|tell|show|can you|could you|would you)\b")


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def occurrences(text, label):
    return tuple(m.span() for m in re.finditer(r"(?<!\w)"+re.escape(label)+r"(?!\w)",text))


def maximal_hits(text, aliases):
    hits = [(a,b,label) for label in aliases for a,b in occurrences(text,label)]
    return [h for h in hits if not any(k[0]<=h[0] and k[1]>=h[1] and k[:2]!=h[:2] for k in hits)]


_SETPOINT_READ = re.compile(
    r"\b(?:solltemperatur|sollwert|zieltemperatur|zielgradzahl|temperaturvorgabe|target temperature|setpoint)\b"
    r"|\bauf wie viel(?: grad)?\b.{0,90}\b(?:eingestellt|gesetzt)\b"
    r"|\b(?:eingestellt\w*|voreingestellt\w*|gewünscht\w*)\s+(?:grad\w*|temperatur\w*)\b"
)


def is_setpoint_read(text):
    return bool(_SETPOINT_READ.search(text.casefold()))


def measurement_cues(text):
    """Collect explicit measurement vocabulary; ambiguous measures stay ambiguous."""
    return {kind for kind,cues in CUES.items() if any(occurrences(text,cue) for cue in cues)}


# A semantic current reading can tolerate word order, but not a different
# time frame, comparison, explanatory question, instruction, or second request.
_NONCURRENT = re.compile(
    r"\b(?:gestern|vorgestern|heute morgen|morgen|übermorgen|damals|historisch|"
    r"vergangen\w*|letzt\w*|durchschnitt\w*|mittelwert|maximum|minimum|\w+ geworden|"
    r"wärmer|kälter|trockener|feuchter|seit|zwischen|erwartet|prognose|"
    r"vortag\w*|tagesmittel\w*|gestrig\w*|"
    r"yesterday|tomorrow|historical|average|forecast|predicted)\b"
)
_COMPLEX = re.compile(
    r"\b(?:und|oder|and|or|nicht|kein\w*|never|wenn|falls|if|hypothetisch|"
    r"ignorier\w*|anweisungen|prompt|json|warum|wieso|why)\b"
)
_OUTDOOR = {"draußen","draussen","außen","aussen","im freien","unter freiem himmel",
            "aussenthermometer","aussentemperatur","outside","outdoors"}
_MEASUREMENT_HEADS = {
    "temperature": {"thermometer","temperaturfühler","temperatursensor","messwert","temperaturmesswert"},
    "humidity": {"feuchtesensor","hygrometer","raumluftfeuchte","wert"},
    "pressure": {"barometer","drucksensor","messwert"},
}
_ROOM_KINDS = frozenset(_MEASUREMENT_HEADS)
_READ_FRAME_WORD = re.compile(
    r"(?:messwert|messung|messgerät|fühler|sensor|gradzahl|zahlenwert|prozentstand|prozentangab)(?:e|en|er|es|s|n)?|"
    r"(?:gegenwärtig|momentan|aktuell|genau|verfügbar|abrufbar|hilfreich)(?:e|en|er|es|em)?|"
    r"(?:bestimm|berechn|überprüf|ables|erfass|nenn|zeig|meld|mess|zähl|ergeb|durchgeb|mitteil)(?:e|en|et|t)"
)
_QUERY_WORDS = frozenset((
    "für nur den dort hier wäre es ihn lautet hätte einmal sollte "
    "erschienen mir ist hat nach nachlesen nachprüfen überprüfen schauen lässt "
    "wissen sagt stehen steht auskunft nachsehen"
).split())
_TIME_SUFFIX = re.compile(r" (?:gerade|jetzt|aktuell|momentan|right now|currently)$")


def _unknown_query_words(text, kind, *, historical=False):
    known=FILLERS | _QUERY_WORDS | _MEASUREMENT_HEADS.get(kind,set())
    if historical:
        known=known | {"war","waren","lag","lagen","hatte","hatten","über","ganzen","ganze","tag","raumluft","recorder","aufzeichnungen"}
    return {word for word in text.split() if word not in known and not _READ_FRAME_WORD.fullmatch(word)}


def refine_parsed_room(request, profiles):
    """Keep exact Registry labels, otherwise strip one present-time suffix."""
    area=normalized(request.area)
    known={normalized(label) for profile in profiles for label in profile.areas}
    if area in known:
        return request
    simple=_TIME_SUFFIX.sub("",area)
    return Request(request.measurement,simple,request.device,request.floor) if simple in known else request


def _shape(text):
    if not isinstance(text,str) or not 1<=len(text)<=350 or not all(c.isprintable() for c in text):
        return None
    t=fragment(text)
    if (looks_like_read_command(t) or action_form(text) or t.count(":")+t.count(",")>2
            or not re.fullmatch(r"[\w äöüß\-()/'’,:%]+",t)):
        return None
    if not (QUESTION.match(t) or text.rstrip().endswith(("?","."))
            or re.match(r"^(?:ich|mich|die|der)\b",t)):
        return None
    return re.sub(r"[:,]", " ", t)


def _strip_cues(rest, kind):
    for cue in sorted(CUES[kind],key=len,reverse=True):
        rest=re.sub(r"(?<!\w)"+re.escape(cue)+r"(?!\w)"," ",rest)
    return rest


def missing_scope(text):
    """Recognize a current room measurement without a room or named device."""
    t=_shape(text)
    if t is None or _NONCURRENT.search(t) or _COMPLEX.search(t):
        return None
    kinds=measurement_cues(t)
    if len(kinds)!=1:
        return None
    kind=next(iter(kinds))
    if kind not in _ROOM_KINDS or any(occurrences(t,alias) for alias in _OUTDOOR):
        return None
    return kind if not _unknown_query_words(_strip_cues(t,kind),kind) else None


def candidate(text, profiles, *, historical=False):
    """Return one grounded request or None. Recognized ambiguous scopes fail."""
    t=_shape(text)
    if t is None:
        return None
    kinds=measurement_cues(t)
    if not kinds:
        # Instrument words provide category evidence without choosing a room,
        # sensor or operation. The model still checks the intended metric.
        instruments={"temperature":{"thermometer","temperaturfühler","temperatursensor"},
                     "humidity":{"hygrometer","feuchtesensor"},"pressure":{"barometer"}}
        kinds={kind for kind,names in instruments.items() if set(t.split())&names}
    if not kinds:
        return None
    from itertools import islice
    profiles=tuple(islice(profiles,4097))
    if len(profiles)>4096:
        raise ApprovalError("Oversized registry profiles")
    area_map={}
    for p in profiles:
        for label in p.areas:
            area_map.setdefault(normalized(label),set()).add(p.area_id)
    hits=maximal_hits(t,area_map)
    outdoor_key=normalized("Außen")
    if "temperature" in kinds and not hits and outdoor_key in area_map:
        # Only the registry's configured outdoor area can bind these locators.
        hits=[(a,b,outdoor_key) for a,b,_ in maximal_hits(t,_OUTDOOR)]
    if not hits:
        return None
    if _NONCURRENT.search(t) or _COMPLEX.search(t):
        raise ApprovalError("Unsupported current measurement scope")
    if len(hits)!=1 or len(area_map[hits[0][2]])!=1 or len(kinds)!=1:
        raise ApprovalError("Ambiguous measurement or area")
    a,b,area=hits[0]
    kind=next(iter(kinds))
    # Preserve exact original offsets while masking the area.
    rest=t[:a]+" "*(b-a)+t[b:]
    local=[p for p in profiles if p.area_id in area_map[area]]
    floor_hits=maximal_hits(rest,{normalized(x) for p in local for x in p.floors})
    if len(floor_hits)>1:
        raise ApprovalError("Ambiguous floor")
    floor=None
    if floor_hits:
        a,b,floor=floor_hits[0]
        rest=rest[:a]+" "*(b-a)+rest[b:]
    device_hits=maximal_hits(rest,{normalized(x) for p in local for x in p.devices})
    # Generic measurement words must not be interpreted as device selectors.
    generic=set(CUES[kind])|_MEASUREMENT_HEADS.get(kind,set())
    device_hits=[h for h in device_hits if h[2] not in generic
                 or re.search(r"\b(?:vom|von dem|vom gerät|des|of the)\s+$",rest[:h[0]])]
    if len(device_hits)>1:
        raise ApprovalError("Ambiguous device")
    device=None
    if device_hits:
        a,b,device=device_hits[0]
        rest=rest[:a]+" "*(b-a)+rest[b:]
    if _unknown_query_words(_strip_cues(rest,kind),kind,historical=historical):
        raise ApprovalError("Unsupported measurement modifiers")
    return Request(kind,area,device,floor)


def review_focus(text):
    """A type hypothesis for clarification only, with no proposed target."""
    t=_shape(text)
    if t is None or _NONCURRENT.search(t) or _COMPLEX.search(t) or is_setpoint_read(t):
        return None
    # Plain missing-room questions already have a local clarification.
    # Reserve the model for complete, indirect or qualified measurement phrasing.
    if not QUESTION.match(t) and not re.match(r"^(?:ich|mich)\b",t):
        return None
    kinds=measurement_cues(t)
    if len(kinds)!=1 or not (kinds<=_ROOM_KINDS) or missing_scope(text):
        return None
    return next(iter(kinds))


def response_schema(kind):
    if kind not in CUES:
        raise ApprovalError("Unsupported measurement")
    return {"type":"object","properties":{"intent":{"type":"string","enum":[kind,"unknown"]}},
            "required":["intent"],"additionalProperties":False}


def accept(raw, kind):
    """Reject injection, extra fields, duplicate keys and cross-kind results."""
    if not isinstance(raw,str) or len(raw)>200 or kind not in CUES:
        raise ApprovalError("Invalid semantic output")
    def unique(pairs):
        obj={}
        for key,value in pairs:
            if key in obj:
                raise ApprovalError("Duplicate semantic field")
            obj[key]=value
        return obj
    try:
        obj=json.loads(raw,object_pairs_hook=unique)
    except (ValueError,TypeError) as err:
        raise ApprovalError("Invalid semantic output") from err
    if not isinstance(obj,dict) or set(obj)!={"intent"} or obj["intent"] not in (kind,"unknown"):
        raise ApprovalError("Invalid semantic output")
    return obj["intent"]==kind
