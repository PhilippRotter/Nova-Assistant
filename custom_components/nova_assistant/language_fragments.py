"""Domain-neutral utterance framing, never an entity/operation resolver.

Only remove conversational boundary words. Preserve negation, numbers,
device names and all substantive words for the domain's evidence checks.
"""
import re
import unicodedata

_EDGE = re.compile(r"^(?:und|and|jetzt|now|bitte|please|dann|then)(?=\s|,|$)[ ,]*")
_TAIL = re.compile(r"(?:[ ,]+)(?:bitte|please|jetzt|now)$")
_CONNECTOR = re.compile(r"^(?:und|and)(?:\s|,|$)")


def frame(text):
    if not isinstance(text,str) or not 1<=len(text)<=350 or not all(c.isprintable() for c in text):
        return ""
    return " ".join(unicodedata.normalize("NFC",text).casefold().split()).rstrip(".?!").strip()


def fragment(text):
    """Return bounded discourse-free text; original input remains authoritative."""
    body=frame(text)
    for _ in range(4):
        new=_EDGE.sub("",body,count=1)
        if new==body:
            break
        body=new
    for _ in range(2):
        body=_TAIL.sub("",body,count=1)
    return body.strip()


def joined(text):
    return bool(_CONNECTOR.match(frame(text)))


def measurement_fragment(text):
    """Recognize a topical continuation frame, not the measurement itself."""
    body=fragment(text)
    match=re.fullmatch(r"(?:wie sieht es mit|was ist mit|wie steht es um|what about|how about) (.+?)(?: aus)?",body)
    if match:
        body=match[1]
    body=re.sub(r"^(?:die|der|das|den|dem|the) ","",body,count=1)
    body=re.sub(r"^(?:messwert|wert|messung|reading|value) (?:für|von|zu|zur|zum|of|for) ", "", body, count=1)
    return re.sub(r"^(?:die|der|das|den|dem|the) ","",body,count=1)
