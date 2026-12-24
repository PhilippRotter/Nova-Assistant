"""Exact administrator-authored historical question patterns; no model-supplied dates."""
import calendar
import re
from dataclasses import dataclass
from datetime import datetime, date, time, timedelta, timezone
from .data_quality import QualityError
from .history_quality import parse_window, Window
from .semantic_numbers import number, normalize_quantities

@dataclass(frozen=True)
class HistoryPhrase:
    phrase: str
    aggregation: str

@dataclass(frozen=True)
class HistoryRequest:
    route: str
    aggregation: str
    window: Window | None

def normalize(text):
    return " ".join(text.casefold().strip().rstrip("?!.,").split())

def parse_phrases(raw):
    if not isinstance(raw,list) or len(raw)>12:
        raise QualityError("invalid_history_phrases")
    result=[]
    for row in raw:
        if not isinstance(row,dict) or set(row)!={"phrase","aggregation"}:
            raise QualityError("invalid_history_phrase")
        phrase=row["phrase"]
        op=row["aggregation"]
        if (not isinstance(phrase,str) or not 1<=len(phrase)<=160 or
            not all(c.isprintable() for c in phrase) or phrase.count("{period}")!=1 or
            any(c in phrase.replace("{period}","") for c in "{};") or
            op not in ("energy","mean","min","max")):
            raise QualityError("invalid_history_phrase")
        phrase=normalize(phrase)
        if len(phrase.replace("{period}","").strip())<5:
            raise QualityError("invalid_history_phrase")
        result.append(HistoryPhrase(phrase,op))
    if len({x.phrase for x in result})!=len(result):
        raise QualityError("duplicate_history_phrase")
    return tuple(result)

def period_window(text,now):
    if now.tzinfo is None:
        raise QualityError("timezone_required")
    d=now.date()
    def midnight(day):
        return datetime.combine(day,time.min,now.tzinfo)
    def months_back(day,n):
        y,m=divmod(day.year*12+day.month-1-n,12)
        return date(y,m+1,min(day.day,calendar.monthrange(y,m+1)[1]))
    def local_clock(value):
        naive=datetime.strptime(value,"%d.%m.%Y %H:%M")
        candidates=[]
        for fold in (0,1):
            t=naive.replace(tzinfo=now.tzinfo,fold=fold)
            if t.astimezone(timezone.utc).astimezone(now.tzinfo).replace(tzinfo=None)==naive:
                candidates.append(t)
        if len({t.timestamp() for t in candidates})!=1:
            raise QualityError("ambiguous_local_time")
        return candidates[0]
    end=now
    # Reuse the unit-bound quantity layer; date/time and signed or
    # fractional values remain untouched. Existing history bounds still apply.
    units={"stunden","tagen","tage","wochen","monaten","monate","jahren","jahre","hours","days","weeks","months","years"}
    text=normalize_quantities(text,units)
    def spoken(m):
        n=number(m[1])
        return (str(n) if n is not None else m[1])+" "+m[2]
    text=re.sub(r"(?<![\w.,+\-])([a-zäöüß]+) ("+"|".join(sorted(units))+r")(?!\w)",spoken,text)
    text=text.replace("in den vergangenen ","in den letzten ").replace("vergangene woche","letzte woche").replace("vergangenen monat","letzten monat").replace("vergangenes jahr","letztes jahr")
    text=text.replace("in der letzten woche","letzte woche").replace("im letzten monat","letzten monat").replace("im letzten jahr","letztes jahr").replace("in dieser woche","diese woche").replace("in diesem monat","diesen monat").replace("in diesem jahr","dieses jahr")
    if text.startswith("seit "):
        base=period_window(text[5:],now)
        return parse_window(base.start.isoformat(),now.isoformat(),now)
    if text in ("heute","today"):
        start=midnight(d)
    elif text in ("gestern","yesterday","vorgestern"):
        days=2 if text=="vorgestern" else 1
        start=midnight(d-timedelta(days=days))
        end=midnight(d-timedelta(days=days-1))
    elif text in ("diese woche","letzte woche","this week","last week"):
        monday=d-timedelta(days=d.weekday())
        previous=text in ("letzte woche","last week")
        start=midnight(monday-timedelta(days=7 if previous else 0))
        if previous: end=midnight(monday)
    elif text in ("diesen monat","letzten monat","this month","last month"):
        first=d.replace(day=1)
        previous=text in ("letzten monat","last month")
        start=midnight(months_back(first,1) if previous else first)
        if previous: end=midnight(first)
    elif text in ("dieses jahr","letztes jahr","this year","last year"):
        first=d.replace(month=1,day=1)
        previous=text in ("letztes jahr","last year")
        start=midnight(first.replace(year=first.year-1) if previous else first)
        if previous: end=midnight(first)
    elif m:=re.fullmatch(r"(?:in den letzten|der letzten|letzte[n]?|last) (\d{1,3}) (stunden|tagen|tage|wochen|monaten|monate|jahren|jahre|hours|days|weeks|months|years)",text):
        n=int(m[1]); unit=m[2]
        if n<1: raise QualityError("invalid_period")
        if unit in ("stunden","hours"):
            start=now.astimezone(timezone.utc)-timedelta(hours=n)
        elif unit in ("tagen","tage","days","wochen","weeks"):
            start=now-timedelta(days=n*(7 if unit in ("wochen","weeks") else 1))
        else:
            day=months_back(d,n*(12 if unit in ("jahren","jahre","years") else 1))
            start=now.replace(year=day.year,month=day.month,day=day.day)
    elif m:=re.fullmatch(r"(?:im|in) (januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember)(?: (20\d{2}))?",text):
        month=("januar","februar","märz","april","mai","juni","juli","august","september","oktober","november","dezember").index(m[1])+1
        year=int(m[2]) if m[2] else d.year-(month>d.month)
        start=midnight(date(year,month,1))
        y,next_month=divmod(year*12+month,12)
        end=min(now,midnight(date(y,next_month+1,1)))
    elif m:=re.fullmatch(r"(?:vom|von|from) (\d{1,2}\.\d{1,2}\.\d{4}) (?:um )?(\d{1,2}:\d{2})(?: uhr)? (?:bis|to) (\d{1,2}\.\d{1,2}\.\d{4}) (?:um )?(\d{1,2}:\d{2})(?: uhr)?",text):
        start=local_clock(m[1]+" "+m[2])
        end=local_clock(m[3]+" "+m[4])
    elif m:=re.fullmatch(r"(?:im jahr|jahr|in) (20\d{2})",text):
        year=int(m[1])
        start=midnight(date(year,1,1));end=min(now,midnight(date(year+1,1,1)))
    elif m:=re.fullmatch(r"(?:am|on) (\d{1,2}\.\d{1,2}\.\d{4})",text):
        day=datetime.strptime(m[1],"%d.%m.%Y").date()
        start=midnight(day);end=min(now,midnight(day+timedelta(days=1)))
    elif m:=re.fullmatch(r"(?:vom|von|from) (\d{1,2}\.\d{1,2}\.\d{4}) (?:bis|to) (\d{1,2}\.\d{1,2}\.\d{4})",text):
        a,b=(datetime.strptime(x,"%d.%m.%Y").date() for x in m.groups())
        if b<a or b>d: raise QualityError("invalid_period")
        start=midnight(a);end=min(now,midnight(b+timedelta(days=1)))
    else:
        raise QualityError("invalid_period")
    return parse_window(start.isoformat(),end.isoformat(),now)

# Flexible but closed vocabulary: topic groups and aggregation choices are admin authored.
# No fuzzy matching or model-generated time/target; unmatched modifiers are rejected.
_FILLER=set("wie viel viele hoch warm kalt war waren ist sind hat haben wurde wurden betrug lag aus wir die der das den dem des es im in am an vom von bis zu für unser unsere unserer unseren unseres meinem bitte mir sag sage nenne zeige kannst du mir und grad gerade durchschnittlich durchschnitt mittelwert durchschnittliche durchschnittlichen mittlere mittleren im durchschnitt minimum minimal mindestens niedrigste niedrigsten tiefste minimale minimalen maximum maximal höchstens höchste höchsten maximale maximalen insgesamt gesamt eigentlich denn noch how much many was were is the a of in on for our we did please tell me average mean minimum maximum total min max".split())
_METRIC={
    "mean":set("durchschnitt durchschnittlich durchschnittliche durchschnittlichen mittlere mittleren mittelwert average mean".split()),
    "min":set("minimum minimal mindestens niedrigste niedrigsten tiefste minimale minimalen min".split()),
    "max":set("maximum maximal höchstens höchste höchsten maximale maximalen max".split()),
}
def words(text):
    return re.findall(r"[\w]+(?:-[\w]+)*",text.casefold())

def parse_topics(raw):
    if not isinstance(raw,list) or len(raw)>12:
        raise QualityError("invalid_history_topics")
    result=[]
    for group in raw:
        if not isinstance(group,list) or not 1<=len(group)<=4:
            raise QualityError("invalid_history_topic")
        row=[]
        for phrase in group:
            if not isinstance(phrase,str) or not 1<=len(phrase)<=60 or not re.fullmatch(r"[\w]+(?:[ -][\w]+)*",phrase):
                raise QualityError("invalid_history_topic")
            row.append(" ".join(words(phrase)))
        if len(set(row))!=len(row):
            raise QualityError("duplicate_history_topic")
        result.append(tuple(row))
    if len(set(result))!=len(result):
        raise QualityError("duplicate_history_topic")
    return tuple(result)

def flexible_history(text,rules,now):
    # Extract the longest complete valid period, not individual date fragments.
    if not any(r.history_topics for r in rules.values()):
        return None
    tokens=text.split()
    if len(tokens)>45:
        return None
    periods=[]
    for i in range(len(tokens)):
        for j in range(i+1,min(len(tokens),i+12)+1):
            candidate=" ".join(tokens[i:j]).rstrip(",?")
            try:
                window=period_window(candidate,now)
            except (QualityError,ValueError,OverflowError):
                continue
            periods.append((i,j,window))
    maximal=[p for p in periods if not any(q[0]<=p[0] and q[1]>=p[1] and q[:2]!=p[:2] for q in periods)]
    if not maximal:
        bag=set(words(text))
        joined=" "+" ".join(words(text))+" "
        if bag&{"gestern","vorgestern","letzte","letzten","letztes","letzter","vergangene","vergangenen","vergangenes","seit","damals","morgen","yesterday","last","ago"} or re.search(r"\b\d{1,2}\.\d{1,2}\.\d{4}\b",text):
            if any(all(" "+term+" " in joined for term in group) for rule in rules.values() for group in rule.history_topics):
                return HistoryRequest("","",None)
        return None
    found=[]
    for i,j,window in maximal:
        rest=words(" ".join(tokens[:i]+tokens[j:]))
        bag=set(rest)
        joined=" "+" ".join(rest)+" "
        metrics={op for op,terms in _METRIC.items() if bag&terms}
        for rule in rules.values():
            if not rule.history_topics:
                continue
            operations={p.aggregation for p in rule.history_phrases}
            matched=False
            valid_rule=[]
            for group in rule.history_topics:
                if not all(" "+term+" " in joined for term in group):
                    continue
                matched=True
                remaining=bag-set(" ".join(group).split())
                if remaining-_FILLER or "und" in remaining:
                    continue
                choices=metrics or ({"energy"} if "energy" in operations else {"mean"})
                if choices=={"mean"} and not metrics and bag&{"ist","sind","is"} and tokens[i:j] in (["heute"],["today"]):
                    found.append(HistoryRequest("","",None))
                    continue
                if len(choices)==1 and choices<=operations:
                    valid_rule.append(HistoryRequest(rule.id,next(iter(choices)),window))
            if valid_rule:
                found.extend(valid_rule)
            elif matched:
                found.append(HistoryRequest("","",None))
    if not found:
        return None
    unique=set(found)
    if len(maximal)!=1 or len(unique)!=1:
        return HistoryRequest("","",None)
    return found[0]

def match_history(text,rules,now):
    if not isinstance(text,str) or len(text)>300 or not all(c.isprintable() for c in text):
        return None
    text=normalize(text)
    matches=[]
    for rule in rules.values():
        for item in rule.history_phrases:
            a,b=item.phrase.split("{period}")
            m=re.fullmatch(re.escape(a)+r"(.+?)"+re.escape(b),text)
            if m:
                try:
                    window=period_window(m[1].strip(),now)
                except (QualityError,ValueError,OverflowError):
                    window=None
                matches.append(HistoryRequest(rule.id,item.aggregation,window))
    valid={m for m in matches if m.window is not None}
    # A specific phrase can overlap a broader template of the same route.
    # Reject competing routes and conflicting valid results, but do not let an
    # invalid period captured by the broader template mask a valid match.
    if len(valid)==1 and len({m.route for m in matches})==1:
        return next(iter(valid))
    if matches:
        return HistoryRequest("","",None)
    return flexible_history(text,rules,now)
