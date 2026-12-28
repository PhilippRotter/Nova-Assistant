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

CUES = {
    "temperature": ("temperatur", "raumtemperatur", "warm", "kalt", "temperature", "warmth", "cold", "grad", "degrees"),
    "humidity": ("luftfeuchtigkeit", "feuchtigkeit", "feucht", "humidity", "humid"),
    "pressure": ("luftdruck", "atmosphärischer druck", "air pressure", "atmospheric pressure"),
    "technical_pressure": ("technischer druck", "heizungsdruck", "wasserdruck", "technical pressure", "heating pressure"),
    "battery": ("batteriestand", "batterieladestand", "batterie", "battery level", "battery"),
}
FILLERS = frozenset("wie was welche welcher welchen ist sind es die der das den dem im in auf etage vom von des am an zu hat haben hoch niedrig viel viele gerade aktuell momentan jetzt bitte sag sage mir verrate nenne zeige kannst du mir sagen sieht aus mit steht um er sie wir how what which is are it the a of in on floor at does have now currently right please tell me show can you say look like könntest würdest magst mal kurz einmal freundlicherweise eigentlich denn wohl nochmal erneut kurz einmal gerne gern ich möchte würde wissen beträgt betragen mich i want would like know zeigen verraten nennen sagen sagen könntest du you would could please kindly just briefly tell".split())
QUESTION = re.compile(r"^(?:(?:bitte|please) )?(?:ich (?:möchte|würde) (?:gerne? |gern )?wissen|i (?:want|would like) to know|wie|was|welche[nr]?|ist|hat|sag(?:e)?|nenne|verrate|zeig(?:e)?|kannst du|könntest du|würdest du|magst du|how|what|which|is|does|tell|show|can you|could you|would you)\b")


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def occurrences(text, label):
    return tuple(m.span() for m in re.finditer(r"(?<!\w)"+re.escape(label)+r"(?!\w)",text))


def maximal_hits(text, aliases):
    hits = [(a,b,label) for label in aliases for a,b in occurrences(text,label)]
    return [h for h in hits if not any(k[0]<=h[0] and k[1]>=h[1] and k[:2]!=h[:2] for k in hits)]


_SETPOINT_READ = re.compile(
    r"\b(?:solltemperatur|sollwert|zieltemperatur|target temperature|setpoint)\b"
    r"|\bauf wie viel(?: grad)?\b.{0,90}\b(?:eingestellt|gesetzt)\b"
)


def is_setpoint_read(text):
    return bool(_SETPOINT_READ.search(text.casefold()))


def measurement_cues(text):
    """Collect explicit measurement vocabulary; ambiguous measures stay ambiguous."""
    return {kind for kind,cues in CUES.items() if any(occurrences(text,cue) for cue in cues)}


def candidate(text, profiles):
    """Return one grounded request or None. Recognized ambiguous scopes fail."""
    if not isinstance(text,str) or not 1<=len(text)<=350 or not all(c.isprintable() for c in text):
        return None
    t=fragment(text)
    if not QUESTION.match(t) or looks_like_read_command(t):
        return None
    t=re.sub(r",\s*", " ", t)
    if not re.fullmatch(r"[\w äöüß\-()/'’]+",t):
        return None
    kinds=measurement_cues(t)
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
    if not hits:
        return None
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
    device_hits=[h for h in device_hits if h[2] not in CUES[kind]]
    if len(device_hits)>1:
        raise ApprovalError("Ambiguous device")
    device=None
    if device_hits:
        a,b,device=device_hits[0]
        rest=rest[:a]+" "*(b-a)+rest[b:]
    for cue in sorted(CUES[kind],key=len,reverse=True):
        rest=re.sub(r"(?<!\w)"+re.escape(cue)+r"(?!\w)"," ",rest)
    if set(rest.split())-FILLERS:
        raise ApprovalError("Unsupported measurement modifiers")
    return Request(kind,area,device,floor)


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
