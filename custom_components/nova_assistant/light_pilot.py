"""One-shot, administrator-armed light and flat-group capability pilot.

Separate from the legacy router and read catalogue. No model-selected target,
no inherited individual permission, no arbitrary service, no persisted write entitlement.
"""
import asyncio
from dataclasses import dataclass
import hashlib
import math
import re
import time

from .approvals import ApprovalError, parse_catalog
from .followups import normalize
from .approval_activation import binding, group_members_match
from .const import DEFAULTS

ARM_TTL=120
CONFIRM_TTL=30
PLATFORMS=frozenset({'shelly','mqtt','tuya','nanoleaf'})
OPERATIONS=('on','off','brightness','kelvin','color')
GROUP_PLATFORMS=frozenset({'group','lightener'})
MAX_GROUP_MEMBERS=16
DIM_MODES=frozenset({'brightness','color_temp','hs','xy','rgb','rgbw','rgbww','white'})
COLORS={'rot':(0,100),'grün':(120,100),'blau':(240,100),'gelb':(60,100),
        'red':(0,100),'green':(120,100),'blue':(240,100),'yellow':(60,100)}
COLOR_EN={'rot':'red','grün':'green','blau':'blue','gelb':'yellow'}
COLOR_DE={v:k for k,v in COLOR_EN.items()}
RGB={'rot':(255,0,0),'grün':(0,255,0),'blau':(0,0,255),'gelb':(255,255,0)}


def xy_target(value):
    # Use Home Assistant's conversion, shared with the service colour semantics.
    from homeassistant.util.color import color_RGB_to_xy
    return color_RGB_to_xy(*RGB[COLOR_DE.get(value,value)])


def color_mode(state):
    modes=state.attributes.get('supported_color_modes')
    if not isinstance(modes,(list,tuple,set)) or any(not isinstance(m,str) for m in modes):
        return None
    if 'hs' in modes:
        return 'hs'
    if 'xy' in modes:
        return 'xy'
    return None


def canonical_value(operation,value):
    if operation in ('on','off') and value is None:
        return None
    if operation=='brightness' and type(value) is int and 1<=value<=100:
        return value
    if operation=='kelvin' and type(value) is int and 1500<=value<=10000:
        return value
    if operation=='color' and isinstance(value,str) and value in COLORS:
        return COLOR_DE.get(value,value)
    raise ApprovalError('Unsupported action parameter')


def request_key(label,operation,value=None):
    return (label,operation) if value is None else (label,operation,value)


def phrases(review):
    label,op,value=review.label,review.operation,review.value
    if op in ('on','off'):
        return ('Schalte '+label+(' ein' if op=='on' else ' aus'),'Turn '+label+' '+op)
    suffix={'brightness':f'{value} Prozent Helligkeit','kelvin':f'{value} Kelvin','color':str(value)}[op]
    english={'brightness':f'{value} percent brightness','kelvin':f'{value} kelvin','color':COLOR_EN.get(value,value)}[op]
    return (f'Stelle {label} auf {suffix}',f'Set {label} to {english}')


def question(review,language):
    de,en=phrases(review)
    if review.members:
        de=de.replace(review.label,review.label+f' (alle {len(review.members)} Leuchten)',1)
        en=en.replace(review.label,review.label+f' (all {len(review.members)} lights)',1)
    if review.operation in ('on','off'):
        return f'Soll ich {review.label}'+(f' (alle {len(review.members)} Leuchten) ' if review.members else ' ')+('einschalten?' if review.operation=='on' else 'ausschalten?') if language.startswith('de') else f'Should I turn {review.label}'+(f' (all {len(review.members)} lights)' if review.members else '')+f' {review.operation}?'
    return ('Soll ich '+de.removeprefix('Stelle ')+' stellen?') if language.startswith('de') else 'Should I '+en[0].lower()+en[1:]+'?'


def numeric(value):
    return (type(value) is int and -1000000<=value<=1000000) or (type(value) is float and math.isfinite(value))


def matches(state,operation,value):
    if state is None:
        return False
    if operation in ('on','off'):
        return state.state==operation
    if state.state!='on':
        return False
    attrs=state.attributes
    if operation=='brightness':
        b=attrs.get('brightness')
        return numeric(b) and 1<=b<=255 and abs(b*100/255-value)<=2
    if operation=='kelvin':
        k=attrs.get('color_temp_kelvin')
        return attrs.get('color_mode')=='color_temp' and numeric(k) and abs(k-value)<=75
    if operation=='color':
        if attrs.get('color_mode')=='xy':
            xy=attrs.get('xy_color')
            if not isinstance(xy,(list,tuple)) or len(xy)!=2 or not all(numeric(v) and 0<=v<=1 for v in xy) or sum(xy)>1.001:
                return False
            target=xy_target(value)
            # Native device gamut clipping can make the requested colour
            # unverified. Never report success based on aggregate state.
            return math.hypot(xy[0]-target[0],xy[1]-target[1])<=0.035
        hs=attrs.get('hs_color')
        if attrs.get('color_mode')!='hs' or not isinstance(hs,(list,tuple)) or len(hs)!=2 or not all(numeric(v) for v in hs):
            return False
        h,s=COLORS[value]
        return 0<=hs[0]<=360 and 0<=hs[1]<=100 and abs((hs[0]-h+180)%360-180)<=5 and abs(hs[1]-s)<=5
    return False


def capability(state,operation,value):
    if operation in ('on','off'):
        return True
    if state.state!='on':
        return False # Never implicitly switch on for an adjustment.
    a=state.attributes
    modes=a.get('supported_color_modes')
    if not isinstance(modes,(list,tuple,set)) or any(not isinstance(m,str) for m in modes):
        return False
    if operation=='brightness':
        return bool(set(modes)&DIM_MODES) and numeric(a.get('brightness')) and 1<=a['brightness']<=255
    if operation=='kelvin':
        low,high=a.get('min_color_temp_kelvin'),a.get('max_color_temp_kelvin')
        return 'color_temp' in modes and numeric(low) and numeric(high) and low<=value<=high
    return operation=='color' and color_mode(state) is not None



def command(text):
    if not isinstance(text,str) or len(text)>160 or "?" in text or not all(c.isprintable() for c in text):
        return None
    phrase=normalize(text)
    m=re.fullmatch(r"(?:bitte )?schalte (.+) (ein|aus)",phrase)
    if m:
        return (m[1],"on" if m[2]=="ein" else "off")
    m=re.fullmatch(r"(?:please )?turn (.+) (on|off)",phrase)
    if m:
        return (m[1],m[2])
    for pattern,op in ((r'(?:bitte )?stelle (.+) auf ([0-9]{1,3}) prozent helligkeit','brightness'),
                       (r'(?:please )?set (.+) to ([0-9]{1,3}) percent brightness','brightness'),
                       (r'(?:bitte )?dimme (.+) auf ([0-9]{1,3}) prozent','brightness'),
                       (r'(?:please )?dim (.+) to ([0-9]{1,3}) percent','brightness'),
                       (r'(?:bitte )?stelle (.+) auf ([0-9]{1,5}) kelvin','kelvin'),
                       (r'(?:please )?set (.+) to ([0-9]{1,5}) kelvin','kelvin'),
                       (r'(?:bitte )?stelle (.+) auf (rot|grün|blau|gelb)','color'),
                       (r'(?:please )?set (.+) to (red|green|blue|yellow)','color')):
        m=re.fullmatch(pattern,phrase)
        if m:
            return (m[1],op,COLOR_DE.get(m[2],m[2]) if op=='color' else int(m[2]))
    return None


@dataclass(frozen=True)
class Review:
    entity: str
    label: str
    before: str
    operation: str
    digest: str
    value: int | str | None = None
    members: tuple[str,...] = ()
    color_transport: str | None = None
    identities: tuple[tuple[str,str],...] = ()
    group_identity: str | None = None


async def review(hass,entry,user_id,eid,operation,value=None):
    """Recheck authenticated admin, active registry-bound control designation,
    supported integration, exact unique name and current state."""
    value=canonical_value(operation,value)
    from homeassistant.helpers import entity_registry as er, device_registry as dr
    from homeassistant.components.homeassistant.exposed_entities import async_should_expose
    user=await hass.auth.async_get_user(user_id) if user_id else None
    if (user is None or not user.is_active or not user.is_admin
            or not user.permissions.check_entity(eid,"read")
            or not user.permissions.check_entity(eid,"control")):
        raise ApprovalError("Pilot not permitted")
    options={**DEFAULTS,**entry.data,**entry.options}
    if (getattr(entry.state,"value",None)!="loaded" or options["allow_control"] or options["allow_routines"] or operation not in OPERATIONS
            or not eid.startswith("light.") or "approval_catalog" not in options):
        raise ApprovalError("Pilot not permitted")
    catalog=parse_catalog(options["approval_catalog"])
    grant=catalog.entries.get(eid)
    row=er.async_get(hass).async_get(eid)
    state=hass.states.get(eid)
    device=dr.async_get(hass).async_get(row.device_id) if row is not None and row.device_id else None
    area=(row.area_id or (device.area_id if device else None)) if row is not None else None
    fingerprint=binding(hass,eid)
    if (catalog.status!="active" or grant is None or grant.permission!="control"
            or grant.guard or row is None or row.disabled_by is not None
            or area!=grant.area or fingerprint is None
            or options.get("approval_registry_bindings",{}).get(eid)!=fingerprint
            or state is None or state.state not in {"on","off"}
            or (options["exposure"]=="assist" and not async_should_expose(hass,"conversation",eid))):
        raise ApprovalError("Pilot target not permitted or unavailable")
    members=grant.members
    bindings=options.get("approval_registry_bindings",{})
    targets=[]
    if members:
        # A reviewed flat group is the sole Nova entitlement. Do not infer
        # individual grants, or override an explicitly read-only member.
        if (row.platform not in GROUP_PLATFORMS or not 1<=len(members)<=MAX_GROUP_MEMBERS
                or not group_members_match(hass,eid,members)):
            raise ApprovalError("Invalid group membership")
        for mid in members:
            child=er.async_get(hass).async_get(mid)
            child_state=hass.states.get(mid)
            child_device=dr.async_get(hass).async_get(child.device_id) if child and child.device_id else None
            child_area=(child.area_id or (child_device.area_id if child_device else None)) if child else None
            child_binding=binding(hass,mid)
            direct=catalog.entries.get(mid)
            if (not mid.startswith("light.") or child is None or child.disabled_by is not None
                    or child.platform not in PLATFORMS or child_device is None or child_area!=grant.area
                    or child_binding is None or bindings.get(mid)!=child_binding
                    or child_state is None or child_state.state not in {"on","off"}
                    or any(k in child_state.attributes for k in ('entity_id','group_members','members'))
                    or (direct is not None and (direct.permission!="control" or direct.guard or direct.members or direct.area!=child_area))
                    or not user.permissions.check_entity(mid,"read")
                    or not user.permissions.check_entity(mid,"control")
                    or (options["exposure"]=="assist" and not async_should_expose(hass,"conversation",mid))):
                raise ApprovalError("Group member not permitted or unavailable")
            targets.append((mid,child_state,child_binding))
    else:
        if (row.platform not in PLATFORMS or device is None
                or any(k in state.attributes for k in ('entity_id','group_members','members'))):
            raise ApprovalError("Not a direct light")
        targets.append((eid,state,fingerprint))
    if (not all(capability(s,operation,value) for _,s,_ in targets)
            or all(matches(s,operation,value) for _,s,_ in targets)):
        raise ApprovalError("Unsupported or already satisfied target")
    transport=None
    if operation=="color":
        modes={color_mode(s) for _,s,_ in targets}
        if len(modes)!=1 or None in modes:
            raise ApprovalError("Mixed native colour modes")
        transport=modes.pop()
    label=normalize(state.name)
    if (not label or len(label)>100 or not re.fullmatch(r"(?:[0-9]{1,3}\. )?[\w äöüß()\-]+",label)
            or re.search(r"\b(?:und|and|dann|then|nicht|not|alle|all)\b",label)):
        raise ApprovalError("Pilot label not supported")
    # Include other registered lights, even denied, disabled or unavailable.
    labels_matching=set()
    for candidate in er.async_get(hass).entities.values():
        if not candidate.entity_id.startswith("light."):
            continue
        live=hass.states.get(candidate.entity_id)
        names=[candidate.name,candidate.original_name,live.name if live else None,
               *(getattr(candidate,"aliases",()) or ())]
        if any(isinstance(n,str) and normalize(n)==label for n in names):
            labels_matching.add(candidate.entity_id)
    labels_matching.update(s.entity_id for s in hass.states.async_all("light") if normalize(s.name)==label)
    if labels_matching!={eid}:
        raise ApprovalError("Ambiguous light label")
    # Bind entire current configuration, registry identity and state. No
    # credentials or option values are returned to the caller.
    def snapshot(s):
        return (s.state,s.last_changed,tuple((k,s.attributes.get(k)) for k in
            ("supported_color_modes","color_mode","brightness","color_temp_kelvin","hs_color","xy_color",
             "min_color_temp_kelvin","max_color_temp_kelvin","effect")))
    snapshots=tuple((mid,identity,snapshot(s)) for mid,s,identity in targets)
    digest=hashlib.sha256(repr((options,user_id,eid,operation,value,fingerprint,label,
                                snapshot(state),members,snapshots,transport)).encode()).hexdigest()
    return Review(eid,label,state.state,operation,digest,value,members,transport,
                  tuple((mid,identity) for mid,_,identity in targets),fingerprint if members else None)


class Pilot:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.arm=None
        self.pending=None
        self.seq=0
        self.running=False

    def clear(self):
        self.arm=None
        self.pending=None
        self.seq+=1

    def clean(self):
        if self.arm is not None and self.clock()>=self.arm[0]:
            self.clear()
        if self.pending is not None and self.clock()>=self.pending[0]:
            self.clear()

    def status(self):
        self.clean()
        return {"armed":self.arm is not None,"confirmation_pending":self.pending is not None,
                "running":self.running}

    def enable(self,user,review):
        self.clean()
        if self.running or self.arm is not None:
            raise ApprovalError("Pilot busy")
        self.clear()
        self.arm=(self.clock()+ARM_TTL,user,review)

    def begin(self,key):
        self.clean()
        if not self.arm or key[0]!=self.arm[1]:
            return None,None
        # Any new owner turn invalidates a concurrent older turn.
        self.seq+=1
        pending=self.pending
        self.pending=None
        if pending and pending[1]!=key:
            self.clear()
            return None,None
        return self.seq,pending

    def target(self,key,seq,parsed):
        self.clean()
        if (self.arm is None or self.running or seq!=self.seq or not key[0] or not key[1]
                or key[0]!=self.arm[1] or parsed!=request_key(self.arm[2].label,self.arm[2].operation,self.arm[2].value)):
            raise ApprovalError("Pilot not armed for this request")
        return self.arm[2]

    def challenge(self,key,seq,reviewed):
        if self.target(key,seq,request_key(reviewed.label,reviewed.operation,reviewed.value))!=reviewed:
            raise ApprovalError("Pilot changed")
        self.pending=(min(self.clock()+CONFIRM_TTL,self.arm[0]),key,reviewed)

    def consume(self,key,seq,pending,reviewed):
        if (pending is None or pending[1]!=key or pending[2]!=reviewed or self.clock()>=pending[0]
                or self.target(key,seq,request_key(reviewed.label,reviewed.operation,reviewed.value))!=reviewed):
            raise ApprovalError("Pilot confirmation changed")
        self.clear()
        self.running=True


async def prepare(hass,entry,pilot,key,seq,parsed):
    wanted=pilot.target(key,seq,parsed)
    current=await review(hass,entry,key[0],wanted.entity,wanted.operation,wanted.value)
    if current!=wanted or getattr(entry.runtime_data,"light_pilot",None) is not pilot:
        pilot.clear()
        raise ApprovalError("Pilot target changed")
    pilot.challenge(key,seq,current)
    return current


async def execute_confirmed(hass,entry,pilot,key,seq,pending,context):
    if pending is None or getattr(context,"user_id",None)!=key[0]:
        raise ApprovalError("Confirmation identity changed")
    wanted=pending[2]
    current=await review(hass,entry,key[0],wanted.entity,wanted.operation,wanted.value)
    if current!=wanted or getattr(entry.runtime_data,"light_pilot",None) is not pilot:
        pilot.clear()
        raise ApprovalError("Pilot target changed")
    pilot.consume(key,seq,pending,current)
    try:
        # No await between final policy/state review, consumption and service
        # invocation. One allowed service, exact reviewed leaf IDs; no retry.
        try:
            # Freeze exact reviewed leaf IDs. Never delegate fan-out to a
            # mutable third-party group service. The group is the only
            # conversational target; leaf permissions are not persisted.
            data={"entity_id":list(current.members) if current.members else current.entity}
            if current.operation=="brightness":
                data["brightness_pct"]=current.value
            elif current.operation=="kelvin":
                data["color_temp_kelvin"]=current.value
            elif current.operation=="color":
                if current.color_transport=="xy":
                    data["xy_color"]=xy_target(current.value)
                else:
                    data["hs_color"]=COLORS[current.value]
            await hass.services.async_call("light","turn_off" if current.operation=="off" else "turn_on",
                data,blocking=True,context=context)
        except Exception:
            return False
        for _ in range(10):
            if any(binding(hass,mid)!=identity for mid,identity in current.identities):
                return False
            if current.members and (binding(hass,current.entity)!=current.group_identity
                    or not group_members_match(hass,current.entity,current.members)):
                return False
            if all(matches(hass.states.get(mid),current.operation,current.value)
                   and (current.operation!="color" or hass.states.get(mid).attributes.get("color_mode")==current.color_transport)
                   for mid in (current.members or (current.entity,))):
                return True
            await asyncio.sleep(.2)
        return False
    finally:
        pilot.running=False
