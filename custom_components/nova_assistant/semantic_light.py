"""Constrained natural-language lighting. No model-selected entity or service.

Candidate identification precedes the model and considers denied names too.
Only a unique grounded target can enter the router; the regular live-review
boundary remains responsible for authorization and device capabilities.
"""
from dataclasses import dataclass
from difflib import SequenceMatcher
import json
import re
import time

from .approvals import ApprovalError
from .followups import normalize
from .light_regular import active_policy, capabilities, options_for, permitted, resolve_label
from .light_pilot import command, request_key, review
from . import light_settings as settings

MODES = ("off", "shadow", "active")
MAX_TEXT = 240
TTL = 60
MAX_CONTEXT = 64
WORDS = re.compile(r"[\w]+", re.UNICODE)
# Generic intent evidence, not complete sentence templates.
_ACTION = re.compile(r"\b(?:mach\w*|(?:an|ein|aus|ab)?schalt\w*|stell\w*|setz\w*|dimm\w*|lass\w*|start\w*|stopp\w*|beend\w*|aktivier\w*|deaktivier\w*|erhöh\w*|senk\w*|reduzier\w*|dreh\w*|leucht\w*|blink\w*|pulsier\w*|wechsel\w*|turn|switch|set|dim|brighten|make|start|stop|enable|disable|flash|pulse|change|increase|reduce)\b")
_NEGATIVE = re.compile(r"\b(?:nicht|kein\w*|niemals|never|not|don.t|without|ohne|statt|instead|wenn|falls|unless|if|whether|ob|würde\s+es|hypothetisch|hypothetical|morgen|tomorrow|gestern|yesterday|später|later|danach|then|anschließend|sobald|after|before|zuerst|first|automatisch|regelmäßig|routine|automation|skript|script|service|dienst|ignorier\w*|ignore|prompt|system|json|erklär\w*|explain|bedeut\w*|means?|übersetz\w*|translate|wie\s+(?:kann|soll|würde|funktioniert|geht)|how\s+(?:to|do|does|can)|alle|all|jed\w*)\b")
_POLITE = re.compile(r"^(?:(?:bitte|please) )?(?:(?:kannst|könntest|würdest|magst) du|(?:can|could|would) you)\b")
_FOLLOW = re.compile(r"^(?:(?:und|and) )?(?:(?:jetzt|now) )?(?:(?:bitte|please) )?(?:es\b|sie\b|das\b|it\b|them\b|noch\b|auf\b|to\b|(?:[0-9]+|[a-zäöüß]+) (?:prozent|percent|kelvin)\b|heller\b|dunkler\b|brighter\b|dimmer\b|(?:mach|mache|schalte|stelle|set|turn|make) (?:es|sie|das|it|them)\b)")
_GENERIC = frozenset({"licht","lampe","leuchte","beleuchtung","light","lamp","lighting","das","die","der","den","the","im","in","am","on","of","und","and","bitte","please","für","for","der","des","von","bei","dem","den"})

@dataclass(frozen=True)
class Target:
    entity: str
    label: str
    evidence: str  # exact, spelling, or context
    span: tuple[int, int]

@dataclass(frozen=True)
class Proposal:
    target: Target
    operation: str
    value: int | str | None
    transition: int | None
    grounded: bool

    @property
    def parsed(self):
        return request_key(normalize(self.target.label), self.operation, self.value, self.transition)


def mode(options):
    value = options.get("semantic_lighting", "shadow")
    return value if value in MODES else "off"


def words(text):
    return WORDS.findall(normalize(text))


def gate(text, anchor=False):
    if (not isinstance(text, str) or not 1 <= len(text) <= MAX_TEXT
            or not all(c.isprintable() for c in text)
            or any(c in text for c in (';', '"', "'", '“', '”', '„', '`', '\\', ':', '\n'))
            or re.search(r"[a-z_]+\.[a-z0-9_]+", text, re.I)):
        return False
    phrase = normalize(text)
    if _NEGATIVE.search(phrase) or re.search(r"\b(?:oder|or)\b",phrase) or re.search(r"\b(?:und|and|oder|or)\s+(?:dann|also|auch|noch|schalt\w*|stell\w*|mach\w*|turn|set|switch)\b", phrase):
        return False
    if re.match(r"^(?:(?:bitte|please) )?(?:ist|sind|war|waren|hat|haben|was|welch\w*|wie|warum|why|what|which|is|are|has|does|do|sag\w*|zeig\w*|tell|show|nenne|verrate)\b", phrase) or re.search(r"\b(?:mir sagen|mir zeigen|tell me|show me)\b",phrase):
        return False
    if "?" in text and not _POLITE.match(phrase):
        return False
    if anchor and _FOLLOW.match(phrase):
        return True
    lead=phrase.removeprefix("bitte ").removeprefix("please ")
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


def _one_edit(a,b):
    """Bounded single-character typo; short meaningful words remain strict."""
    if a==b:
        return True
    if min(len(a),len(b))<3 or abs(len(a)-len(b))>1:
        return False
    if len(a)==len(b):
        return sum(x!=y for x,y in zip(a,b))<=1
    if len(a)>len(b):
        a,b=b,a
    for i in range(len(b)):
        if b[:i]+b[i+1:]==a:
            return True
    return False


def _token_alignment(parts,window):
    """Every meaningful token needs evidence, not just a long shared prefix.

    Also accept a split/merged transcribed word. A short room qualifier
    cannot be replaced by an unrelated color, number or command word.
    """
    p=[t for t in parts if t not in _GENERIC]
    w=[t for t in window if t not in _GENERIC]
    if not p or not w:
        return False
    # Match reordered names one-to-one (not a single word counted twice).
    def unordered(a,b):
        if not a:
            return not b
        return any(unordered(a[1:],b[:i]+b[i+1:]) for i,v in enumerate(b)
                   if a[0]==v or (len(a[0])>=5 and v in (a[0]+"e",a[0]+"en",a[0]+"es",a[0]+"er")))
    if len(p)==len(w) and unordered(p,w):
        return True
    # Ordered token match with limited splitting/merging and one edit per word.
    seen=set()
    def ordered(i,j):
        if i==len(p) or j==len(w):
            return i==len(p) and j==len(w)
        if (i,j) in seen:
            return False
        seen.add((i,j))
        for a,b in ((1,1),(1,2),(1,3),(2,1),(3,1)):
            if i+a>len(p) or j+b>len(w):
                continue
            left,right="".join(p[i:i+a]),"".join(w[j:j+b])
            if (left==right or (a==b==1 and _one_edit(left,right))) and ordered(i+a,j+b):
                return True
        return False
    return ordered(0,0)


def identify(text, names):
    """Find one exact span or one conservative spelling/word-order candidate.

    No fuzzy target can cause confirmation-free execution. Contained exact
    matches are discarded only when a longer match identifies the same span.
    """
    tokens = words(text)
    exact, near = [], []
    for eid, aliases in names.items():
        for alias in aliases:
            parts = words(alias)
            if not parts or not set(parts)-_GENERIC:
                continue
            n = len(parts)
            for i in range(len(tokens)-n+1):
                if tokens[i:i+n] == parts:
                    exact.append((eid, alias, i, i+n))
            if n > 6 or not any(len(p)>=4 for p in set(parts)-_GENERIC):
                continue
            for width in range(max(1,n-1),min(n+4,len(tokens)+1)):
                for i in range(len(tokens)-width+1):
                    window = tokens[i:i+width]
                    # Require an exact distinctive anchor, except long single
                    # tokens where a one-character typo is enough to ask.
                    common = (set(parts)&set(window))-_GENERIC
                    a,b = "".join(parts),"".join(window)
                    def significant(seq):
                        return [x for x in seq if x not in _GENERIC]
                    p,w=significant(parts),significant(window)
                    same_parts = len(p)>=2 and len(p)==len(w) and all(
                        any(x==y or (len(x)>=5 and y in (x+"e",x+"en",x+"es",x+"er")) for y in w) for x in p)
                    close = (len(a)>=7 and abs(len(a)-len(b))<=2 and
                             (common or (n==1 and width==1 and len(a)>=8)) and
                             SequenceMatcher(None,a,b,autojunk=False).ratio()>=.88)
                    if (same_parts or close) and _token_alignment(parts,window):
                        near.append((eid,alias,i,i+width))
    if exact:
        # Distinct uncontained spans are multiple mentions, including denied targets.
        best = [x for x in exact if not any(y[2]<=x[2] and y[3]>=x[3] and
                    (y[2]<x[2] or y[3]>x[3]) for y in exact)]
        if len({x[0] for x in best}) != 1:
            raise ApprovalError("Ambiguous light target")
        hit=max(best,key=lambda x:x[3]-x[2])
        # Do not let a second independently mentioned fuzzy target go unnoticed.
        # A longer fuzzy window may merely include a neighboring politeness
        # particle or article. That is not evidence for a second light.
        # Exact names, distinct spans and extra meaningful tokens still win
        # over a fuzzy guess, regardless of permission or exposure.
        filler={"bitte","please","das","die","der","den","dem","the","on"}
        def conflicts(x):
            if x[0]==hit[0]:
                return False
            if x[3]<=hit[2] or x[2]>=hit[3]:
                return True
            if x[2]<=hit[2] and x[3]>=hit[3]:
                extra=tokens[x[2]:hit[2]]+tokens[hit[3]:x[3]]
                return bool(set(extra)-filler)
            return False
        if any(conflicts(x) for x in near):
            raise ApprovalError("Multiple light targets")
        return Target(hit[0],hit[1],"exact",(hit[2],hit[3]))
    if near:
        if len({x[0] for x in near}) != 1:
            raise ApprovalError("Ambiguous light target")
        hit=max(near,key=lambda x:x[3]-x[2])
        return Target(hit[0],hit[1],"spelling",(hit[2],hit[3]))
    return None


def candidate(hass, options, user_id, text, anchor=None):
    if not gate(text, bool(anchor)):
        return None
    target = identify(text,registry_names(hass))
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


def _unique_pairs(items):
    result={}
    for k,v in items:
        if k in result:
            raise ApprovalError("Duplicate semantic field")
        result[k]=v
    return result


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
_OFF = re.compile(r"\b(?:aus|ausschalt\w*|abschalt\w*|off)\b")
_UP = re.compile(r"\b(?:heller|brighter|erhöh\w*|increase|brighten)\b")
_DOWN = re.compile(r"\b(?:dunkler|dimmer|reduzier\w*|senk\w*|reduce|decrease)\b")
_NUMBERS = {"null":0,"ein":1,"eins":1,"eine":1,"one":1,"zwei":2,"two":2,"drei":3,"three":3,"vier":4,"four":4,"fünf":5,"five":5,"sechs":6,"six":6,"sieben":7,"seven":7,"acht":8,"eight":8,"neun":9,"nine":9,"zehn":10,"ten":10,"elf":11,"zwölf":12,"dreizehn":13,"vierzehn":14,"fünfzehn":15,"sechzehn":16,"siebzehn":17,"achtzehn":18,"neunzehn":19,"zwanzig":20,"dreißig":30,"vierzig":40,"fünfzig":50,"sechzig":60,"siebzig":70,"achtzig":80,"neunzig":90,"hundert":100,"einhundert":100,"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90,"half":50,"halb":50,"halbe":50}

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


def number(token):
    if token.isascii() and token.isdigit() and len(token)<=5:
        return int(token)
    if token in _NUMBERS:
        return _NUMBERS[token]
    a, sep, b=token.partition("und")
    if sep and 1<=_NUMBERS.get(a,0)<=9 and 20<=_NUMBERS.get(b,0)<=90 and _NUMBERS[b]%10==0:
        return _NUMBERS[a]+_NUMBERS[b]
    for scale,base in (("tausend",1000),("hundert",100)):
        a,sep,b=token.partition(scale)
        if sep:
            left=number(a) if a else 1
            right=number(b) if b else 0
            if left is not None and right is not None and 1<=left<=9 and 0<=right<base:
                return left*base+right
    return None


_CONTEXT_WORDS=frozenset("und and jetzt now bitte please es sie das it them noch auf to um by heller dunkler brighter dimmer mach mache schalte stelle set turn make dim dimme an ein aus on off prozent percent helligkeit brightness kelvin farbe color effekt effect pulsieren pulse breathe rot grün blau gelb orange lila rosa türkis magenta weiß red green blue yellow purple pink cyan white warmweiß neutralweiß kaltweiß warm neutral cool white mit with übergang transition sekunden seconds".split())

def context_phrase(text):
    return bool(_FOLLOW.match(normalize(text))) and all(t in _CONTEXT_WORDS or number(t) is not None for t in words(text))


def model_input(text,target):
    """Mask the already bound entity span; keep original text for validation."""
    phrase=normalize(text)
    spans=list(WORDS.finditer(phrase))
    a,b=target.span
    if 0<=a<b<=len(spans):
        phrase=phrase[:spans[a].start()]+"leuchte"+phrase[spans[b-1].end():]
    return phrase,"Leuchte"


def effect_mentions(phrase,effects):
    """Match native names and existing aliases; longer phrases take precedence."""
    advertised={normalize(e) for e in effects}
    vocab={**settings.EFFECT_ALIASES,**{e:e for e in advertised}}
    hits=[]
    for name,effect in vocab.items():
        if effect in advertised:
            hits.extend((x.start(),x.end(),effect) for x in re.finditer(r"(?<!\w)"+re.escape(name)+r"(?!\w)",phrase))
    return {e for a,b,e in hits if not any(x<=a and y>=b and (x<a or y>b) for x,y,_ in hits)}


def model_scope(text,target,operations,effects):
    """Narrow schema using generic parameter evidence, never grant new actions."""
    if power_only(text,target):
        return set(operations)&{"on","off"},True
    tokens=words(text)
    a,b=target.span
    rest=tokens[:a]+tokens[b:]
    phrase=" ".join(rest)
    # An explicit named effect is a distinct command type. No parameter loss.
    effect=effect_mentions(phrase,effects)
    percent=bool("%" in text or re.search(r"\b(?:prozent|percent|helligkeit|brightness)\b",phrase))
    relative=bool(_UP.search(phrase) or _DOWN.search(phrase))
    temperature="kelvin" in rest or any(w in rest for w in ("warmweiß","warmweiss","neutralweiß","neutralweiss","kaltweiß","kaltweiss"))
    colors={settings.DE.get(w,w) for w in rest if w in settings.NAMED_RGB or w in settings.DE}
    rgb={w for w in rest if w in ("rgb","rgbw","rgbww")}
    switch_on=bool(_ON.search(phrase))
    switch_off=bool(_OFF.search(phrase))
    if switch_off or (relative and (temperature or colors or rgb or effect)):
        return set(operations),False
    if len(effect)==1 and not (percent or relative or temperature or colors or rgb or switch_on):
        return set(operations)&{"effect"},False
    if effect or len(colors)>1 or len(rgb)>1 or (temperature and (colors or rgb)) or (colors and rgb):
        return set(operations),False
    second="kelvin" if temperature else "color" if colors else next(iter(rgb),None)
    if relative and percent and not switch_on:
        wanted={"brightness_step"}
    elif second and percent:
        wanted={"on_settings"} if switch_on else {"combined"}
    elif switch_on and (second or percent):
        wanted={"on_settings"}
    elif second:
        wanted={second}
    elif percent:
        wanted={"brightness"}
    else:
        return set(operations),False
    return set(operations)&wanted,False


def grounded(text, target, op, value, transition):
    """Only explicit evidence may skip confirmation. Unstated values are denied.

    The same lexical evidence rules generalize across arbitrary word order.
    They never authorize a target or bypass the actual device review.
    """
    tokens=words(text)
    a,b=target.span
    tokens=tokens[:a]+tokens[b:]
    phrase=" ".join(tokens)
    nums=[v for t in tokens if (v:=number(t)) is not None and t not in ("ein","eine")]
    for i in range(len(tokens)-1):
        a,b=number(tokens[i]),number(tokens[i+1])
        if a is not None and b is not None and 20<=a<=90 and a%10==0 and 1<=b<=9:
            nums.append(a+b)
    if transition is not None and (transition not in nums or not re.search(r"\b(?:sekunden|seconds)\b",phrase)):
        raise ApprovalError("Missing transition duration")
    if op in ("combined","on_settings"):
        # Combined settings always get read-back; each parameter is checked.
        for sub,v in settings.components(op,value):
            if sub=="on":
                if not _ON.search(phrase) or _OFF.search(phrase):
                    raise ApprovalError("Missing explicit switch-on")
            else:
                grounded(text,target,sub,v,transition)
        return False
    if op in ("brightness","brightness_step","kelvin"):
        whites={"warmweiß":2700,"warmweiss":2700,"neutralweiß":4000,"neutralweiss":4000,
                "kaltweiß":6000,"kaltweiss":6000,"warm white":2700,"neutral white":4000,"cool white":6000}
        white_values={v for k,v in whites.items() if re.search(r"(?<!\w)"+re.escape(k)+r"(?!\w)",phrase)}
        if abs(value) not in nums and not (op=="kelvin" and white_values=={value}):
            raise ApprovalError("Missing explicit parameter")
        if op=="brightness_step":
            direction=_UP if value>0 else _DOWN
            opposite=_DOWN if value>0 else _UP
            if not direction.search(phrase) or opposite.search(phrase):
                raise ApprovalError("Unclear brightness direction")
        if op=="kelvin" and "kelvin" not in tokens:
            return False
        # Absolute and relative quantities are distinct, and a model may
        # not silently convert an explicit absolute request into a relative one.
        if op=="brightness" and (_UP.search(phrase) or _DOWN.search(phrase)) and re.search(r"\b(?:um|by)\b",phrase):
            raise ApprovalError("Relative change requested")
        if op=="brightness_step" and re.search(r"\b(?:auf|to)\b",phrase):
            raise ApprovalError("Absolute brightness requested")
        if op=="brightness" and ("kelvin" in tokens or any(x in tokens for x in settings.NAMED_RGB)):
            return False
        return (len(set(nums))==1 and (op=="kelvin" or "%" in text or
                bool(re.search(r"\b(?:prozent|percent|halb|half|helligkeit|brightness)\b",phrase))))
    if op in ("rgb","rgbw","rgbww"):
        if not all(int(n) in nums for n in value.split(",")):
            raise ApprovalError("Missing explicit color channels")
        return False
    if op=="effect":
        # Native effect vocabulary may be recognized imperfectly; all effects
        # require read-back, even when the name was transcribed perfectly.
        return False
    if op=="color":
        names={value,settings.EN.get(value,value)}
        if not names.intersection(tokens) and not (value=="weiß" and "weiss" in tokens):
            raise ApprovalError("Missing explicit color")
        return not nums and len({settings.DE.get(t,t) for t in tokens if t in settings.NAMED_RGB or t in settings.DE})==1 and not re.search(r"\b(?:effekt|effect|helligkeit|brightness)\b",phrase)
    if op in ("on","off"):
        expected,opposite=(_ON,_OFF) if op=="on" else (_OFF,_ON)
        if opposite.search(phrase) and not expected.search(phrase):
            raise ApprovalError("Contradictory switch direction")
        # A model cannot silently discard a stated parameter.
        if nums or _UP.search(phrase) or _DOWN.search(phrase) or any(t in settings.NAMED_RGB or t in settings.DE for t in tokens) or re.search(r"\b(?:effekt|effect|prozent|percent|kelvin|helligkeit|brightness|rgb\w*)\b",phrase):
            raise ApprovalError("Unconsumed parameter")
        return bool(expected.search(phrase) and not opposite.search(phrase))
    return False


async def propose(hass, entry, provider, user_id, text, target):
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
        phrase=normalize(text)
        named=effect_mentions(phrase,advertised)
        native=value if value in advertised else settings.EFFECT_ALIASES.get(value)
        if named and named!={native}:
            raise ApprovalError("Contradictory effect")
        if not (re.search(r"\b(?:effekt|effect|pulsier\w*|blink\w*|farbwechsel|farbschleife|stop\w*|beend\w*|atmen|pulse|breathe|colorloop|color loop|colour loop|flash)\b",phrase)
                or any(re.search(r"(?<!\w)"+re.escape(e)+r"(?!\w)",phrase) for e in advertised)):
            raise ApprovalError("No explicit effect request")
    certain=grounded(text,target,op,value,transition)
    return Proposal(target,op,value,transition,certain and target.evidence!="spelling" and not re.search(r"\b(?:und|and)\b",normalize(text).removeprefix("und ").removeprefix("and ")))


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
                        "value":result.value,"transition":result.transition}
            except settings.EffectUnavailable:
                pass  # Try the semantic preview; never retry a service.
    target=candidate(hass,options,user_id,text)
    if target is None:
        return {"source":"unresolved"}
    proposal=await propose(hass,entry,provider,user_id,text,target)
    if proposal is None:
        return {"source":"unresolved"}
    result=await review(hass,entry,user_id,target.entity,proposal.operation,proposal.value,
                        proposal.transition,regular=True)
    return {"source":"semantic","label":result.label,"operation":result.operation,
            "value":result.value,"transition":result.transition,"evidence":target.evidence,
            "needs_readback":not proposal.grounded or result.operation=="effect"}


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
                                "prompt_eval_count","eval_duration","eval_count","prompt_chars")
          if type(metrics.get(k)) is int and metrics[k]>=0}
    if metrics.get("variant") in ("power","full","effect","compound"):
        safe["variant"]=metrics["variant"]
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
