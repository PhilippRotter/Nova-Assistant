"""Closed light parameter grammar and per-device capability helpers."""
import colorsys
import re
from .approvals import ApprovalError
from .followups import normalize

NAMED_RGB={
    "rot":(255,0,0),"grün":(0,255,0),"blau":(0,0,255),"gelb":(255,255,0),
    "orange":(255,128,0),"lila":(128,0,255),"rosa":(255,0,128),
    "türkis":(0,255,255),"magenta":(255,0,255),"weiß":(255,255,255),
}
EN={"rot":"red","grün":"green","blau":"blue","gelb":"yellow","orange":"orange",
    "lila":"purple","rosa":"pink","türkis":"cyan","magenta":"magenta","weiß":"white"}
DE={v:k for k,v in EN.items()}
DE['weiss']='weiß'
OPERATIONS=("on","off","brightness","brightness_step","kelvin","color","rgb","effect","toggle","flash","combined","rgbw","rgbww","on_settings")
COLOR_OPS=frozenset({"color","rgb"})

# Explicit spoken variants of standard Zigbee effects. Never fuzzy-match
# recognition errors or invent effects. Native advertised names take precedence.
EFFECT_ALIASES={
    "pulsieren":"breathe","atmen":"breathe","pulseffekt":"breathe",
    "color loop":"colorloop","colour loop":"colorloop","colourloop":"colorloop",
    "farbwechsel":"colorloop","farbkreis":"colorloop","farbschleife":"colorloop",
    "blinken":"blink",
    "bestätigungssignal":"okay","bestätigung":"okay",
    "channel change":"channel_change","kanalwechsel":"channel_change",
    "finish effect":"finish_effect","effekt sanft beenden":"finish_effect",
    "stop effect":"stop_effect","effekt sofort beenden":"stop_effect",
    "stop colorloop":"stop_colorloop","stop color loop":"stop_colorloop",
    "stop colour loop":"stop_colorloop","farbwechsel stoppen":"stop_colorloop",
}

class EffectUnavailable(ApprovalError):
    """The already authorized light does not advertise an unambiguous effect."""

# HA LightEntityFeature stable bit assignments: EFFECT=4, FLASH=8, TRANSITION=32.
def feature(state,bit):
    flags=state.attributes.get("supported_features",0)
    return isinstance(flags,int) and not isinstance(flags,bool) and flags>=0 and bool(flags&bit)

def canonical(operation,value):
    if operation in ("on","off","toggle") and value is None:
        return None
    if operation=="brightness" and type(value) is int and 1<=value<=100:
        return value
    if operation=="brightness_step" and type(value) is int and -100<=value<=100 and value:
        return value
    if operation=="kelvin" and type(value) is int and 1500<=value<=10000:
        return value
    if operation=="color" and isinstance(value,str):
        name=DE.get(normalize(value),normalize(value))
        if name in NAMED_RGB:
            return name
    if operation=="on_settings" and isinstance(value,str) and len(value)<=110:
        parts=value.split(";",1)
        if len(parts)==2 and parts[0] in ("brightness","kelvin","color","rgb","rgbw","rgbww","combined"):
            op,raw=parts
            v=canonical(op,int(raw) if op in ("brightness","kelvin") and len(raw)<=5 and raw.isdigit() else raw)
            return f"{op};{v}"
    if operation=="combined" and isinstance(value,str) and len(value)<=100:
        parts=value.split(";")
        if len(parts)==3 and 1<=len(parts[0])<=3 and parts[0].isdigit() and parts[1] in ("kelvin","color","rgb","rgbw","rgbww"):
            op=parts[1]
            v=canonical(op,int(parts[2]) if op=="kelvin" and 1<=len(parts[2])<=5 and parts[2].isdigit() else parts[2])
            return f"{canonical('brightness',int(parts[0]))};{op};{v}"
    if operation in ("rgbw","rgbww") and isinstance(value,str):
        parts=[p.strip() for p in value.split(",")]
        if len(parts)==(4 if operation=="rgbw" else 5) and all(re.fullmatch(r"[0-9]{1,3}",p) for p in parts):
            values=tuple(map(int,parts))
            if 0<max(values)<=255:
                return ",".join(map(str,values))
    if operation=="rgb" and isinstance(value,str):
        match=re.fullmatch(r"\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*",value)
        if match:
            rgb=tuple(map(int,match.groups()))
            if max(rgb)<=255 and max(rgb)>0:
                return ",".join(map(str,rgb))
    if operation=="effect" and isinstance(value,str) and 1<=len(value)<=80 and re.fullmatch(r"[\w -]+",value):
        name=normalize(value)
        if name and not re.search(r"\b(?:und|and|dann|then|nicht|not|alle|all)\b",name):
            return name
    if operation=="flash" and value in ("short","long"):
        return value
    raise ApprovalError("Unsupported action parameter")

def rgb_value(op,value):
    raw=NAMED_RGB[value] if op=="color" else tuple(map(int,value.split(",")))
    # Colour only: separate luminance from chromaticity; brightness is independent.
    return tuple(round(v*255/max(raw)) for v in raw)

def hs_value(op,value):
    h,s,_=colorsys.rgb_to_hsv(*(v/255 for v in rgb_value(op,value)))
    return (h*360,s*100)

def xy_value(op,value):
    from homeassistant.util.color import color_RGB_to_xy
    return color_RGB_to_xy(*rgb_value(op,value))

def effect_name(state,value):
    if not feature(state,4):
        return None
    items=state.attributes.get("effect_list")
    if not isinstance(items,(list,tuple)):
        return None
    matches=[x for x in items if isinstance(x,str) and normalize(x)==value]
    if matches:
        return matches[0] if len(matches)==1 else None
    alias=EFFECT_ALIASES.get(value)
    if alias is None:
        return None
    matches=[x for x in items if isinstance(x,str) and normalize(x)==alias]
    return matches[0] if len(matches)==1 else None

def transition_value(value):
    if value is None:
        return None
    if type(value) is int and 1<=value<=10:
        return value
    raise ApprovalError("Transition must be 1–10 seconds")

def extra_command(phrase):
    power=re.fullmatch(r"(?:bitte )?schalte (.+?) mit (.+) ein",phrase) or re.fullmatch(r"(?:please )?turn (.+?) on with (.+)",phrase)
    if power:
        label,tail=power.groups()
        b=re.fullmatch(r"([0-9]{1,3})(?: prozent| percent|\s*%)",tail)
        k=re.fullmatch(r"([0-9]{1,5}) kelvin",tail)
        parsed=(label,"brightness",int(b[1])) if b else (label,"kelvin",int(k[1])) if k else extra_command(("set "+label+" to " if phrase.startswith(("turn ","please turn ")) else "stelle "+label+" auf ")+tail)
        if parsed and len(parsed)==3 and parsed[1] in ("brightness","kelvin","color","rgb","rgbw","rgbww","combined"):
            try:
                return (label,"on_settings",canonical("on_settings",f"{parsed[1]};{parsed[2]}"))
            except ApprovalError:
                return None
    combined=re.fullmatch(r"(?:bitte )?stelle (.+) auf ([0-9]{1,3})(?: prozent|\s*%) (?:helligkeit )?und (.+)",phrase) or re.fullmatch(r"(?:please )?set (.+) to ([0-9]{1,3})(?: percent|\s*%) (?:brightness )?and (.+)",phrase)
    if combined:
        label,b,tail=combined.groups()
        k=re.fullmatch(r"([0-9]{1,5}) kelvin",tail)
        tail_op,tail_value=("kelvin",int(k[1])) if k else (None,None)
        if not k:
            parsed=extra_command("stelle "+label+" auf "+tail)
            if parsed and len(parsed)==3 and parsed[1] in ("kelvin","color","rgb","rgbw","rgbww"):
                _,tail_op,tail_value=parsed
        if tail_op:
            try:
                return (label,"combined",canonical("combined",f"{b};{tail_op};{tail_value}"))
            except ApprovalError:
                return None
    channels=re.fullmatch(r"(?:bitte )?stelle (.+) auf (rgbww|rgbw) ([0-9, ]+)",phrase) or re.fullmatch(r"(?:please )?set (.+) to (rgbww|rgbw) ([0-9, ]+)",phrase)
    if channels:
        try:
            return (channels[1],channels[2],canonical(channels[2],channels[3]))
        except ApprovalError:
            return None
    patterns=[
        (r"(?:bitte )?stelle (.+) auf (.+)","color"),
        (r"(?:please )?set (.+) to (.+)","color"),
        (r"(?:bitte )?setze (.+) auf rgb ([0-9]{1,3}\s*,\s*[0-9]{1,3}\s*,\s*[0-9]{1,3})","rgb"),
        (r"(?:please )?set (.+) to rgb ([0-9]{1,3}\s*,\s*[0-9]{1,3}\s*,\s*[0-9]{1,3})","rgb"),
        (r"(?:bitte )?stelle (.+) auf rgb ([0-9]{1,3}\s*,\s*[0-9]{1,3}\s*,\s*[0-9]{1,3})","rgb"),
        (r"(?:bitte )?(?:stelle|setze) (.+) auf (?:den |einen )?effekt (.+)","effect"),
        (r"(?:please )?set (.+) to (?:the )?effect (.+)","effect"),
        (r"(?:bitte )?dimme (.+) um ([0-9]{1,3}) prozent dunkler","down"),
        (r"(?:bitte )?mache (.+) um ([0-9]{1,3}) prozent heller","up"),
        (r"(?:please )?dim (.+) by ([0-9]{1,3}) percent","down"),
        (r"(?:please )?brighten (.+) by ([0-9]{1,3}) percent","up"),
        (r"(?:bitte )?schalte (.+) um","toggle"),
        (r"(?:please )?toggle (.+)","toggle"),
        (r"(?:bitte )?lasse (.+) (kurz|lang) blinken","flash"),
        (r"(?:please )?flash (.+) (short|long)","flash"),
    ]
    for pattern,op in patterns:
        m=re.fullmatch(pattern,phrase)
        if not m:
            continue
        if op=="toggle":
            return (m[1],op)
        value=m[2]
        if op=="color":
            whites={"warmweiss":2700,"warm white":2700,"neutralweiss":4000,"neutral white":4000,
                    "kaltweiss":6000,"cool white":6000}
            if value in whites:
                return (m[1],"kelvin",whites[value])
            if DE.get(value,value) not in NAMED_RGB:
                continue
        if op in ("up","down"):
            return (m[1],"brightness_step",int(value)*(1 if op=="up" else -1))
        if op=="flash":
            value={"kurz":"short","lang":"long"}.get(value,value)
        try:
            return (m[1],op,canonical(op,value))
        except ApprovalError:
            return None
    return None

def components(op,value):
    if op=="on_settings":
        kind,raw=value.split(";",1)
        return (("on",None),)+components(kind,int(raw) if kind in ("brightness","kelvin") else raw)
    if op=="combined":
        b,c,v=value.split(";")
        return (("brightness",int(b)),(c,int(v) if c=="kelvin" else v))
    return ((op,value),)


def extra_phrases(label,op,value):
    if op=="on_settings":
        kind,raw=value.split(";",1)
        v=int(raw) if kind in ("brightness","kelvin") else raw
        if kind=="combined":
            d,e=extra_phrases(label,kind,v)
            d=d.split(" auf ",1)[1]; e=e.split(" to ",1)[1]
        else:
            d=f"{v} Prozent" if kind=="brightness" else f"{v} Kelvin" if kind=="kelvin" else str(v) if kind=="color" else f"{kind.upper()} {v}"
            e=f"{v} percent" if kind=="brightness" else f"{v} kelvin" if kind=="kelvin" else EN.get(v,v) if kind=="color" else f"{kind.upper()} {v}"
        return f"Schalte {label} mit {d} ein",f"Turn {label} on with {e}"
    if op=="combined":
        (_,b),(c,v)=components(op,value)
        suffix_de=f"{v} Kelvin" if c=="kelvin" else str(v) if c=="color" else f"{c.upper()} {v}"
        suffix_en=f"{v} kelvin" if c=="kelvin" else EN.get(v,v) if c=="color" else f"{c.upper()} {v}"
        return f"Stelle {label} auf {b} Prozent und {suffix_de}",f"Set {label} to {b} percent and {suffix_en}"
    if op in ("rgbw","rgbww"):
        return f"Stelle {label} auf {op.upper()} {value}",f"Set {label} to {op.upper()} {value}"
    if op=="toggle":
        return f"Schalte {label} um",f"Toggle {label}"
    if op=="brightness_step":
        return (f"Mache {label} um {value} Prozent heller" if value>0 else f"Dimme {label} um {-value} Prozent dunkler",
                f"Brighten {label} by {value} percent" if value>0 else f"Dim {label} by {-value} percent")
    if op=="rgb":
        return f"Stelle {label} auf RGB {value}",f"Set {label} to RGB {value}"
    if op=="effect":
        return f"Stelle {label} auf Effekt {value}",f"Set {label} to effect {value}"
    if op=="flash":
        return f"Lasse {label} {'kurz' if value=='short' else 'lang'} blinken",f"Flash {label} {value}"
    raise ApprovalError("Unsupported action")

def relative_target(state,step):
    b=state.attributes.get("brightness")
    if type(b) not in (int,float) or not 1<=b<=255:
        raise ApprovalError("Invalid starting brightness")
    return min(100,max(1,round(b*100/255)+step))
