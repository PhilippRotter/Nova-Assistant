"""Compile local camera profiles into bounded, ordinary read rules.

No request, model output or remote event can create a camera/class entitlement.
All compiled variants use the existing registry-bound execution checks.
"""
import re
from .frigate_scope import FRIGATE_LABELS
from .history_query import words

MAX_COMPILED_RULES=240
OBJECTS={
    "person":("Person","eine Person","Personen"),
    "car":("Fahrzeug","ein Fahrzeug","Fahrzeuge"),
    "dog":("Hund","einen Hund","Hunde"),
    "cat":("Katze","eine Katze","Katzen"),
    "bicycle":("Fahrrad","ein Fahrrad","Fahrräder"),
    "motorcycle":("Motorrad","ein Motorrad","Motorräder"),
    "truck":("Lkw","einen Lkw","Lkw"),
    "bus":("Bus","einen Bus","Busse"),
}
PERIODS={
    "today":("heute","heute"),
    "yesterday":("gestern","gestern"),
    "last24h":("in den letzten 24 Stunden","letzten 24 stunden"),
}

def compile_profiles(raw):
    """Return concrete rules and trusted origin location for each generated ID."""
    compiled=[]
    origins={}
    raw_ids=set()
    for row in raw:
        if not isinstance(row,dict) or not isinstance(row.get("id"),str) or row["id"] in raw_ids:
            raise ValueError("Invalid or duplicate stored rule")
        raw_ids.add(row["id"])
    for row in raw:
        if "frigate_profile" not in row:
            compiled.append(row)
            continue
        p=row["frigate_profile"]
        if (set(row)-{"id","label","module","operation","entities","camera_name","enabled","users","frigate_profile"}
                or row.get("module")!="security" or row.get("operation")!="frigate_events"
                or not re.fullmatch(r"[a-z][a-z0-9_]{0,27}",row["id"])
                or not isinstance(p,dict) or set(p)!={"location","location_phrase","labels","periods"}):
            raise ValueError("Invalid Frigate profile fields")
        loc,phrase=p["location"],p["location_phrase"]
        if (not isinstance(loc,str) or not re.fullmatch(r"[\w]+(?:[ -][\w]+)*",loc) or not 1<=len(loc)<=32
                or not isinstance(phrase,str) or not re.fullmatch(r"[\w]+(?:[ -][\w]+)*",phrase)
                or len(phrase)>40 or " "+" ".join(words(loc))+" " not in " "+" ".join(words(phrase))+" "):
            raise ValueError("Invalid Frigate location")
        label=row.get("label")
        if not isinstance(label,str) or not label.strip() or len(label)>55:
            raise ValueError("Invalid Frigate profile name")
        classes,periods=p["labels"],p["periods"]
        if (not isinstance(classes,list) or not classes or len(classes)>len(FRIGATE_LABELS)
                or any(not isinstance(x,str) or x not in FRIGATE_LABELS for x in classes)
                or len(set(classes))!=len(classes)
                or not isinstance(periods,list) or not periods or len(periods)>len(PERIODS)
                or any(not isinstance(x,str) or x not in PERIODS for x in periods)
                or len(set(periods))!=len(periods)):
            raise ValueError("Invalid Frigate profile classes or periods")
        for cls in classes:
            noun,article,plural=OBJECTS[cls]
            for period in periods:
                when,term=PERIODS[period]
                rid=f'{row["id"]}_{cls}_{period}'
                if rid in raw_ids or rid in origins:
                    raise ValueError("Frigate variant ID collision")
                origins[rid]=" ".join(words(loc))
                aliases=[f"Wann hat Frigate {when} zuletzt {article} {phrase} erkannt",
                         f"Gab es {when} {plural} {phrase} laut Frigate",
                         f"Wann wurde {when} zuletzt {article} {phrase} erkannt"]
                # Preserve all fitting natural phrases without truncating them.
                topics=[[loc.casefold(),word,term] for word in dict.fromkeys((noun.casefold(),plural.casefold()))]
                compiled.append({**{k:v for k,v in row.items() if k!="frigate_profile"},
                                 "id":rid,"label":f"{label} – {noun}, {when}",
                                 "event_label":cls,"period":period,
                                 "aliases":[a for a in aliases if len(a)<=100],
                                 "module_topics":topics})
    if len(compiled)>MAX_COMPILED_RULES:
        raise ValueError("Too many compiled rules")
    return compiled,origins

def profile_request_safe(text,rule):
    """Only explicit latest-event or existence questions, never counts/identity."""
    bag=set(words(text))
    classes={cls for cls,(noun,_,plural) in OBJECTS.items()
             if bag.intersection({noun.casefold(),plural.casefold()})}
    if classes!={rule.event_label}:
        return False
    if bag.intersection({"und","oder","and","or","nicht","kein","keine","keinen","wie viele","wieviele","anzahl",
                         "wer","welche","welcher","welches","kennzeichen","gesicht","bild","bilder","video",
                         "lösche","löschen","aufnahme","aufnahmen","count","who","which","image","images"}):
        return False
    if ";" in text or re.search(r"\bwie\s+viel(?:e)?\b",text.casefold()):
        return False
    return bool(bag.intersection({"wann","gab","war","waren","zuletzt","wurde","wurden","erkannt"}))
