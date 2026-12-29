"""Conservative speech-act boundary. These cues never authorize execution."""
import re

from .language_fragments import frame

_MEDIA_OBJECT = r"(?:wiedergabe|musik|track|titel|stück|lied|player|playback)"
_MEDIA_CHANGE = (
    r"(?:abspiel\w*|weiterspiel\w*|fortsetz(?:e|en)?|überspring(?:e|en)?|pausier(?:e|en)?|"
    r"vorspul\w*|zurückspul\w*|spul(?:e|en)?|anhalten|laufen lassen|wiederholen|überspringen|"
    r"(?:nächst\w*|vorherig\w*)\s+(?:"+_MEDIA_OBJECT+r")|(?:zum|einen) \w+ zurück)"
)
_MEDIA = re.compile(r"\b"+_MEDIA_CHANGE+r"\b")
_MEDIA_NOUN = re.compile(r"\b"+_MEDIA_OBJECT+r"\b")
_IMPERATIVE = re.compile(
    r"^(?:(?:bitte|please|mal)[ ,]+)*"
    r"(?:spiel(?:e|en)?|pausier(?:e|en)?|lass(?:e|en)?|geh(?:e)?|"
    r"setz(?:e)?|mach(?:e)?|spring(?:e)?|bring(?:e)?|unterbrich|halt(?:e)?|"
    r"knips(?:e)?|dreh(?:e)?|schalt(?:e)?)\b"
)
_REQUEST = re.compile(
    r"\b(?:kannst du|könntest du|würdest du|ich (?:möchte|will|hätte)|"
    r"hätte ich|möchte ich|will ich|kann|könnte|soll|sollte|could you|would you|i want)\b"
)
_INFINITIVE = re.compile(
    r"\b(?:(?:an|ein|aus)(?:schalten?|machen?|knipsen?)|aufdrehen|abdrehen|dimmen|starten|stoppen|öffnen|schließen)\b"
)
_POWER_PARTICLE = re.compile(r"\b(?:an|ein|aus)\W*$")
_POWER_STATE_COMPLEMENT = re.compile(
    r"\b(?:(?:soll|sollte|muss|sollten)\b.{1,90}\b(?:an|aus|ein) sein|"
    r"(?:hätte|möchte|will)\b.{1,90}\b(?:an|aus|eingeschaltet|ausgeschaltet)(?: sein| haben)?|"
    r"(?:das|die|den)? ?licht\b.{1,60}\b(?:an|aus)(?: machen)?)\b"
)
_REPORT_FRAME = re.compile(
    r"\b(?:wissen|erfahren|nachsehen|nachschauen|mir (?:bitte )?(?:sagen|zeigen|verraten|mitteilen)|"
    r"(?:sag\w*|zeig\w*|verrat\w*) (?:bitte )?mir|tell me|let me know|to know)\b"
)
_EMBEDDED_ACTION = re.compile(r"\b(?:wie (?:ich|man|wir)|ob (?:ich|wir|man)|how (?:i|we) (?:can|should))\b")
_QUOTED = re.compile(
    r"\b(?:angenommen|hypothetisch|stell dir vor|ich zitiere|als beispiel|"
    r"nur den satz|was (?:hieße|bedeutet|würde passieren)|wenn (?:ich|jemand) sage\w*|"
    r"pretend|imagine|hypothetical|if (?:i|someone) say\w*)\b"
)


def non_executable(text):
    """Recognize quoted, hypothetical or reported instructions."""
    body=frame(text)
    wants_action=bool(_MEDIA.search(body) or _INFINITIVE.search(body) or _IMPERATIVE.match(body))
    if _QUOTED.search(body) and (wants_action or re.search(r"\b(?:schalt\w*|mach\w*|start\w*|stop\w*)\b",body)):
        return True
    return bool(_REPORT_FRAME.search(body) and _EMBEDDED_ACTION.search(body) and wants_action)


def action_form(text):
    """Reserve ambiguous requests with action grammar for the action lane."""
    body=frame(text)
    if non_executable(body):
        return True
    # A genuine reporting frame with state predicates stays a read.
    if _REPORT_FRAME.search(body):
        return False
    directive=bool(_IMPERATIVE.match(body) or _REQUEST.search(body))
    factual=re.match(r"^(?:ist|sind|läuft|spielt|was|wie|welch\w*|is|are|what|how)\b",body)
    media=bool(_MEDIA.search(body) and (directive or _MEDIA_NOUN.search(body) and not factual))
    if (media or re.match(r"^(?:bitte )?(?:spiel(?:e)?|pausier(?:e)?|überspring(?:e)?|spul(?:e|en)?)\b",body)
            or directive and (_INFINITIVE.search(body) or _POWER_STATE_COMPLEMENT.search(body))
            or _IMPERATIVE.match(body) and _POWER_PARTICLE.search(body)):
        return True
    # A noun phrase followed by a directive infinitive is not a state query.
    return bool(_INFINITIVE.search(body) and not re.match(r"^(?:ist|sind|was|wie|welch\w*|is|are|what|how)\b",body))
