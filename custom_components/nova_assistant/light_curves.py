"""Read the installed Lightener v2 brightness curves without delegating writes.

Explicit per-leaf payloads preserve the group-only authorization boundary.
"""
from collections.abc import Mapping
from .approvals import ApprovalError


def curves(hass,row,members):
    if row is None:
        raise ApprovalError('Lightener registry entry missing')
    if row.platform!="lightener":
        return None
    entry_id=getattr(row,"config_entry_id",None)
    entry=hass.config_entries.async_get_entry(entry_id) if entry_id else None
    if (entry is None or entry.domain!="lightener" or entry.version!=2
            or getattr(entry.state,"value",None)!="loaded"):
        raise ApprovalError("Lightener v2 configuration unavailable")
    raw=entry.data.get("entities")
    if not isinstance(raw,Mapping) or set(raw)!=set(members):
        raise ApprovalError("Lightener member configuration changed")
    result=[]
    for mid in members:
        cfg=raw[mid]
        if not isinstance(cfg,Mapping) or set(cfg)-{"brightness"}:
            raise ApprovalError("Unknown Lightener member options")
        levels=cfg.get("brightness",{})
        if not isinstance(levels,Mapping) or len(levels)>100:
            raise ApprovalError("Invalid brightness curve")
        points={}
        for k,v in levels.items():
            if type(k) not in (int,str) or type(v) not in (int,str) or not str(k).isdigit() or not str(v).isdigit():
                raise ApprovalError("Invalid brightness point")
            x,y=int(k),int(v)
            if not 1<=x<=100 or not 0<=y<=100 or x in points:
                raise ApprovalError("Invalid brightness point")
            points[x]=y
        result.append((mid,tuple(sorted(points.items()))))
    return (entry_id,tuple(result))


def translated(points,percent):
    return translated_raw(points,round(percent*255/100))


def translated_raw(points,raw):
    from homeassistant.util.color import value_to_brightness
    # Match installed v2 Lightener's 1..100 -> 1..255 conversion and
    # piecewise-linear interpolation, including its zero/off endpoints.
    mapping={value_to_brightness((1,100),x):0 if y==0 else value_to_brightness((1,100),y) for x,y in points}
    mapping[0]=0
    mapping.setdefault(255,255)
    for (a,c),(b,d) in zip(sorted(mapping.items()),sorted(mapping.items())[1:]):
        if a<raw<=b:
            return round(c+(raw-a)*(d-c)/(b-a))
    raise ApprovalError("Invalid translated brightness")
