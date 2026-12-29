"""Pure, independently testable routing and configuration policy.

Model output is untrusted. No arbitrary service, template or entity ID may
come from a model response. Rules are authored by an administrator.
"""
from dataclasses import dataclass
import json
import math
import re
from urllib.parse import urlsplit
from .data_quality import Quality, QualityError, parse_quality, quality_entities, UNITS
from .history_query import HistoryPhrase, parse_phrases, parse_topics, words, match_history

MAX_RULES = 120
MAX_SOURCES = 5
MODULES = frozenset({"energy", "heating", "vehicle", "lighting", "media", "daily", "security", "aquarium", "system"})
MODULE_READ_OPS = frozenset({"read", "sum", "balance", "forecast", "list", "events", "frigate_events"})
from .frigate_scope import FRIGATE_LABELS
from .frigate_profiles import compile_profiles, profile_request_safe
MODULE_EXTRA_DOMAINS = frozenset({"switch", "number", "input_number", "input_boolean", "select", "cover", "vacuum", "water_heater", "time"})
READ_DOMAINS = {"sensor", "binary_sensor", "light", "climate", "media_player", "weather", "todo", "calendar", "camera", "timer", "event", "scene", "script", "automation"}
SWITCH_OPS = frozenset({"switch_on","switch_off"})
RELAY_OPS = frozenset({"relay_on","relay_off"})
VACUUM_OPS = {"vacuum_start":"start","vacuum_pause":"pause","vacuum_dock":"return_to_base"}
SHOPPING_OPS = frozenset({"shopping_add","shopping_complete","shopping_remove"})
DEVICE_TYPE_PREVIEWS = {
    "select_preview":"select","number_preview":"number","time_preview":"time",
    "button_preview":"button","cover_open_preview":"cover","cover_close_preview":"cover",
}
DEVICE_CHANGE_DOMAINS = {
    "media_resume":"media_player","media_next_track":"media_player","media_previous_track":"media_player",
    "timer_pause":"timer","timer_resume":"timer",
    **dict.fromkeys(RELAY_OPS,"switch"), **dict.fromkeys(VACUUM_OPS,"vacuum"),
    **dict.fromkeys(SHOPPING_OPS,"todo"), **DEVICE_TYPE_PREVIEWS,
}
DEVICE_READ_DOMAINS = {
    "switch_status":"switch","media_status":"media_player","media_volume_status":"media_player",
    "timer_remaining":"timer","climate_temperature":"climate","climate_status":"climate",
    "relay_status":"switch","vacuum_status":"vacuum","shopping_status":"todo","tv_status":"media_player",
}
DEVICE_PREVIEW_OPS = frozenset({"climate_setpoint_preview","media_resume","media_next_track","media_previous_track"}) | DEVICE_TYPE_PREVIEWS.keys()
SCOPED_ONLY_OPS = SWITCH_OPS | DEVICE_CHANGE_DOMAINS.keys() | DEVICE_READ_DOMAINS.keys() | DEVICE_PREVIEW_OPS
DEVICE_COMMAND_OPS = SCOPED_ONLY_OPS | {"volume","media_play","media_pause","timer_start","timer_cancel"}
OPS = DEVICE_COMMAND_OPS | {"read","sum","balance","forecast","list","events","on","off","brightness",
                            "temperature","dim_relative","todo_add","routine","frigate_events"}
CONTROL_OPS = SWITCH_OPS | DEVICE_CHANGE_DOMAINS.keys() | DEVICE_PREVIEW_OPS | {
    "on","off","brightness","volume","temperature","dim_relative","media_play","media_pause",
    "timer_start","timer_cancel","todo_add","routine"}
CONTROL_DOMAINS = {"switch_on":{"switch"}, "switch_off":{"switch"}, "on":{"light"}, "off":{"light"},
    "brightness":{"light"}, "volume":{"media_player"}, "temperature":{"climate"}, "dim_relative":{"light"},
    "media_play":{"media_player"}, "media_pause":{"media_player"}, "timer_start":{"timer"},
    "timer_cancel":{"timer"}, "todo_add":{"todo"}, "routine":{"scene","script","automation"},
    "climate_setpoint_preview":{"climate"}, **{op:{domain} for op,domain in DEVICE_CHANGE_DOMAINS.items()}}
ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
ENTITY_RE = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")

class Invalid(ValueError):
    """Invalid configuration or untrusted output."""

@dataclass(frozen=True)
class Rule:
    id: str
    label: str
    aliases: tuple[str, ...]
    operation: str
    entities: tuple[str, ...]
    unit: str = ""
    factor: float = 1.0
    decimals: int = 1
    attribute: str = ""
    period: str = "tomorrow"
    enabled: bool = True
    commands: tuple[str, ...] = ()
    users: tuple[str, ...] = ()
    max_age: int = 0
    verify_states: tuple[str,...] = ()
    camera_name: str = ""
    event_label: str = ""
    response_template: str = ""
    fast_aliases: tuple[str, ...] = ()
    quality: Quality | None = None
    operand_quality: tuple[Quality,...] = ()
    max_skew_seconds: int = 0
    history_sources: tuple[str,...] = ()
    history_phrases: tuple[HistoryPhrase,...] = ()
    history_topics: tuple[tuple[str,...],...] = ()
    module: str = ""
    module_topics: tuple[tuple[str,...],...] = ()
    state_labels: tuple[tuple[str,str],...] = ()
    profile_location: str = ""

    @property
    def required_entities(self):
        profiles=(self.quality,) if self.quality else self.operand_quality
        return tuple(dict.fromkeys((*self.entities,*(e for q in profiles for e in quality_entities(q)),*self.history_sources)))

def finite(value):
    if isinstance(value, bool):
        raise Invalid("Boolean is not a number")
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError) as err:
        raise Invalid("Invalid number") from err
    if not math.isfinite(n):
        raise Invalid("Non-finite number")
    return n

def validate_url(value):
    if not isinstance(value, str) or len(value) > 400:
        raise Invalid("Invalid Ollama URL")
    url = urlsplit(value)
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise Invalid("Use HTTP(S) URL without credentials or query")
    return value.rstrip("/")

def bounded_text(value, limit, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise Invalid("Invalid text")
    return value.strip()

def parse_rules(raw):
    if not isinstance(raw, list) or len(raw) > MAX_RULES:
        raise Invalid(f"Rules must be a list of at most {MAX_RULES} entries")
    try:
        raw,origins=compile_profiles(raw)
    except ValueError as err:
        raise Invalid("Invalid compact Frigate profile") from err
    output, ids = [], set()
    for item in raw:
        if not isinstance(item, dict):
            raise Invalid("Rule must be an object")
        rid = item.get("id")
        if not isinstance(rid, str) or not ID_RE.fullmatch(rid) or rid in ids or rid in {"unknown", "knowledge"}:
            raise Invalid("Invalid or duplicate rule ID")
        ids.add(rid)
        label = bounded_text(item.get("label"), 100, True)
        aliases = item.get("aliases", [])
        if not isinstance(aliases, list) or len(aliases) > 12:
            raise Invalid("Invalid aliases")
        aliases = tuple(bounded_text(a, 100, True) for a in aliases)
        op = item.get("operation", "read")
        if not isinstance(op, str) or op not in OPS:
            raise Invalid("Unknown operation")
        module = item.get("module", "")
        if not isinstance(module, str) or (module and (module not in MODULES or op not in MODULE_READ_OPS)):
            raise Invalid("Invalid read-only module")
        try:
            module_topics = parse_topics(item.get("module_topics", []))
        except QualityError as err:
            raise Invalid("Invalid module topics") from err
        if module_topics and not module:
            raise Invalid("Module topics require a read-only module")
        fast_aliases = item.get("fast_aliases", [])
        if not isinstance(fast_aliases, list) or len(fast_aliases) > 24:
            raise Invalid("Invalid fast aliases")
        fast_aliases = tuple(bounded_text(a, 100, True) for a in fast_aliases)
        if fast_aliases and op in CONTROL_OPS | DEVICE_READ_DOMAINS.keys():
            raise Invalid("Fast aliases are read-only")
        entities = item.get("entities")
        if not isinstance(entities, list) or not 1 <= len(entities) <= MAX_SOURCES:
            raise Invalid("Choose one to five entities")
        domains=READ_DOMAINS | MODULE_EXTRA_DOMAINS if module else READ_DOMAINS
        if op in DEVICE_READ_DOMAINS:
            domains={DEVICE_READ_DOMAINS[op]}
        elif op in CONTROL_DOMAINS and op in SCOPED_ONLY_OPS:
            domains=CONTROL_DOMAINS[op]
        if any(not isinstance(e,str) or not ENTITY_RE.fullmatch(e) or e.split(".")[0] not in domains for e in entities):
            raise Invalid("Unsupported entity")
        if len(set(entities)) != len(entities):
            raise Invalid("Duplicate sources")
        domain = entities[0].split(".")[0]
        if op not in {"sum", "balance", "routine"} and len(entities) != 1:
            raise Invalid("Operation requires one entity")
        if op in {"sum", "balance"} and (len(entities) < 2 or any(not e.startswith("sensor.") for e in entities)):
            raise Invalid("Calculation requires sensors")
        if op == "balance" and len(entities) != 3:
            raise Invalid("Balance requires import, production, export")
        if op in CONTROL_OPS and domain not in CONTROL_DOMAINS[op]:
            raise Invalid("Operation not allowed for domain")
        if op in {"forecast", "list", "events", "frigate_events"} and domain != {"forecast":"weather", "list":"todo", "events":"calendar", "frigate_events":"camera"}[op]:
            raise Invalid("Wrong read service domain")
        unit = bounded_text(item.get("unit", ""), 40)
        factor = finite(item.get("factor", 1))
        if abs(factor) > 10000:
            raise Invalid("Factor out of range")
        decimals = item.get("decimals", 1)
        if type(decimals) is not int or not 0 <= decimals <= 4:
            raise Invalid("Decimals must be 0–4")
        attribute = bounded_text(item.get("attribute", ""), 50)
        # Only selected non-sensitive state attributes; never access camera streams, tokens or URLs.
        if attribute not in {"", "temperature", "current_temperature", "brightness", "volume_level", "humidity", "battery_level", "hvac_action", "event_type"}:
            raise Invalid("Unsupported attribute")
        period = item.get("period", "last24h" if op=="frigate_events" else "next24h" if op=="events" else "tomorrow")
        allowed_periods={"today","tomorrow","next24h","next7d"} if op=="events" else {"today","yesterday","last24h"} if op=="frigate_events" else {"today","tomorrow"}
        if period not in allowed_periods:
            raise Invalid("Invalid period")
        enabled = item.get("enabled", True)
        if type(enabled) is not bool:
            raise Invalid("Invalid enabled flag")
        commands = item.get("commands", [])
        if not isinstance(commands, list) or len(commands) > 20:
            raise Invalid("Invalid command phrases")
        commands = tuple(bounded_text(c, 160, True) for c in commands)
        if op in CONTROL_OPS | DEVICE_READ_DOMAINS.keys() and not commands:
            raise Invalid("Write rules require explicit command phrases")
        users = item.get("users", [])
        if not isinstance(users,list) or len(users)>50:
            raise Invalid("Invalid user allowlist")
        users = tuple(bounded_text(u,100,True) for u in users)
        max_age = item.get("max_age",0)
        if type(max_age) is not int or not 0<=max_age<=604800:
            raise Invalid("Invalid maximum state age")
        if op == "dim_relative" and not 1<=abs(factor)<=25:
            raise Invalid("Relative dimming step must be 1–25 percentage points")
        if op == "timer_start" and factor not in {1,60,3600}:
            raise Invalid("Timer factor must convert seconds, minutes or hours")
        verify_states=item.get("verify_states",[])
        if not isinstance(verify_states,list) or len(verify_states)>4:
            raise Invalid("Invalid verification states")
        verify_states=tuple(bounded_text(v,80,True) for v in verify_states)
        if op=="routine":
            if len(entities)<2 or len(verify_states)!=len(entities)-1 or any(e.split(".")[0] not in {"sensor","binary_sensor","light","climate","media_player","timer"} for e in entities[1:]) or any(v in {"unknown","unavailable"} for v in verify_states):
                raise Invalid("Routine requires explicitly defined readable verification targets and valid expected states")
        camera=bounded_text(item.get("camera_name",""),80)
        event_label=bounded_text(item.get("event_label",""),40)
        if op=="frigate_events":
            if not re.fullmatch(r"[a-zA-Z0-9_-]+",camera) or camera.lower()=="all" or (event_label and (event_label.lower()=="all" or not re.fullmatch(r"[a-zA-Z0-9_-]+",event_label))):
                raise Invalid("Choose one explicit Frigate camera and optional object label")
        if module and op=="frigate_events" and (module!="security" or event_label not in FRIGATE_LABELS):
            raise Invalid("Security module requires one explicit supported Frigate object class")
        response_template=bounded_text(item.get("response_template",""),500)
        if response_template:
            if op not in {"read","sum","balance"} or any(ch in re.sub(r"\{(?:label|value|unit|timestamp)\}","",response_template) for ch in "{}"):
                raise Invalid("Only fixed placeholders {label}, {value}, {unit}, {timestamp} are allowed for read templates")
            if "{value}" not in response_template:
                raise Invalid("Read template must include the measured value")
        quality=None
        if item.get("quality") is not None:
            if op!="read" or attribute or factor!=1 or max_age or response_template:
                raise Invalid("Quality profiles require a numeric read without legacy conversion or timestamp template")
            try:
                quality=parse_quality(item["quality"],entities[0])
            except QualityError as err:
                raise Invalid("Invalid data quality profile") from err
        operands=()
        skew=item.get("max_skew_seconds",0)
        if type(skew) is not int or not 0<=skew<=600:
            raise Invalid("Invalid source time skew")
        if item.get("operand_quality") is not None:
            rows=item["operand_quality"]
            if (op not in {"sum","balance"} or quality or attribute or factor!=1 or max_age or response_template or
                not isinstance(rows,list) or len(rows)!=len(entities) or not skew):
                raise Invalid("Quality operands require a bounded sum or balance")
            try:
                operands=tuple(parse_quality(row,eid) for row,eid in zip(rows,entities))
            except QualityError as err:
                raise Invalid("Invalid operand quality profile") from err
            if any(q is None for q in operands):
                raise Invalid("Every operand requires a quality profile")
            if len({q.unit for q in operands})!=1 or UNITS[operands[0].unit][0] not in ({"power"} if op=="balance" else {"power","energy"}):
                raise Invalid("Calculation requires matching additive units")
            source_ids=[s.entity_id for q in operands for s in q.sources]
            if len(set(source_ids))!=len(source_ids):
                raise Invalid("Duplicate calculation sources")
            if any(q.pv_missing_zero and (op!="balance" or i!=1) for i,q in enumerate(operands)):
                raise Invalid("PV zero policy only allowed for production operand")
            if op=="balance" and any(q.minimum<0 for q in operands):
                raise Invalid("Power balance operands must be nonnegative")
        elif skew:
            raise Invalid("Source time skew requires operand quality")
        history=item.get("history_sources",[])
        if (not isinstance(history,list) or len(history)>3 or
            any(not isinstance(e,str) or not ENTITY_RE.fullmatch(e) or not e.startswith("sensor.") for e in history) or
            len(set(history))!=len(history)):
            raise Invalid("Invalid history sources")
        if history and (attribute or op not in {"read","balance"} or len(history)!=(3 if op=="balance" else 1)):
            raise Invalid("History sources require one numeric read or three balance operands")
        try:
            phrases=parse_phrases(item.get("history_phrases",[]))
            topics=parse_topics(item.get("history_topics",[]))
            if topics and not phrases:
                raise QualityError("history_topics_require_phrases")
        except QualityError as err:
            raise Invalid("Invalid historical question patterns") from err
        if phrases and (op not in {"read","balance"} or attribute or
                any(looks_like_read_command(p.phrase.replace("{period}","gestern")) or
                    (p.aggregation=="energy" and not history) or
                    (p.aggregation!="energy" and (op!="read" or not entities[0].startswith("sensor.")))
                    for p in phrases)):
            raise Invalid("Historical questions require approved read sources")
        state_labels=item.get("state_labels",{})
        if not isinstance(state_labels,dict) or len(state_labels)>16:
            raise Invalid("Invalid module state labels")
        if state_labels and (not module or op!="read" or quality or attribute or factor!=1 or unit or
                domain not in {"sensor","binary_sensor","light","switch","input_boolean","media_player","select","cover","vacuum","climate","water_heater"}):
            raise Invalid("State labels require a scalar module state read")
        if any(not isinstance(k,str) or not k or len(k)>80 or k in {"unknown","unavailable"} or not k.isprintable()
               or not isinstance(v,str) or not v.strip() or len(v)>100 or not v.isprintable()
               for k,v in state_labels.items()):
            raise Invalid("Invalid module state label")
        output.append(Rule(rid,label,aliases,op,tuple(entities),unit,factor,decimals,attribute,period,enabled,commands,users,max_age,verify_states,camera,event_label,response_template,fast_aliases,quality,operands,skew,tuple(history),phrases,topics,module,module_topics,tuple(sorted(state_labels.items())),origins.get(rid,"")))
    return output

def schema(ids, limit):
    return {"type":"object","properties":{"routes":{"type":"array","minItems":1,"maxItems":limit,"items":{"type":"object","properties":{"id":{"type":"string","enum":[*ids,"unknown","knowledge"]},"value":{"type":["number","string","null"]}},"required":["id","value"],"additionalProperties":False}}},"required":["routes"],"additionalProperties":False}

def parse_plan(raw, rules, limit=3):
    if not isinstance(raw, str) or len(raw) > 4096:
        raise Invalid("Invalid model response")
    try:
        obj = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(Invalid("Non-finite JSON")))
    except (ValueError, TypeError) as err:
        raise Invalid("Invalid JSON") from err
    if not isinstance(obj, dict) or set(obj) != {"routes"}:
        raise Invalid("Unexpected model output")
    routes = obj["routes"]
    if not isinstance(routes, list) or not 1 <= len(routes) <= limit:
        raise Invalid("Invalid route count")
    result, seen = [], set()
    for item in routes:
        if not isinstance(item,dict) or set(item) != {"id","value"}:
            raise Invalid("Unexpected route fields")
        rid, value = item["id"], item["value"]
        if not isinstance(rid,str) or rid in seen:
            raise Invalid("Duplicate or invalid route")
        seen.add(rid)
        if rid in {"unknown","knowledge"}:
            if len(routes) != 1 or value is not None:
                raise Invalid("Fallback must stand alone")
        elif rid not in rules:
            raise Invalid("Unknown route")
        else:
            op = rules[rid].operation
            if op in {"brightness","volume","temperature","timer_start"}:
                if type(value) not in {int,float}:
                    raise Invalid("Numeric value required")
                value = finite(value)
                lo, hi = {"brightness":(1,100),"volume":(0,100),"temperature":(10,30),"timer_start":(1,86400/rules[rid].factor)}[op]
                if not lo <= value <= hi:
                    raise Invalid("Value outside permitted bounds")
            elif op == "todo_add":
                value = bounded_text(value,160,True)
                if any(ord(c)<32 for c in value):
                    raise Invalid("Control characters in item")
            elif value is not None:
                raise Invalid("Unexpected value")
        result.append((rid,value))
    return result

def calculate(rule, values):
    if any(v is None or v in ("unknown","unavailable","") for v in values):
        raise Invalid("Unavailable data")
    if rule.operation in {"sum","balance"}:
        numbers = [finite(v) for v in values]
        v = sum(numbers) if rule.operation == "sum" else numbers[0]+numbers[1]-numbers[2]
        if rule.operation == "balance" and v < 0:
            raise Invalid("Inconsistent power balance")
    else:
        v = values[0]
    try:
        number = finite(v)
    except Invalid:
        if rule.operation != "read" or rule.factor != 1 or str(v).strip().lower() in {"nan","inf","-inf","+inf","infinity","-infinity","+infinity"}:
            raise
        return str(v)[:160]
    n = finite(number * rule.factor)
    return f"{n:.{rule.decimals}f}"

def looks_like_control(text):
    """Recognize leading command verbs, including negated/questioned commands."""
    t=text.casefold().strip()
    return bool(re.match(r"^(bitte\s+|please\s+)?(schalte|mach|mache|setze|stelle|dimme|ändere|füge|packe|starte|pausiere|stoppe|beende|wechsle|springe|resume|turn|set|dim|switch|add|start|pause|stop|cancel|play)\b",t))

def looks_like_read_command(text):
    """Conservative read/learning guard, not a grant of write permission."""
    t=text.casefold().strip()
    if looks_like_control(text):
        return True
    # Colloquial German imperatives omitted by the original write grammar.
    verbs=r"(?:stell(?:e)?|schalt(?:e)?|setz(?:e)?|dimm(?:e)?|änder(?:e)?|füg(?:e)?|pack(?:e)?|start(?:e)?|pausier(?:e)?|stopp(?:e)?|beend(?:e)?|erhöh(?:e)?|senk(?:e)?|öffn(?:e)?|schließ(?:e)?|lösch(?:e)?|aktivier(?:e)?|deaktivier(?:e)?|regel(?:e)?|fahr(?:e)?|dreh(?:e)?|häng(?:e)?|leg(?:e)?|entfern(?:e)?|reset|open|close|increase|decrease|delete|enable|disable)"
    if re.match(r"^(?:(?:bitte|please)\s+)*"+verbs+r"\b",t):
        return True
    # Polite requests can be phrased as questions. Do not treat them as reads.
    if re.match(r"^(?:(?:bitte|please)\s+)?(?:kannst|könntest|würdest|können|could|can|would)\s+(?:du|sie|you)\b",t):
        return bool(re.search(r"\b(?:"+verbs+r"|stellen|schalten|setzen|dimmen|ändern|hinzufügen|starten|stoppen|pausieren|beenden|erhöhen|senken|öffnen|schließen|löschen|aktivieren|deaktivieren|einschalten|ausschalten|entfernen|turn|set|switch|add|play)\b",t))
    return False

def explicit_control(text, *, scoped=False):
    """Conservative guard, not a proof of semantic correctness."""
    t = text.casefold().strip()
    if "?" in t or re.search(r"\b(nicht|don't|do not|never|ob|whether|if|wenn|würde|könnte)\b",t):
        return False
    return looks_like_control(t) or (scoped and bool(
        re.match(r"(?:fahre|schicke|erledige|markiere|drücke|öffne|schließe)\b",t)))

def command_matches(text, rule, value):
    """Match an explicitly approved whole command, with one optional numeric slot.

    This is a second, deterministic gate on all writes, independent of the model.
    Use {value} for the numeric parameter (one occurrence).
    """
    if not explicit_control(text):
        return False
    normal = lambda s: " ".join(s.casefold().strip().rstrip(".!").split())
    utterance = normal(text)
    for command in rule.commands:
        pattern = normal(command)
        if "{value}" in pattern:
            if pattern.count("{value}") != 1 or value is None:
                continue
            regex = re.escape(pattern).replace(re.escape("{value}"), r"([0-9]{1,3}(?:[.,][0-9]{1,2})?)")
            match = re.fullmatch(regex,utterance)
            if match and finite(match.group(1).replace(",",".")) == value:
                return True
        elif "{text}" in pattern:
            if pattern.count("{text}") != 1 or not isinstance(value,str):
                continue
            regex = re.escape(pattern).replace(re.escape("{text}"), r"(.{1,160})")
            match = re.fullmatch(regex,utterance)
            if match and normal(match.group(1)) == normal(value):
                return True
        elif value is None and utterance == pattern:
            return True
    return False

def approved_clauses(text,plan,rules):
    """Prevalidate every write against an exact, ordered administrator phrase.

    Multiple writes must be separated by a clear conjunction. No implicit
    rollback: the caller stops after the first failed/unverified action.
    """
    if len(plan)==1:
        clauses=[text]
    else:
        clauses=re.split(r"\s+(?:und dann|and then|anschließend|danach|dann|then|und|and)\s+|\s*;\s*",text,flags=re.IGNORECASE)
    if len(clauses)!=len(plan):
        raise Invalid("Every action needs a distinct clause")
    for c,(rid,value) in zip(clauses,plan):
        rule=rules[rid]
        if rule.operation in CONTROL_OPS:
            matches=[r.id for r in rules.values() if r.operation in CONTROL_OPS and command_matches(c,r,value)]
            if matches!=[rid]:
                raise Invalid("Every action needs an unambiguous approved command")
        elif explicit_control(c):
            raise Invalid("Read clause appears to request an action")
    return clauses

CONFIRMABLE_OPS={"on","off","brightness","dim_relative","volume","temperature","media_play","media_pause"}

def confirmation_answer(text):
    # STT may repeat the same short answer or insert punctuation. Only
    # identical explicit answers are accepted; never mixed yes/no or new actions.
    if not isinstance(text,str) or not 1<=len(text)<=80 or not all(c.isprintable() for c in text):
        return None
    if "?" in text:
        return None
    normalized=" ".join(re.sub(r"[,.!]"," ",text.casefold()).split())
    if normalized in {"ja","yes","ja bitte","yes please","bestätigen","confirm"} or re.fullmatch(r"(?:ja(?: ja){1,2}|yes(?: yes){1,2})(?: bitte| please)?",normalized):
        return True
    if normalized in {"nein","no","abbrechen","cancel","nein danke","no thanks"} or re.fullmatch(r"(?:nein(?: nein){1,2}|no(?: no){1,2})(?: danke| thanks)?",normalized):
        return False
    return None

def knowledge_safe(text):
    # A conservative extra guard against treating clearly household/live requests as general knowledge.
    return not re.search(r"\b(unser(?:e|en|em|er|es)?|mein(?:e|en|em|er|es)?|bei uns|our|my|at home|gerade|aktuell|momentan|heute|morgen|yesterday|tomorrow|today|currently|right now)\b",text.casefold())

def exact_read(text,rules):
    """Only whole, unique, explicitly authored read aliases; never bypass writes."""
    def norm(s):
        return " ".join(s.casefold().strip().rstrip(".?!").split())
    utterance=norm(text)
    if not utterance or looks_like_read_command(text):
        return None
    matches=[r.id for r in rules.values() if r.operation not in CONTROL_OPS | DEVICE_READ_DOMAINS.keys()
             and utterance in {norm(s) for s in (r.label,*r.aliases,*r.fast_aliases)}]
    if len(matches)>1:
        return [("unknown",None)]
    return [(matches[0],None)] if len(matches)==1 else None

def service_period(normalized):
    """Select one explicit fixed period, refusing contradictory time words."""
    patterns = {
        "today": r"\b(?:heute|today)\b",
        "tomorrow": r"\b(?:morgen|tomorrow|morgigen tag)\b",
        "yesterday": r"\b(?:gestern|yesterday)\b",
        "last24h": r"\b(?:letzte[nr]? 24 stunden|last 24 hours)\b",
        "next24h": r"\b(?:nächste[nr]? 24 stunden|next 24 hours)\b",
        "next7d": r"\b(?:nächste[nr]? (?:7|sieben) tage[n]?|next 7 days)\b",
    }
    matched = [period for period,pattern in patterns.items() if re.search(pattern, normalized)]
    if len(matched)!=1 or re.search(r"\b(?:vorgestern|übermorgen|damals|früher|letzte woche|letzten monat|nächste woche|nächsten monat|last week|next week)\b",normalized):
        return None
    if re.search(r"\b(?:seit|zwischen|bis|since|between|until|uhr)\b",normalized):
        return None
    if re.search(r"\b\d+\b", re.sub(r"\b(?:24 stunden|24 hours|7 tage[n]?|7 days)\b","",normalized)):
        return None
    return matched[0]


# Closed, explicit grammatical equivalents; no fuzzy matching or entity inference.
_MODULE_INFLECTIONS = {"aquariums": "aquarium", "arbeitsspeichers": "arbeitsspeicher"}


def module_topic_ids(text,configured):
    tokens = words(text)
    joined = " " + " ".join(tokens) + " "
    inflected = " " + " ".join(_MODULE_INFLECTIONS.get(t,t) for t in tokens) + " "
    return tuple(r.id for r in configured.values() if r.module and
                 any(all(" " + term + " " in joined or
                         (r.module != "security" and
                          " " + " ".join(_MODULE_INFLECTIONS.get(t,t) for t in term.split()) + " " in inflected)
                         for term in group)
                     for group in r.module_topics))


def module_scope(text, configured):
    """Local, explicit per-rule scope. None = legacy path; () = refuse.

    Include disabled and denied module profiles in the ambiguity check.
    A module is not a permission grant. Whole aliases keep their precedence;
    topic groups narrow a semantic query to exactly one local candidate.
    """
    if not any(r.module for r in configured.values()):
        return None
    direct = exact_read(text, configured)
    if direct:
        rid = direct[0][0]
        if rid == "unknown":
            return ()
        return (rid,) if configured[rid].module else None
    if not isinstance(text, str) or len(text) > 350 or not all(c.isprintable() for c in text):
        return None
    joined = " " + " ".join(words(text)) + " "
    matches = module_topic_ids(text,configured)
    profiles=tuple(r for r in configured.values() if r.profile_location)
    locations={r.profile_location for r in profiles if " "+r.profile_location+" " in joined}
    # Split punctuation for boundary detection only. The actual configured
    # topic matching still uses the original, stricter tokenizer.
    tokens=set(re.findall(r"\w+",text.casefold()))
    frigate_mentioned=bool(profiles) and "frigate" in tokens
    event_terms={"person","personen","fahrzeug","fahrzeuge","erkannt","hund","hunde",
                 "katze","katzen","fahrrad","fahrräder","motorrad","motorräder",
                 "lkw","bus","busse","aufnahme","aufnahmen","ereignis","ereignisse",
                 "kennzeichen","gesicht","gesichter","kamera","kameras","video","videos"}
    if not matches:
        return () if frigate_mentioned or (locations and tokens & event_terms) else None
    if len(matches) != 1:
        return ()
    rule = configured[matches[0]]
    if rule.profile_location and (len(locations)!=1 or not profile_request_safe(text,rule)):
        return ()
    # A current scalar is not a historical measurement or a forecast. Exact
    # administrator phrases and the separate history resolver are authoritative.
    if rule.operation in {"read", "sum", "balance"} and re.search(r"\b(?:gestern|vorgestern|morgen|übermorgen|damals|früher|historisch|durchschnitt(?:lich)?|yesterday|tomorrow|average|letzte[nrms]?|vergangene[nrms]?|last)\b", joined):
        return ()
    # Topic-based fixed-period service reads require exactly one explicit
    # period that agrees with the configured rule. No implicit date selection.
    if rule.operation in {"forecast", "events", "frigate_events"} and service_period(joined) != rule.period:
        return ()
    return matches

def module_aware_history(text, configured, history_rules, now):
    """Preserve historical rules, but do not let generic history hijack a module.

    Exact local module aliases are explicit admin definitions, including denied
    and disabled targets. Topic matches may use history only for their own
    uniquely identified profile, never a competing legacy measurement.
    """
    scope=module_scope(text,configured)
    if scope is None:
        return match_history(text,history_rules,now)
    if exact_read(text,configured) is not None:
        return None
    historical=match_history(text,history_rules,now)
    if historical is None or historical.window is None:
        return None
    if len(scope)==1:
        return historical if historical.route==scope[0] else None
    return historical if module_topic_ids(text,configured)==(historical.route,) else None


def guard_plan(text,plan,rules):
    """A clear imperative must not silently become an unrelated read or knowledge answer."""
    if looks_like_read_command(text) and not explicit_control(text):
        return [("unknown",None)]
    if plan==[("knowledge",None)] and not knowledge_safe(text):
        return [("unknown",None)]
    if explicit_control(text) and not any(rid in rules and rules[rid].operation in CONTROL_OPS for rid,_ in plan):
        return [("unknown",None)]
    return plan

def compact_catalog(rules):
    return [{"id":r.id,"meaning":r.label,**({"aliases":r.aliases} if r.aliases else {}),
             **({"operation":r.operation,"commands":r.commands} if r.operation in CONTROL_OPS else {})}
            for r in rules.values()]
