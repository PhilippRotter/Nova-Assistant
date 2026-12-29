"""Bounded alias evidence for read requests. Never used to select a write."""
import re

from .semantic_contract import words

_LIGHT_HEAD = {"lampe", "lampen", "leuchte", "leuchten", "licht", "light",
               "spot", "spots", "strahler", "deckenspot", "deckenspots", "deckenstrahler",
               "spotlight", "spotlights", "spotlicht", "spotlichter", "spotbeleuchtung", "deckenbeleuchtung"}
_SPOT = re.compile(r"(?:spotlights?|spotbeleuchtung|spotlicht(?:er)?|deckenbeleuchtung|deckenspots?|deckenstrahler|spots?|strahler)$")
_LAMP = re.compile(r"(?:lampen?|leuchten?|licht|light)$")
_LIGHT_RELATIONS = {("über", "dem"), ("über", "der"), ("am",), ("beim",),
                    ("an", "der"), ("an", "dem"), ("an", "den"), ("bei", "der"), ("bei", "dem"),
                    ("neben", "dem"), ("neben", "der"), ("over", "the")}
_LOCATION_MODIFIERS = {"direkt","unmittelbar","genau","gleich","right"}
_STATUS = re.compile(r"\b(?:macht|doing|tut|läuft|brenn(?:t|en)|status|zustand|arbeitet|spielt|leuchtet|"
                     r"eingeschaltet|in betrieb|pausiert|bereit|aktiv)\b")
_LOCATION_END = {"an", "aus", "ein", "eingeschaltet", "ausgeschaltet", "im", "in", "gerade",
                 "heute", "morgen", "jetzt", "aktuell", "eigentlich", "momentan", "ist", "sind",
                 "leuchtet", "brennt", "läuft", "aktiv", "noch", "auch", "und", "oder", "bitte",
                 "on", "off", "now", "currently", "is", "are", "and", "or", "please"}
_NEGATED_ACTION = re.compile(r"\b(?:schalt\w*|start\w*|stell\w*|stop\w*|switch|turn|start|stop)\b")


def _sound(token):
    """Common transcription alternations, preserving the remaining sounds."""
    token=re.sub(r"^[yj](?=[aeiouäöü])","j",token)
    return re.sub(r"([a-z])\1+",r"\1",re.sub(r"sch|sh","š",token))


def activity_question(text):
    return bool(re.search(r"\b(?:macht|doing|tut|arbeitet)\b",text))


def light_noun(token):
    return token not in {"tageslicht","sonnenlicht"} and bool(_light_head(token))


def named_light_noun(token):
    head=_light_head(token)
    return bool(head and (head[0]=="spot" or head[1]>0))


def _light_head(token):
    spot=_SPOT.search(token)
    if spot:
        return "spot",spot.start()
    lamp=_LAMP.search(token)
    if lamp:
        return "lamp",lamp.start()
    return None


def _relation_start(tokens, start):
    after=start+1
    if after<len(tokens) and tokens[after] in _LOCATION_MODIFIERS:
        after+=1
    return after


def _light_references(tokens, *, adjacent=False):
    for start,token in enumerate(tokens):
        if token not in _LIGHT_HEAD:
            continue
        relations=(*_LIGHT_RELATIONS,()) if adjacent else _LIGHT_RELATIONS
        for relation in relations:
            first=_relation_start(tokens,start) if relation else start+1
            at=first+len(relation)
            if tuple(tokens[first:at])!=relation or at>=len(tokens):
                continue
            end=at
            while end<len(tokens) and tokens[end] not in _LOCATION_END and end-at<=3:
                end+=1
            if end-at not in (1,2,3):
                continue
            name=tokens[at:end]
            if len(name)>1 and name[0]=="s":
                # A transcript may spell out the first syllable of a compound.
                name[0]="es"
            yield start,end,"".join(name),_light_head(token)[0]


def has_light_location(text):
    tokens=words(text)
    return any(tuple(tokens[start:start+len(relation)])==relation
               for i,token in enumerate(tokens) if token in _LIGHT_HEAD
               for start in (_relation_start(tokens,i),)
               for relation in _LIGHT_RELATIONS)


def _designations(parts):
    if not 1<=len(parts)<=3:
        return
    last=_light_head(parts[-1])
    if last:
        family,offset=last
        stem="".join(parts[:-1])+parts[-1][:offset]
        if len(stem)>=4:
            yield family,stem
    first=_light_head(parts[0])
    if first and first[1]==0 and len(parts)>1:
        stem="".join(parts[1:])
        if len(stem)>=4:
            yield first[0],stem


def light_compounds(alias):
    """Canonical read-only variants of an already named fixture."""
    suffixes={"lamp":("lampe","leuchte","licht"),"spot":("spots","deckenspots","strahler")}
    parts=words(alias)
    if len(parts)==1 and len(parts[0])>=4 and not light_noun(parts[0]):
        return tuple(parts[0]+suffix for suffix in ("lampe","leuchte"))
    return tuple(stem+suffix for family,stem in _designations(parts) for suffix in suffixes[family])


def aliases_for_read(text,names,kinds):
    """Return phrase-level evidence and whether a light location was spoken."""
    tokens=words(text)
    relations=tuple(_light_references(tokens,adjacent=True))
    sounding=bool(_STATUS.search(text) and not _NEGATED_ACTION.search(text))
    hits=[]
    for eid,aliases in names.items():
        for alias in aliases:
            parts=words(alias)
            if len(parts)==1 and 4<=len(parts[0])<=32 and sounding:
                name=parts[0]
                sound=_sound(name)
                hits.extend((eid,alias,i,i+1) for i,token in enumerate(tokens)
                            if token!=name and len(token)>=4 and _sound(token)==sound)
            if kinds.get(eid)=="light_status":
                designations=tuple(_designations(parts))
                hits.extend((eid,alias,a,b) for a,b,spoken,requested in relations
                            if any(requested==family and _sound(spoken)==_sound(stem)
                                   for family,stem in designations))
    return hits,has_light_location(text)
