"""Exact administrator-authored historical question patterns; no model-supplied dates."""
import calendar
import re
from dataclasses import dataclass
from datetime import datetime, date, time, timedelta, timezone
from .data_quality import QualityError
from .history_quality import parse_window, Window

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
    end=now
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
    unique=set(matches)
    valid={x for x in unique if x.window is not None}
    if len(valid)==1:
        return next(iter(valid))
    if matches:
        return HistoryRequest("","",None)
    return None
