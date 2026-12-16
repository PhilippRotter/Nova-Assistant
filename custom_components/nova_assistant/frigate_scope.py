"""Pure, bounded Frigate metadata scope and response validation."""
import math
import re

FRIGATE_LABELS = frozenset({"person","car","dog","cat","bicycle","motorcycle","truck","bus"})

def parse_frigate_guard(value):
    if not isinstance(value,str):
        return None
    fields=value.split(":")
    if len(fields)!=3 or fields[0]!="frigate_events":
        return None
    _,camera,raw=fields
    labels=raw.split(",")
    if (not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",camera) or camera.lower()=="all"
            or len(set(labels))!=len(labels) or not set(labels)<=FRIGATE_LABELS):
        return None
    return camera,frozenset(labels)

def filtered_metadata(raw,camera,label,start,end):
    """Return only explicit camera/class/time tuples. No IDs, sublabels or images."""
    if not isinstance(raw,list) or label not in FRIGATE_LABELS or len(raw)>10:
        raise ValueError("Invalid response")
    events=[]
    seen=set()
    for event in raw:
        if not isinstance(event,dict) or event.get("camera")!=camera or event.get("label")!=label:
            raise ValueError("Unexpected event scope")
        value=event.get("start_time")
        if isinstance(value,bool):
            raise ValueError("Invalid event time")
        try:
            stamp=float(value)
        except (ValueError,TypeError,OverflowError) as err:
            raise ValueError("Invalid event time") from err
        if not math.isfinite(stamp) or not start<=stamp<=end:
            raise ValueError("Invalid event time")
        event_id=event.get("id")
        if isinstance(event_id,str) and event_id:
            if event_id in seen:
                continue
            seen.add(event_id)
        events.append((stamp,label))
    return events
