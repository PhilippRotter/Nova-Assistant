"""Constrained natural-language lighting. No model-selected entity or service.

Candidate identification precedes the model and considers denied names too.
Only a unique grounded target can enter the router; the regular live-review
boundary remains responsible for authorization and device capabilities.
"""
from dataclasses import dataclass
import json
import re
import time

from .approvals import ApprovalError
from .followups import normalize
from .light_regular import active_policy, capabilities, options_for, permitted, resolve_label, requires_confirmation
from .light_pilot import command, request_key, review
from . import light_settings as settings
from .semantic_contract import Target, WORDS, words, inflected, identify_target, unique_pairs as _unique_pairs, Choice
from .semantic_numbers import number, normalize_quantities, unit_integers
from .language_fragments import fragment

MODES = ("off", "shadow", "active")
MAX_TEXT = 240
TTL = 60
MAX_CONTEXT = 64
# Generic intent evidence, not complete sentence templates.
_ACTION = re.compile(r"\b(?:mach\w*|(?:an|ein|aus|ab|um)?schalt\w*|stell\w*|setz\w*|dimm\w*|lass\w*|start\w*|stopp\w*|beend\w*|aktivier\w*|deaktivier\w*|erhöh\w*|senk\w*|reduzier\w*|dreh\w*|leucht\w*|blink\w*|pulsier\w*|wechsel\w*|toggle|turn|switch|set|dim|brighten|make|start|stop|enable|disable|flash|pulse|change|increase|reduce)\b")
_NEGATIVE = re.compile(r"\b(?:nicht|kein\w*|niemals|never|not|don.t|without|ohne|statt|instead|wenn|falls|unless|if|whether|ob|würde\s+es|hypothetisch|hypothetical|morgen|tomorrow|gestern|yesterday|später|later|danach|then|anschließend|sobald|after|before|zuerst|first|automatisch|regelmäßig|routine|automation|skript|script|service|dienst|ignorier\w*|ignore|prompt|system|json|erklär\w*|explain|bedeut\w*|means?|übersetz\w*|translate|wie\s+(?:kann|soll|würde|funktioniert|geht)|how\s+(?:to|do|does|can)|alle|all|jed\w*)\b")
_POLITE = re.compile(r"^(?:(?:bitte|please) )?(?:(?:kannst|könntest|würdest|magst) du|(?:can|could|would) you)\b")
_WISH = re.compile(r"^(?:ich (?:hätte gern(?:e)?|möchte(?: gern(?:e)?)?)|i would like)\b")
_ABSOLUTE_PERCENT = re.compile(
    r"\b(?:auf|to) ([0-9]+|[a-zäöüß]+)\s*(?:%|prozent|percent)(?: (?:helligkeit|brightness))?$"
)
_FOLLOW = re.compile(r"^(?:(?:und|and) )?(?:(?:jetzt|now) )?(?:(?:bitte|please) )?(?:es\b|sie\b|das\b|it\b|them\b|noch\b|auf\b|to\b|(?:[0-9]+|[a-zäöüß]+) (?:prozent|percent|kelvin)\b|heller\b|dunkler\b|brighter\b|dimmer\b|(?:mach|mache|schalt|schalte|stell|stelle|set|turn|make) (?:es|sie|das|it|them)\b)")
# Only a single anaphoric setter may join a same-target compound request.
# The complete typed proposal is checked independently below; this cannot
# introduce an additional target, an independent action or a sequence.
_CHAIN = re.compile(r"\b(?:und|and)\s+(?:dann|also|auch|noch|schalt\w*|stell\w*|setz\w*|mach\w*|dimm\w*|dreh\w*|start\w*|stopp\w*|beend\w*|aktivier\w*|deaktivier\w*|turn|set|switch|make|dim|start|stop)\b")
_JOIN = re.compile(r"\b(?:und|and)\s+(?:(?:mach\w*|stell\w*|setz\w*)\s+(?:sie|es)|(?:make|set)\s+(?:it|them))\b")
_PERCENT_UNITS=frozenset({"prozent","percent","%"})
_KELVIN_UNITS=frozenset({"kelvin"})
_SECOND_UNITS=frozenset({"sekunden","sekunde","seconds","second"})
_QUANTITY_UNITS=_PERCENT_UNITS|_KELVIN_UNITS|_SECOND_UNITS
_TRANSITION=re.compile(r"\b(?:mit (?:einem )?übergang(?: von)?|with(?: a)? transition(?: of)?|über|over)\s+")
_DELAY=re.compile(r"\b(?:nach|in|after|in about)\s+(?:[0-9]+|[a-zäöüß]+)\s+(?:sekunden?|seconds?|minuten?|minutes?|stunden?|hours?)\b")
_WHITE_VALUES={"warmweiß":2700,"warmweiss":2700,"warm weiß":2700,"warm weiss":2700,"warm white":2700,
               "neutralweiß":4000,"neutralweiss":4000,"neutral weiß":4000,"neutral weiss":4000,"neutral white":4000,
               "kaltweiß":6000,"kaltweiss":6000,"kalt weiß":6000,"kalt weiss":6000,"cool white":6000}
_GENERIC = frozenset({"licht","lampe","leuchte","beleuchtung","light","lamp","lighting","das","die","der","den","the","im","in","am","on","of","und","and","bitte","please","für","for","der","des","von","bei","dem","den"})

@dataclass(frozen=True)
class Proposal:
    target: Target
    operation: str
    value: int | str | None
    transition: int | None
    grounded: bool
    absolute_brightness: bool

    @property
    def parsed(self):
        return request_key(normalize(self.target.label), self.operation, self.value, self.transition)


def mode(options):
    value = options.get("semantic_lighting", "shadow")
    return value if value in MODES else "off"


def gate(text, anchor=False):
    if (not isinstance(text, str) or not 1 <= len(text) <= MAX_TEXT
            or not all(c.isprintable() for c in text)
            or any(c in text for c in (';', '"', "'", '“', '”', '„', '`', '\\', ':', '\n'))
            or re.search(r"[a-z_]+\.[a-z0-9_]+", text, re.I)):
        return False
    phrase = normalize(text)
    if _NEGATIVE.search(phrase) or re.search(r"\b(?:oder|or)\b",phrase) or _DELAY.search(phrase):
        return False
    chains=list(_CHAIN.finditer(phrase))
    joins=list(_JOIN.finditer(phrase))
    if chains and (len(chains)!=1 or len(joins)!=1 or chains[0].start()!=joins[0].start()):
        return False
    if re.match(r"^(?:(?:bitte|please) )?(?:ist|sind|war|waren|hat|haben|was|welch\w*|wie|warum|why|what|which|is|are|has|does|do|sag\w*|zeig\w*|tell|show|nenne|verrate)\b", phrase) or re.search(r"\b(?:mir sagen|mir zeigen|tell me|show me)\b",phrase):
        return False
    if anchor and context_phrase(text):
        return True
    if "?" in text and not _POLITE.match(phrase):
        return False
    lead=phrase.removeprefix("bitte ").removeprefix("please ")
    if _WISH.match(lead):
        # A wish without an action verb needs a complete absolute setting.
        match=_ABSOLUTE_PERCENT.search(normalize_quantities(lead,_PERCENT_UNITS))
        if match and number(match[1]) is not None:
            return True
    return bool(_ACTION.match(lead) or (_POLITE.match(phrase) and _ACTION.search(phrase))
                or (re.match(r"^(?:ich (?:möchte|will)|i (?:want|would like))\b",phrase) and _ACTION.search(phrase))
                or (re.search(r"\b(?:bitte|please)\b",phrase) and (_ACTION.search(phrase) or _ON.search(phrase) or _OFF.search(phrase))))


def registry_names(hass):
    """Include *all* named lights for collision detection, not for model input."""
    from homeassistant.helpers import entity_registry as er
    states = {s.entity_id: s for s in hass.states.async_all("light")}
    rows = {r.entity_id: r for r in er.async_get(hass).entities.values() if r.entity_id.startswith("light.")}
    result = {}
    if len(states.keys() | rows.keys())>4096:
        raise ApprovalError("Oversized light registry")
    for eid in states.keys() | rows.keys():
        row, state = rows.get(eid), states.get(eid)
        names = [state.name] if state else []
        if row:
            names += [row.name, row.original_name, *(getattr(row, "aliases", ()) or ())]
        if len(names)>64:
            raise ApprovalError("Oversized light aliases")
        result[eid] = tuple(sorted({normalize(n) for n in names if isinstance(n,str)
                                   and 1 <= len(n) <= 100 and not _NEGATIVE.search(normalize(n))}))
    return result


_ROOM_LINKS = (("im",),("in","der"),("in","dem"),("in","the"),("in",))


def room_qualified_matches(hass, text, names):
    """Recognize an ordered registered alias with an explicit room link.

    The room suffix must match a unique registry area and the target must
    actually be assigned there. No name or entitlement is inferred from a room.
    """
    tokens=tuple(words(text))
    links=[(i,link) for i in range(1,len(tokens)) for link in _ROOM_LINKS
           if tokens[i:i+len(link)]==link]
    if not links:
        return ()
    from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

    rooms={}
    for area in ar.async_get(hass).async_list_areas():
        for label in (area.name,*(getattr(area,"aliases",()) or ())):
            if isinstance(label,str) and (room:=tuple(words(label))):
                rooms.setdefault(room,set()).add(area.id)

    registry=er.async_get(hass)
    devices=dr.async_get(hass)
    hits=[]
    for i,link in links:
        room_start=i+len(link)
        spoken_rooms=[room for room in rooms if tokens[room_start:room_start+len(room)]==room]
        if not spoken_rooms:
            continue
        room=max(spoken_rooms,key=len)
        areas=rooms[room]
        end=room_start+len(room)
        if len(areas)!=1:
            continue
        for eid,aliases in names.items():
            row=registry.async_get(eid)
            if row is None:
                continue
            device=devices.async_get(row.device_id) if row.device_id and not row.area_id else None
            if (row.area_id or (device.area_id if device else None)) not in areas:
                continue
            for alias in aliases:
                parts=tuple(words(alias))
                base=parts
                if parts[-len(room):]==room:
                    base=parts[:-len(room)]
                    for existing_link in _ROOM_LINKS:
                        if base[-len(existing_link):]==existing_link:
                            base=base[:-len(existing_link)]
                            break
                start=i-len(base)
                if (start>=0 and set(base)-_GENERIC
                        and all(inflected(a,b) for a,b in zip(base,tokens[start:i]))):
                    hits.append((eid,alias,start,end))
    return hits


def identify(text, names, *, qualified=()):
    return identify_target(text,names,ignored=_GENERIC,qualified=qualified)


def candidate(hass, options, user_id, text, anchor=None):
    if not gate(text, bool(anchor)):
        return None
    names=registry_names(hass)
    target=identify(text,names,qualified=room_qualified_matches(hass,text,names))
    if target is None and anchor and context_phrase(text):
        target = Target(anchor.entity, anchor.label, "context", (0,0))
    if target is None:
        return None
    policy=active_policy(options,user_id) if user_id else None
    if not policy or target.entity not in policy["targets"]:
        raise ApprovalError("Light target not approved")
    state=hass.states.get(target.entity)
    if not state or resolve_label(hass,normalize(state.name))!=target.entity:
        raise ApprovalError("Light target changed or ambiguous")
    return Target(target.entity,state.name,target.evidence,target.span)


def response_schema(operations):
    return {"type":"object","properties":{
        "operation":{"type":"string","enum":["unknown",*sorted(operations)]},
        "value":{"type":"string"},
        "transition":{"type":"integer"}},
        "required":["operation","value","transition"],"additionalProperties":False}


def effect_schema(effects):
    schema=response_schema({"effect"})
    schema["properties"]["value"]={"type":"string","enum":["",*sorted({normalize(e) for e in effects})]}
    return schema


def compound_schema(operations):
    return {"type":"object","properties":{
        "operation":{"type":"string","enum":["unknown",*sorted(operations&{"combined","on_settings"})]},
        "brightness":{"type":"integer"},"setting":{"type":"string","enum":["none","kelvin","color","rgb","rgbw","rgbww"]},
        "value":{"type":"string"},"transition":{"type":"integer"}},
        "required":["operation","brightness","setting","value","transition"],"additionalProperties":False}


def decode_compound(raw,operations):
    try:
        if not isinstance(raw,str) or len(raw)>600:
            raise ValueError()
        data=json.loads(raw,object_pairs_hook=_unique_pairs)
        if not isinstance(data,dict) or set(data)!={"operation","brightness","setting","value","transition"}:
            raise ValueError()
        op,b,k,v,t=(data[x] for x in ("operation","brightness","setting","value","transition"))
        if type(b) is not int or not 0<=b<=100 or type(t) is not int or not isinstance(k,str) or not isinstance(v,str):
            raise ValueError()
        if op=="unknown" and (b,k,v,t)==(0,"none","",0):
            return json.dumps({"operation":"unknown","value":None,"transition":None})
        if op not in operations or op not in ("combined","on_settings"):
            raise ValueError()
        if k=="none":
            if op!="on_settings" or not b or v:
                raise ValueError()
            value="brightness;"+str(b)
        else:
            if k not in ("kelvin","color","rgb","rgbw","rgbww") or not v or ";" in v:
                raise ValueError()
            if b:
                value=f"{b};{k};{v}"
                if op=="on_settings":
                    value="combined;"+value
            elif op=="on_settings":
                value=f"{k};{v}"
            else:
                raise ValueError()
        result=json.dumps({"operation":op,"value":value,"transition":None if t==0 else t})
        accept(result,operations)
        return result
    except (ValueError,TypeError,ApprovalError) as err:
        raise ApprovalError("Invalid compound output") from err


def decode_wire(raw, operations):
    """Convert the compact model response to the existing strict proposal format."""
    try:
        if not isinstance(raw,str) or len(raw)>600:
            raise ValueError()
        data=json.loads(raw,object_pairs_hook=_unique_pairs)
        if not isinstance(data,dict) or set(data)!={"operation","value","transition"}:
            raise ValueError()
        op,value,transition=data["operation"],data["value"],data["transition"]
        if not isinstance(op,str) or not isinstance(value,str) or type(transition) is not int:
            raise ValueError()
        if op not in operations and op!="unknown":
            raise ValueError()
        if op in ("unknown","on","off","toggle"):
            if value!="":
                raise ValueError()
            value=None
        elif op in ("brightness","brightness_step","kelvin"):
            if not re.fullmatch(r"[+-]?[0-9]{1,5}",value):
                raise ValueError()
            value=int(value)
        result=json.dumps({"operation":op,"value":value,"transition":None if transition==0 else transition})
        accept(result,operations)
        return result
    except (ValueError,TypeError,ApprovalError) as err:
        raise ApprovalError("Invalid semantic output") from err


def accept(raw, operations):
    try:
        if not isinstance(raw,str) or len(raw)>600:
            raise ValueError()
        data=json.loads(raw,object_pairs_hook=_unique_pairs)
        if not isinstance(data,dict) or set(data)!={"operation","value","transition"}:
            raise ValueError()
        op,value,transition=data["operation"],data["value"],data["transition"]
        if op=="unknown" and value is None and transition is None:
            return None
        if not isinstance(op,str) or op not in operations:
            raise ValueError()
        return op,settings.canonical(op,value),settings.transition_value(transition)
    except (ValueError,TypeError,ApprovalError) as err:
        raise ApprovalError("Invalid semantic output") from err


_ON = re.compile(r"\b(?:an|ein|einschalt\w*|anschalt\w*|on)\b")
def switch_on(phrase):
    phrase=re.sub(r"\b(?:ein|eine)\s+(?=(?:prozent|percent|kelvin|sekunden?)\b)","",phrase)
    return bool(_ON.search(phrase))

_TOGGLE = re.compile(r"\b(?:umschalt\w*|toggle)\b")
_OFF = re.compile(r"\b(?:aus|ausschalt\w*|abschalt\w*|off)\b")
_UP = re.compile(r"\b(?:heller|brighter|erhöh\w*|increase|brighten)\b")
_DOWN = re.compile(r"\b(?:dunkler|dimmer|reduzier\w*|senk\w*|reduce|decrease)\b")

# This selects a small *model schema*, not an action. Every other word
# (including numbers, modifiers, uncertain spelling and context) uses the
# full model. The same authorization and evidence checks still follow.
_POWER_WORDS=frozenset("kannst könntest würdest magst du bitte ich möchte will gerne gern jetzt mal mir das die der den dem the light lamp licht lampe leuchte beleuchtung schalte schalt schalten einschalten anschalten ausschalten abschalten mach mache machen an ein aus turn switch on off can could would you please now for me i want to like".split())

def power_only(text,target):
    if target.evidence!="exact" or not gate(text):
        return False
    tokens=words(text)
    a,b=target.span
    if not 0<=a<b<=len(tokens):
        return False
    rest=tokens[:a]+tokens[b:]
    if not rest or not all(t in _POWER_WORDS for t in rest):
        return False
    phrase=" ".join(rest)
    return bool(_ON.search(phrase)) != bool(_OFF.search(phrase))

def power_schema(operations):
    return {"type":"object","properties":{
        "operation":{"type":"string","enum":["unknown",*sorted(set(operations)&{"on","off"})]}},
        "required":["operation"],"additionalProperties":False}

def decode_power(raw,operations):
    try:
        if not isinstance(raw,str) or len(raw)>120:
            raise ValueError()
        data=json.loads(raw,object_pairs_hook=_unique_pairs)
        if not isinstance(data,dict) or set(data)!={"operation"}:
            raise ValueError()
        op=data["operation"]
        if not isinstance(op,str) or op not in ({"unknown"}|(set(operations)&{"on","off"})):
            raise ValueError()
        return json.dumps({"operation":op,"value":None,"transition":None})
    except (ValueError,TypeError,ApprovalError) as err:
        raise ApprovalError("Invalid semantic output") from err




_CONTEXT_WORDS=frozenset("und and jetzt now bitte please es sie das it them noch auf to um by heller dunkler brighter dimmer mach mache schalte schalt stelle stell set turn make dim dimme an ein aus on off prozent percent helligkeit brightness kelvin farbe color effekt effect pulsieren pulse breathe rot grün blau gelb orange lila rosa türkis magenta weiß red green blue yellow purple pink cyan white warmweiß neutralweiß kaltweiß warm neutral cool white mit with einem von übergang transition sekunden sekunde seconds second".split())

def context_phrase(text):
    phrase=normalize_quantities(text,_QUANTITY_UNITS)
    body=fragment(phrase)
    # Strict fragment vocabulary; a second name/operation cannot be added
    # to the prior target. The original utterance is still model-validated.
    explicit=bool(_FOLLOW.match(body) or re.match(r"^(?:[0-9]+|[a-zäöüß]+)\s*(?:%|prozent|percent|kelvin)(?!\w)",body))
    return explicit and not _NEGATIVE.search(phrase) and all(t in _CONTEXT_WORDS or number(t) is not None for t in words(phrase))


def model_input(text,target):
    """Mask the already bound entity span; keep original text for validation."""
    phrase=normalize(text)
    spans=list(WORDS.finditer(phrase))
    a,b=target.span
    if 0<=a<b<=len(spans):
        phrase=phrase[:spans[a].start()]+"leuchte"+phrase[spans[b-1].end():]
    return normalize_quantities(phrase,_QUANTITY_UNITS),"Leuchte"


def effect_mentions(phrase,effects):
    """Match native names and existing aliases; longer phrases take precedence."""
    advertised={normalize(e) for e in effects}
    vocab={**settings.EFFECT_ALIASES,**{e:e for e in advertised}}
    hits=[]
    for name,effect in vocab.items():
        if effect in advertised or (effect in {"colorloop","stop_colorloop"} and advertised.intersection({"colorloop","stop_colorloop"})):
            hits.extend((x.start(),x.end(),effect) for x in re.finditer(r"(?<!\w)"+re.escape(name)+r"(?!\w)",phrase))
    selected={e for a,b,e in hits if not any(x<=a and y>=b and (x<a or y>b) for x,y,_ in hits)}
    # Compose the subject (color cycle) and action independently of word order.
    # This also recognizes separately transcribed "Farbe wechseln".
    cycle=("colorloop" in selected or "stop_colorloop" in selected or
           bool(re.search(r"\b(?:farbe[n]?|colou?rs?)\b",phrase) and
                re.search(r"\b(?:wechsel\w*|change\w*|cycl\w*)\b",phrase) and not any(color_mentions(phrase)) and not re.search(r"\b(?:rgb|rgbw|rgbww)\b",phrase)))
    stop="stop_colorloop" in selected or bool(re.search(r"\b(?:stopp\w*|stop\w*|beend\w*|end|deaktivier\w*)\b",phrase))
    start=bool(re.search(r"\b(?:start\w*|aktivier\w*|begin\w*)\b",phrase))
    if cycle:
        selected.discard("colorloop")
        selected.discard("stop_colorloop")
        if stop and start:
            # Contradictory intent must never become a valid effect.
            return {"colorloop","stop_colorloop"}
        selected.add("stop_colorloop" if stop else "colorloop")
    for pattern,native in ((r"\b(?:pulsier\w*|atme\w*|pulse)\b","breathe"),
                           (r"\bblink\w*\b","blink")):
        if native in advertised and re.search(pattern,phrase):
            selected.add(native)
    if stop and not cycle:
        soft=bool(re.search(r"\b(?:sanft\w*|soft\w*|graceful\w*)\b",phrase))
        immediate=bool(re.search(r"\b(?:sofort|abrupt\w*|immediate\w*)\b",phrase))
        if re.search(r"\b(?:effekt|effect)\b",phrase):
            if soft:
                selected.add("finish_effect")
            if immediate:
                selected.add("stop_effect")
        # Never turn a stop request into a request to start a transient effect.
        if start or selected.intersection({"breathe","blink","okay","channel_change"}):
            return selected | {"ambiguous_stop"}
    return selected


def color_mentions(phrase):
    """Recognize color/white-mode words independently of wording or order."""
    whites=set()
    for name,value in sorted(_WHITE_VALUES.items(),key=lambda x:-len(x[0])):
        pattern=r"(?<!\w)"+re.escape(name)+r"(?!\w)"
        if re.search(pattern,phrase):
            whites.add(value)
            phrase=re.sub(pattern," ",phrase)
    colors=set()
    for token in words(phrase):
        if token in settings.NAMED_RGB or token in settings.DE:
            colors.add(settings.DE.get(token,token))
        else:
            for name in ("rot","grün","blau","gelb","orange","lila","rosa","türkis","magenta","weiss"):
                if token in {name+suffix for suffix in ("e","en","er","es","em")}:
                    colors.add(settings.DE.get(name,name))
    return colors,whites


def rgb_mentions(phrase):
    """Exact channel count and order, not a bag of possible numeric values."""
    markers=list(re.finditer(r"\b(rgbww|rgbw|rgb)\b",phrase))
    if not markers:
        return None,phrase
    if len(markers)!=1:
        raise ApprovalError("Ambiguous RGB channels")
    mark=markers[0]
    op=mark[1]
    count={"rgb":3,"rgbw":4,"rgbww":5}[op]
    pattern=r"\s+([0-9]{1,3}(?:(?:\s*,\s*|\s+)[0-9]{1,3}){"+str(count-1)+r"})(?![\d.,]|\s*,|\s+[0-9])"
    match=re.match(pattern,phrase[mark.end():])
    if not match:
        raise ApprovalError("Missing or ambiguous RGB channels")
    value=settings.canonical(op,",".join(re.findall(r"[0-9]+",match[1])))
    return (op,value),phrase[:mark.start()]+" "+phrase[mark.end()+match.end():]


@dataclass(frozen=True)
class Parameters:
    brightness: int | None
    kelvin: int | None
    color: str | None
    rgb: tuple | None
    effect: str | None
    transition: int | None
    numbers: tuple
    # True if every explicit number has an unambiguous unit or channel.
    complete: bool


def parameters(text,effects=None):
    """Bounded lexical evidence for the model; reject ambiguous parameters.

    This is also run after the model. It must not silently discard a stated
    number, color, effect, transition, or direction.
    """
    phrase=normalize_quantities(text,_QUANTITY_UNITS)
    rgb,rest=rgb_mentions(phrase)
    # Punctuation splitting must not hide a fractional or signed value.
    if re.search(r"(?<!\w)[+-]\s*\d|\d[.,]\d|\d\s*[/–—-]\s*\d",rest):
        raise ApprovalError("Ambiguous numeric format")
    ps=unit_integers(rest,_PERCENT_UNITS)
    ks=unit_integers(rest,_KELVIN_UNITS)
    ss=unit_integers(rest,_SECOND_UNITS)
    if any(len(x)>1 or None in x for x in (ps,ks,ss)):
        raise ApprovalError("Missing or conflicting quantity")
    if ss and (not _TRANSITION.search(rest) or not 1<=ss[0]<=10):
        raise ApprovalError("Unclear or unsupported transition")
    if _TRANSITION.search(rest) and not ss:
        raise ApprovalError("Missing transition duration")
    colors,whites=color_mentions(rest)
    hits=effect_mentions(rest,set(effects or ())|set(settings.EFFECT_ALIASES.values())) if effects is not None else effect_mentions(rest,())
    if effects is not None and (hits-{normalize(x) for x in effects} or (re.search(r"\b(?:effekt|effect)\b",rest) and not hits)):
        raise ApprovalError("Missing supported effect")
    if len(colors)>1 or len(whites)>1 or len(hits)>1:
        raise ApprovalError("Conflicting light parameters")
    b=ps[0] if ps else None
    k=ks[0] if ks else (next(iter(whites)) if whites else None)
    if ks and whites:
        raise ApprovalError("Conflicting color temperatures")
    c=next(iter(colors),None)
    e=next(iter(hits),None)
    if sum(x is not None for x in (k,c,rgb))>1 or (e is not None and any(x is not None for x in (b,k,c,rgb))):
        raise ApprovalError("Incompatible light parameters")
    t=ss[0] if ss else None
    # 'ein' can be a power verb/article, while unit-bound 'ein Prozent'
    # is a number. The direct quantity evidence is accounted for below.
    nums=[number(w) for w in words(rest) if w not in ("ein","eine") and number(w) is not None]
    used=ps+ks+ss
    for v in used:
        if v==1 and nums.count(1)<used.count(1):
            nums.append(1)
    complete=sorted(nums)==sorted(used)
    return Parameters(b,k,c,rgb,e,t,tuple(nums),complete)


def joined_compound_valid(phrase,effects):
    """Both clauses must contribute distinct typed components to one target."""
    match=_JOIN.search(phrase)
    if not match:
        return True
    head,tail=phrase[:match.start()],phrase[match.end():]
    if _ACTION.search(tail) or _OFF.search(phrase) or _TOGGLE.search(phrase):
        return False
    try:
        a,b=parameters(head,effects),parameters(tail,effects)
    except ApprovalError:
        return False
    def fields(p):
        return {k for k in ("brightness","kelvin","color","rgb","transition") if getattr(p,k) is not None}
    first,second=fields(a),fields(b)
    return bool(a.complete and b.complete and (first or switch_on(head)) and second and not first&second and not switch_on(tail) and not a.effect and not b.effect)


def model_scope(text,target,operations,effects):
    """Narrow schema using generic parameter evidence, never grant new actions."""
    if power_only(text,target):
        return set(operations)&{"on","off"},True
    phrase,_=model_input(text,target)
    rest=words(phrase)
    effect=effect_mentions(phrase,effects)
    percent=bool("%" in phrase or re.search(r"\b(?:prozent|percent|helligkeit|brightness)\b",phrase))
    relative=bool(_UP.search(phrase) or _DOWN.search(phrase))
    colors,whites=color_mentions(phrase)
    temperature="kelvin" in rest or bool(whites)
    rgb={w for w in rest if w in ("rgb","rgbw","rgbww")}
    turn_on=switch_on(phrase)
    switch_off=bool(_OFF.search(phrase))
    if _TOGGLE.search(phrase):
        return (set(operations)&{"toggle"} if not (percent or relative or temperature or colors or rgb or effect or turn_on or switch_off) else set()),False
    # Do not silently drop unsupported combination components.
    if switch_off and (percent or relative or temperature or colors or rgb or effect or turn_on):
        return set(),False
    if relative and (temperature or colors or rgb or effect or turn_on):
        return set(),False
    if len(effect)==1 and not (percent or relative or temperature or colors or rgb or turn_on):
        return set(operations)&{"effect"},False
    if effect or len(colors)>1 or len(rgb)>1 or (temperature and (colors or rgb)) or (colors and rgb):
        return set(),False
    second="kelvin" if temperature else "color" if colors else next(iter(rgb),None)
    if relative and percent and not turn_on:
        wanted={"brightness_step"}
    elif second and percent:
        wanted={"on_settings"} if turn_on else {"combined"}
    elif turn_on and (second or percent):
        wanted={"on_settings"}
    elif second:
        wanted={second}
    elif percent:
        wanted={"brightness"}
    elif turn_on or switch_off:
        wanted={"on" if turn_on else "off"}
    else:
        return set(operations),False
    return set(operations)&wanted,False


def explicit_choices(text, operations, effects):
    """A bounded candidate catalog: the model still chooses or rejects it."""
    if len(operations)!=1:
        return ()
    op=next(iter(operations))
    try:
        p=parameters(text,effects)
        b,k,c,rgb,e,t=p.brightness,p.kelvin,p.color,p.rgb,p.effect,p.transition
        phrase=normalize_quantities(text,_QUANTITY_UNITS)
        if not p.complete:
            return ()
        if _JOIN.search(phrase) and (op not in ("combined","on_settings") or not joined_compound_valid(phrase,effects)):
            return ()
        if op=="effect":
            if e is None or e not in {normalize(x) for x in effects} or t is not None:
                return ()
            v=e
        elif e is not None:
            return ()
        elif op=="brightness":
            if b is None or any(x is not None for x in (k,c,rgb)):
                return ()
            v=b
        elif op=="brightness_step":
            if b is None or any(x is not None for x in (k,c,rgb)) or bool(_UP.search(phrase))==bool(_DOWN.search(phrase)):
                return ()
            v=b if _UP.search(phrase) else -b
        elif op=="kelvin":
            if k is None or b is not None:
                return ()
            v=k
        elif op=="color":
            if c is None or b is not None:
                return ()
            v=c
        elif op in ("rgb","rgbw","rgbww"):
            if not rgb or rgb[0]!=op or b is not None:
                return ()
            v=rgb[1]
        elif op in ("combined","on_settings"):
            second=("color",c) if c else ("kelvin",k) if k is not None else rgb
            if op=="on_settings" and (not switch_on(phrase) or _OFF.search(phrase)):
                return ()
            if op=="combined" and (switch_on(phrase) or _OFF.search(phrase)):
                return ()
            if b is not None and second:
                v=f"{b};{second[0]};{second[1]}"
                if op=="on_settings":
                    v="combined;"+v
            elif op=="on_settings" and b is not None:
                v=f"brightness;{b}"
            elif op=="on_settings" and second:
                v=f"{second[0]};{second[1]}"
            else:
                return ()
        elif op in ("on","off") and t is not None:
            if any(x is not None for x in (b,k,c,rgb)) or switch_on(phrase)==bool(_OFF.search(phrase)):
                return ()
            if (op=="on")!=switch_on(phrase):
                return ()
            v=None
        else:
            return ()
        v=settings.canonical(op,v)
        t=settings.transition_value(t)
    except ApprovalError:
        return ()
    return (Choice(op,v,t),)


def grounded(text, target, op, value, transition, effects=None):
    """Independently verify that all explicit parameters survive the model.

    Fully typed bounded proposals must match exactly. A missing unit remains
    a read-back case only when there is exactly one plausible numeric value;
    conflicting, fractional or unconsumed values are denied.
    """
    phrase,_=model_input(text,target)
    p=parameters(phrase,effects)
    if p.transition!=transition:
        raise ApprovalError("Missing or changed transition duration")
    parts=settings.components(op,value) if op in ("combined","on_settings") else [(op,value)]
    selected=dict(parts)
    if len(parts)!=len(selected):
        raise ApprovalError("Duplicate action parameter")
    if _JOIN.search(phrase) and (op not in ("combined","on_settings") or not p.complete or len(parts)<2 or not joined_compound_valid(phrase,effects)):
        raise ApprovalError("Incomplete same-target compound request")
    if switch_on(phrase) and _OFF.search(phrase):
        raise ApprovalError("Contradictory power request")
    if _OFF.search(phrase) and op!="off":
        raise ApprovalError("Unconsumed switch-off")
    if switch_on(phrase) and "on" not in selected:
        raise ApprovalError("Unconsumed switch-on")
    if bool(_TOGGLE.search(phrase)) != (op=="toggle"):
        raise ApprovalError("Missing or unconsumed toggle")
    if "on" in selected and not switch_on(phrase):
        raise ApprovalError("Missing explicit switch-on")
    if "off" in selected and not _OFF.search(phrase):
        raise ApprovalError("Missing explicit switch-off")
    for explicit,operations in ((p.brightness,("brightness","brightness_step")),(p.kelvin,("kelvin",)),(p.color,("color",))):
        if explicit is not None and not any(k in selected and (abs(selected[k]) if k=="brightness_step" else selected[k])==explicit for k in operations):
            raise ApprovalError("Missing or changed explicit parameter")
    if p.rgb is not None and selected.get(p.rgb[0])!=p.rgb[1]:
        raise ApprovalError("Missing or changed RGB channels")
    if p.effect is not None and (op!="effect" or settings.EFFECT_ALIASES.get(value,value)!=p.effect):
        raise ApprovalError("Missing or changed effect")
    if op=="effect" and (p.numbers or transition is not None):
        raise ApprovalError("Unconsumed effect parameter")
    for sub,v in parts:
        if sub in ("brightness","brightness_step","kelvin"):
            evidence=p.kelvin if sub=="kelvin" else p.brightness
            if evidence is None:
                # Model may interpret a single spoken number without unit,
                # but it must be confirmed. No ambiguous split numerals.
                if len(p.numbers)!=1 or abs(v)!=p.numbers[0]:
                    raise ApprovalError("Missing explicit parameter")
            elif abs(v)!=evidence:
                raise ApprovalError("Wrong explicit parameter")
            if sub=="brightness_step":
                if not (_UP if v>0 else _DOWN).search(phrase) or (_DOWN if v>0 else _UP).search(phrase) or re.search(r"\b(?:auf|to)\b",phrase):
                    raise ApprovalError("Unclear relative brightness")
            if sub=="brightness" and (_UP.search(phrase) or _DOWN.search(phrase)) and re.search(r"\b(?:um|by)\b",phrase):
                raise ApprovalError("Relative change requested")
        elif sub=="color" and p.color!=v:
            raise ApprovalError("Missing explicit color")
        elif sub in ("rgb","rgbw","rgbww") and p.rgb!=(sub,v):
            raise ApprovalError("Missing exact ordered color channels")
        elif sub in ("on","off","toggle") and not p.complete:
            raise ApprovalError("Unconsumed numeric parameter")
    if not p.complete and (p.brightness is not None or p.kelvin is not None or p.color is not None or p.rgb is not None or p.transition is not None or op in ("combined","on_settings","effect")):
        raise ApprovalError("Unconsumed numeric parameter")
    if op in ("combined","on_settings","effect","rgb","rgbw","rgbww","toggle") or transition is not None:
        return False
    if op=="kelvin" and "kelvin" not in words(phrase):
        return False
    return p.complete




async def propose(hass, entry, provider, user_id, text, target):
    provider.last_metrics={}
    options=options_for(entry)
    policy=active_policy(options,user_id)
    user=await hass.auth.async_get_user(user_id)
    from homeassistant.helpers import entity_registry as er
    from .approvals import parse_catalog
    catalog=parse_catalog(options.get("approval_catalog"))
    row=er.async_get(hass).async_get(target.entity)
    grant=catalog.entries.get(target.entity)
    if (not policy or target.entity not in policy["targets"] or not user or not user.is_active
            or getattr(user,"system_generated",False) or not row or not grant
            or not user.permissions.check_entity(target.entity,"read")
            or not user.permissions.check_entity(target.entity,"control")):
        raise ApprovalError("Light target not permitted")
    available,effects,_=capabilities(hass,options,user,target.entity,grant,row)
    allowed=set(available)&set(policy["targets"][target.entity])
    operations=allowed-{"transition","flash"}
    if "on" in allowed and operations.intersection({"brightness","kelvin","color","rgb","rgbw","rgbww"}):
        operations.add("on_settings")
    if "brightness" in allowed and operations.intersection({"kelvin","color","rgb","rgbw","rgbww"}):
        operations.add("combined")
    if not operations:
        raise ApprovalError("No available light operation")
    safe_effects=sorted(e for e in effects if isinstance(e,str) and 1<=len(e)<=80 and re.fullmatch(r"[\w -]+", e))[:32] if "effect" in allowed else []
    # The small schema may only emit permitted switch operations.
    model_ops,compact=model_scope(text,target,operations,safe_effects)
    if not model_ops:
        raise ApprovalError("Light operation not approved")
    model_text,model_label=model_input(text,target)
    params=parameters(model_text,safe_effects)
    if _JOIN.search(model_text) and not explicit_choices(model_text,model_ops,safe_effects):
        raise ApprovalError("Incomplete or unsupported same-target compound request")
    raw=await provider.classify_light(model_text,model_label,model_ops,safe_effects if "effect" in model_ops else [],compact)
    result=accept(raw,model_ops)
    if result is None:
        return None
    op,value,transition=result
    if not permitted(options_for(entry),user_id,target.entity,op,value,transition):
        raise ApprovalError("Light operation not approved")
    if op=="effect":
        advertised={normalize(e) for e in safe_effects}
        if value not in advertised and settings.EFFECT_ALIASES.get(value) not in advertised:
            raise ApprovalError("Effect not advertised")
        # Match only the text outside the locally bound device name.
        phrase=normalize(model_text)
        named=effect_mentions(phrase,advertised)
        native=value if value in advertised else settings.EFFECT_ALIASES.get(value)
        if named!={native}:
            raise ApprovalError("Missing or contradictory explicit effect")
    certain=grounded(text,target,op,value,transition,safe_effects)
    trailing=normalize(text).removeprefix("und ").removeprefix("and ")
    requires_readback=target.evidence=="spelling" or bool({"und","and"} & set(words(trailing)))
    absolute=op=="brightness" and params.brightness==value and not (_UP.search(model_text) or _DOWN.search(model_text))
    return Proposal(target,op,value,transition,certain and not requires_readback,absolute)


async def preview(hass,entry,provider,user_id,text):
    """No pilot mutation; no service, no context inheritance or confirmation."""
    options=options_for(entry)
    parsed=command(text)
    if parsed:
        eid=resolve_label(hass,parsed[0])
        if eid:
            try:
                result=await review(hass,entry,user_id,eid,parsed[1],
                    parsed[2] if len(parsed)>=3 else None,parsed[3] if len(parsed)==4 else None,regular=True)
                return {"source":"exact","label":result.label,"operation":result.operation,
                        "value":result.value,"transition":result.transition,
                        "already_satisfied":result.already_satisfied,
                        "needs_readback":not result.already_satisfied and requires_confirmation(options,user_id,result)}
            except settings.EffectUnavailable:
                pass  # Try the semantic preview; never retry a service.
    target=candidate(hass,options,user_id,text)
    if target is None:
        return {"source":"unresolved"}
    proposal=await propose(hass,entry,provider,user_id,text,target)
    if proposal is None:
        return {"source":"unresolved"}
    result=await review(hass,entry,user_id,target.entity,proposal.operation,proposal.value,
                        proposal.transition,regular=True,allow_absolute_wake=proposal.absolute_brightness)
    return {"source":"semantic","label":result.label,"operation":result.operation,
            "value":result.value,"transition":result.transition,"evidence":target.evidence,
            "already_satisfied":result.already_satisfied,
            "needs_readback":not result.already_satisfied and (not proposal.grounded or requires_confirmation(options,user_id,result))}


class LightContext:
    """One-use, session/user/device scoped, time-limited, no text or values."""
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.items={}
        self.tokens={}
        self.seq=0

    def clear(self):
        self.items.clear()
        self.tokens.clear()
        self.seq+=1

    def begin(self,key,fingerprint):
        self.seq+=1
        self.tokens[key]=self.seq
        while len(self.tokens)>MAX_CONTEXT:
            old=next(iter(self.tokens))
            self.tokens.pop(old)
            self.items.pop(old,None)
        item=self.items.pop(key,None)
        if not key[0] or not key[1]:
            return self.seq,None
        if item and item[0]>self.clock() and item[1]==fingerprint:
            return self.seq,item[2]
        return self.seq,None

    def remember(self,key,token,fingerprint,reviewed):
        if key[0] and key[1] and reviewed.regular and self.tokens.get(key)==token:
            self.items[key]=(self.clock()+TTL,fingerprint,Target(reviewed.entity,reviewed.label,"context",(0,0)))


def transcript_score(expected, observed):
    """Word error rate (insertions/deletions/substitutions), punctuation ignored."""
    a,b=words(expected),words(observed)
    if not a:
        raise ApprovalError("Reference text required")
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        curr=[i]
        for j,y in enumerate(b,1):
            curr.append(min(prev[j]+1,curr[-1]+1,prev[j-1]+(x!=y)))
        prev=curr
    return {"reference_words":len(a),"observed_words":len(b),
            "word_errors":prev[-1],"word_error_rate":round(prev[-1]/len(a),3)}


def safe_metrics(provider):
    metrics=getattr(provider,"last_metrics",{})
    safe={k:metrics[k] for k in ("total_duration","load_duration","prompt_eval_duration",
                                "prompt_eval_count","eval_duration","eval_count","prompt_chars","api_duration","overhead_duration","queue_duration")
          if type(metrics.get(k)) is int and metrics[k]>=0}
    if metrics.get("variant") in ("power","full","effect","compound","choice"):
        safe["variant"]=metrics["variant"]
    if metrics.get("timeout_phase") in ("queue","headers","body"):
        safe["timeout_phase"]=metrics["timeout_phase"]
    return safe


async def preview_timed(hass,entry,provider,user_id,text):
    """Return bounded performance counters, never raw model output or text."""
    started=time.monotonic()
    provider.last_metrics={}
    try:
        result=await preview(hass,entry,provider,user_id,text)
    except ApprovalError:
        result={"source":"rejected"}
    except TimeoutError:
        result={"source":"timeout"}
    safe=safe_metrics(provider)
    return {**result,"seconds":round(time.monotonic()-started,3),**({"metrics":safe} if safe else {})}


async def compare_transcript(hass,entry,provider,user_id,expected,observed):
    score=transcript_score(expected,observed)
    reference=await preview_timed(hass,entry,provider,user_id,expected)
    actual=reference if expected==observed else await preview_timed(hass,entry,provider,user_id,observed)
    fields=("label","operation","value","transition")
    match=reference.get("operation") is not None and all(reference.get(k)==actual.get(k) for k in fields)
    finding=("no_transcript" if not words(observed) else "same_intent" if match
             else "router_timeout" if any(r["source"]=="timeout" for r in (reference,actual))
             else "reference_unresolved" if not reference.get("operation")
             else "router_unresolved" if not actual.get("operation")
             else "transcript_changes_intent" if score["word_errors"] else "router_difference")
    return {**score,"reference":reference,"observed":actual,"same_intent":match,"finding":finding}
