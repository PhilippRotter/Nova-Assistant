"""Bounded alias evidence for read requests. Never used to select a write."""
import re

from .semantic_contract import words

_LIGHT_HEAD = {"lampe", "leuchte", "licht", "light"}
_LIGHT_RELATIONS = {("über", "dem"), ("über", "der"), ("am",), ("beim",),
                    ("an", "der"), ("over", "the")}
_LIGHT_SUFFIX = re.compile(r"(?:lampe|leuchte|licht|light)$")
_STATUS = re.compile(r"\b(?:macht|doing|tut|läuft|brennt|status|zustand|arbeitet|spielt|leuchtet|"
                     r"eingeschaltet|in betrieb|pausiert|bereit|aktiv)\b")
_NEGATED_ACTION = re.compile(r"\b(?:schalt\w*|start\w*|stell\w*|stop\w*|switch|turn|start|stop)\b")


def _sound(token):
    """Common transcription alternations, preserving the remaining sounds."""
    token=re.sub(r"^[yj](?=[aeiouäöü])","j",token)
    return re.sub(r"([a-z])\1+",r"\1",re.sub(r"sch|sh","š",token))


def activity_question(text):
    return bool(re.search(r"\b(?:macht|doing|tut|arbeitet)\b",text))


def light_noun(token):
    return bool(_LIGHT_SUFFIX.search(token) and token not in {"tageslicht","sonnenlicht"})


def _light_references(tokens, *, adjacent=False):
    for start,token in enumerate(tokens):
        if token not in _LIGHT_HEAD:
            continue
        relations=(*_LIGHT_RELATIONS,()) if adjacent else _LIGHT_RELATIONS
        for relation in relations:
            at=start+1+len(relation)
            if tuple(tokens[start+1:at])!=relation or at>=len(tokens):
                continue
            yield start,at+1,tokens[at]
            if at+1<len(tokens):
                first="es" if tokens[at]=="s" else tokens[at]
                # The transcript can split a compound or spell out a letter.
                yield start,at+2,first+tokens[at+1]


def has_light_location(text):
    return next(_light_references(words(text)),None) is not None


def aliases_for_read(text,names,kinds):
    """Return phrase-level evidence and whether a light location was spoken."""
    tokens=words(text)
    explicit=tuple(_light_references(tokens))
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
            if kinds.get(eid)=="light_status" and 1<=len(parts)<=3:
                compact="".join(parts)
                stem=_LIGHT_SUFFIX.sub("",compact)
                if 4<=len(stem)<len(compact):
                    hits.extend((eid,alias,a,b) for a,b,spoken in relations if _sound(spoken)==_sound(stem))
    return hits,bool(explicit)
