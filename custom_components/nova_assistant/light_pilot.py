"""One-shot, administrator-armed light and flat-group capability pilot.

Separate from the legacy router and read catalogue. No model-selected target,
no inherited individual permission, no arbitrary service, no persisted write entitlement.
"""
import asyncio
from dataclasses import dataclass
from enum import Enum
import hashlib
import math
import re
import time

from .approvals import ApprovalError, parse_catalog
from .followups import normalize
from .approval_activation import binding, group_members_match
from .const import DEFAULTS
from . import light_settings as settings
from . import light_wrappers as wrappers
from . import light_curves as curves

ARM_TTL=120
CONFIRM_TTL=30
PLATFORMS=frozenset({'shelly','mqtt','tuya','nanoleaf'})
OPERATIONS=settings.OPERATIONS
GROUP_PLATFORMS=frozenset({'group','lightener'})
DIRECT_PLATFORMS=PLATFORMS|{'reolink','switch_as_x'}
MAX_GROUP_MEMBERS=16
DIM_MODES=frozenset({'brightness','color_temp','hs','xy','rgb','rgbw','rgbww','white'})
COLORS={'rot':(0,100),'grün':(120,100),'blau':(240,100),'gelb':(60,100),
        'red':(0,100),'green':(120,100),'blue':(240,100),'yellow':(60,100)}
COLOR_EN={'rot':'red','grün':'green','blau':'blue','gelb':'yellow'}
COLOR_DE={v:k for k,v in COLOR_EN.items()}
RGB={'rot':(255,0,0),'grün':(0,255,0),'blau':(0,0,255),'gelb':(255,255,0)}


def xy_target(value):
    # Use Home Assistant's conversion, shared with the service colour semantics.
    return settings.xy_value('color',settings.DE.get(value,value))


def color_mode(state):
    modes=state.attributes.get('supported_color_modes')
    if not isinstance(modes,(list,tuple,set)) or any(not isinstance(m,str) for m in modes):
        return None
    if 'hs' in modes:
        return 'hs'
    if 'xy' in modes:
        return 'xy'
    if 'rgb' in modes:
        return 'rgb'
    return None


def canonical_value(operation,value):
    return settings.canonical(operation,value)


def request_key(label,operation,value=None,transition=None):
    if transition is not None:
        return (label,operation,value,transition)
    return (label,operation) if value is None else (label,operation,value)


def phrases(review):
    label,op,value=review.label,review.operation,review.value
    if op in ('on','off'):
        de,en=('Schalte '+label+(' ein' if op=='on' else ' aus'),'Turn '+label+' '+op)
    elif op in ('brightness','kelvin','color'):
        suffix={'brightness':f'{value} Prozent Helligkeit','kelvin':f'{value} Kelvin','color':str(value)}[op]
        english={'brightness':f'{value} percent brightness','kelvin':f'{value} kelvin','color':settings.EN.get(value,value)}[op]
        de,en=(f'Stelle {label} auf {suffix}',f'Set {label} to {english}')
    else:
        de,en=settings.extra_phrases(label,op,value)
    if review.transition is not None:
        de+=f' mit Übergang {review.transition} Sekunden'
        en+=f' with transition {review.transition} seconds'
    return de,en


def question(review,language):
    de,en=phrases(review)
    if review.operation=='brightness' and any(
            snapshot[0]=='off' and any(op!='off' for op,_ in ops)
            for (_,_,snapshot),(_,ops,_,_) in zip(review.initial_snapshots,review.leaf_plan)):
        de+=' (Licht schaltet sich ein)'
        en+=' (light turns on)'
    if review.operation not in ('on','off','brightness','kelvin','color') or review.transition is not None or any(op in ('brightness_raw','off') for _,ops,_,_ in review.leaf_plan for op,_ in ops) and review.operation not in ('on','off'):
        count=f' (alle {len(review.members)} Leuchten)' if review.members else ''
        if review.operation=='brightness_step':
            vals=[0 if ops[0][0]=='off' else round(ops[0][1]*100/255) if ops[0][0]=='brightness_raw' else ops[0][1] for _,ops,_,_ in review.leaf_plan]
            target=str(vals[0]) if len(set(vals))==1 else ', '.join(map(str,vals))
            de+=f' (Zielwerte {target} Prozent)'
            en+=f' (targets {target} percent)'
        elif review.curve_stamp and review.operation in ('brightness','combined','on_settings'):
            vals=[next((0 if op=='off' else round(v*100/255) if op=='brightness_raw' else v for op,v in ops if op in ('off','brightness','brightness_raw')),None) for _,ops,_,_ in review.leaf_plan]
            de+=f' (Mitglieds-Helligkeiten: {vals} Prozent)'
            en+=f' (member brightness: {vals} percent)'
        elif review.operation=='toggle':
            de+=f' (Ziel: {"ein" if review.effective_operation=="on" else "aus"})'
            en+=f' (target: {review.effective_operation})'
        if language.startswith('de'):
            return f'Ausführen: {de}{count}?'+(' Achtung: Blinklicht.' if review.operation=='flash' else '')
        count=f' (all {len(review.members)} lights)' if review.members else ''
        return f'Execute: {en}{count}?'+(' Warning: flashing light.' if review.operation=='flash' else '')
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
    if operation=='brightness_raw':
        b=attrs.get('brightness')
        return numeric(b) and 1<=b<=255 and abs(b-value)<=5
    if operation=='brightness':
        b=attrs.get('brightness')
        return numeric(b) and 1<=b<=255 and abs(b*100/255-value)<=2
    if operation=='kelvin':
        k=attrs.get('color_temp_kelvin')
        return attrs.get('color_mode')=='color_temp' and numeric(k) and abs(k-value)<=75
    if operation in ('rgbw','rgbww'):
        channels=attrs.get(operation+'_color')
        expected=tuple(map(int,value.split(',')))
        return attrs.get('color_mode')==operation and isinstance(channels,(tuple,list)) and len(channels)==len(expected) and all(numeric(v) and 0<=v<=255 and abs(v-t)<=5 for v,t in zip(channels,expected))
    if operation=='effect':
        return isinstance(attrs.get('effect'),str) and normalize(attrs['effect'])==value
    if operation in settings.COLOR_OPS:
        if attrs.get('color_mode')=='rgb':
            rgb=attrs.get('rgb_color')
            return isinstance(rgb,(tuple,list)) and len(rgb)==3 and all(numeric(v) and 0<=v<=255 for v in rgb) and max(rgb)>0 and all(abs(v*255/max(rgb)-t)<=12 for v,t in zip(rgb,settings.rgb_value(operation,value)))
        if attrs.get('color_mode')=='xy':
            xy=attrs.get('xy_color')
            if not isinstance(xy,(list,tuple)) or len(xy)!=2 or not all(numeric(v) and 0<=v<=1 for v in xy) or sum(xy)>1.001:
                return False
            target=xy_target(value) if operation=='color' else settings.xy_value(operation,value)
            # Native device gamut clipping can make the requested colour
            # unverified. Never report success based on aggregate state.
            return math.hypot(xy[0]-target[0],xy[1]-target[1])<=0.035
        hs=attrs.get('hs_color')
        if attrs.get('color_mode')!='hs' or not isinstance(hs,(list,tuple)) or len(hs)!=2 or not all(numeric(v) for v in hs):
            return False
        h,s=settings.hs_value(operation,value)
        return 0<=hs[0]<=360 and 0<=hs[1]<=100 and (s<=5 or abs((hs[0]-h+180)%360-180)<=5) and abs(hs[1]-s)<=5
    return False


def capability(state,operation,value,allow_off=False):
    if operation in ('on','off'):
        return True
    if state.state!='on' and not (allow_off and state.state=='off'):
        return False
    a=state.attributes
    modes=a.get('supported_color_modes')
    if not isinstance(modes,(list,tuple,set)) or any(not isinstance(m,str) for m in modes):
        return False
    if operation=='brightness':
        return bool(set(modes)&DIM_MODES) and (allow_off and state.state=='off' or numeric(a.get('brightness')) and 1<=a['brightness']<=255)
    if operation in ('rgbw','rgbww'):
        return operation in modes
    if operation=='effect':
        return settings.effect_name(state,value) is not None
    if operation=='flash':
        return settings.feature(state,8)
    if operation=='kelvin':
        low,high=a.get('min_color_temp_kelvin'),a.get('max_color_temp_kelvin')
        return 'color_temp' in modes and numeric(low) and numeric(high) and low<=value<=high
    return operation in settings.COLOR_OPS and color_mode(state) is not None



def _command(text):
    if not isinstance(text,str) or len(text)>160 or "?" in text or not all(c.isprintable() for c in text):
        return None
    phrase=normalize(text)
    m=re.fullmatch(r"(?:bitte )?(?:schalte|mach|mache) (.+) (ein|an|aus)",phrase)
    if m:
        return (m[1],"off" if m[2]=="aus" else "on")
    m=re.fullmatch(r"(?:please )?turn (.+) (on|off)",phrase)
    if m:
        return (m[1],m[2])
    for pattern,op in ((r'(?:bitte )?stelle (.+) auf ([0-9]{1,3}) prozent helligkeit','brightness'),
                       (r'(?:please )?set (.+) to ([0-9]{1,3}) percent brightness','brightness'),
                       (r'(?:bitte )?dimme (.+) auf ([0-9]{1,3})(?: prozent|\s*%)','brightness'),
                       (r'(?:bitte )?stelle (.+) auf ([0-9]{1,3})(?: prozent|\s*%)','brightness'),
                       (r'(?:please )?dim (.+) to ([0-9]{1,3}) percent','brightness'),
                       (r'(?:bitte )?stelle (.+) auf ([0-9]{1,5}) kelvin','kelvin'),
                       (r'(?:please )?set (.+) to ([0-9]{1,5}) kelvin','kelvin'),
                       (r'(?:bitte )?stelle (.+) auf (rot|grün|blau|gelb)','color'),
                       (r'(?:please )?set (.+) to (red|green|blue|yellow)','color')):
        m=re.fullmatch(pattern,phrase)
        if m:
            return (m[1],op,COLOR_DE.get(m[2],m[2]) if op=='color' else int(m[2]))
    return settings.extra_command(phrase)


def command(text):
    if not isinstance(text,str) or len(text)>200 or '?' in text or not all(c.isprintable() for c in text):
        return None
    phrase=normalize(text)
    suffix=re.fullmatch(r'(.+) (?:mit übergang ([0-9]{1,3}) sekunden|with transition ([0-9]{1,3}) seconds)',phrase)
    if suffix:
        parsed=command(suffix[1])
        if parsed is None or len(parsed)==4:
            return None
        return (parsed[0],parsed[1],parsed[2] if len(parsed)==3 else None,int(suffix[2] or suffix[3]))
    # Parse combined parameters before the single-value grammar can greedily
    # treat part of a compound request as a light label.
    parsed=settings.extra_command(phrase)
    if parsed and parsed[1] in ('combined','on_settings'):
        return parsed
    return _command(text)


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
    transition: int | None = None
    effective_operation: str | None = None
    effective_value: int | str | None = None
    effect: str | None = None
    relay: str | None = None
    relay_identity: str | None = None
    leaf_plan: tuple = ()
    initial_snapshots: tuple = ()
    policy_stamp: str = ''
    regular: bool = False
    curve_stamp: tuple | None = None
    already_satisfied: bool = False
    allow_absolute_wake: bool = True


async def review(hass,entry,user_id,eid,operation,value=None,transition=None,regular=False,*,allow_absolute_wake=True):
    """Recheck authenticated admin, active registry-bound control designation,
    supported integration, exact unique name and current state."""
    value=canonical_value(operation,value)
    transition=settings.transition_value(transition)
    from homeassistant.helpers import entity_registry as er, device_registry as dr
    from homeassistant.components.homeassistant.exposed_entities import async_should_expose
    user=await hass.auth.async_get_user(user_id) if user_id else None
    if (user is None or not user.is_active or getattr(user,'system_generated',False) or (not user.is_admin and not regular)
            or not user.permissions.check_entity(eid,"read")
            or not user.permissions.check_entity(eid,"control")):
        raise ApprovalError("Pilot not permitted")
    options={**DEFAULTS,**entry.data,**entry.options}
    if (getattr(entry.state,"value",None)!="loaded" or options["allow_control"] or options["allow_routines"] or operation not in OPERATIONS
            or not eid.startswith("light.") or "approval_catalog" not in options):
        raise ApprovalError("Pilot not permitted")
    if regular:
        from .light_regular import permitted
        if not permitted(options,user_id,eid,operation,value,transition):
            raise ApprovalError('Regular light permission missing')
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
    relay=None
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
                    or child.platform not in PLATFORMS or child_device is None or not child_area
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
        if (row.platform not in DIRECT_PLATFORMS or device is None
                or any(k in state.attributes for k in ('entity_id','group_members','members'))):
            raise ApprovalError("Not a direct light")
        if row.platform=='switch_as_x':
            if operation not in ('on','off','toggle') or transition is not None:
                raise ApprovalError('Relay wrappers only support switching')
            relay=wrappers.approved(hass,options,user,eid,delegated=regular)
        elif row.platform=='reolink' and not {op for op,_ in settings.components(operation,value)}.issubset({'on','off','toggle','brightness','brightness_step'}):
            raise ApprovalError('Camera light supports only light switching and brightness')
        targets.append((eid,state,fingerprint))
    effective_operation,effective_value=operation,value
    if operation=='toggle':
        effective_operation='off' if state.state=='on' else 'on'
    curve_stamp=curves.curves(hass,row,members) if members and row.platform=='lightener' else None
    curve_map=dict(curve_stamp[1]) if curve_stamp else {}
    leaf_plan=[]
    for mid,s,_ in targets:
        ops=settings.components(effective_operation,effective_value)
        if operation=='brightness_step':
            if state.state!='on' or s.state!='on':
                raise ApprovalError('Relative brightness requires an active light')
            ops=(('brightness',settings.relative_target(state if curve_stamp else s,value)),)
        if transition is not None and (any(op in ('effect','flash') for op,_ in ops) or not settings.feature(s,32)):
            raise ApprovalError('Transition not supported by every target')
        explicit_on=any(op=='on' for op,v in ops)
        curve_brightness=next((v for op,v in ops if op=='brightness'),None)
        allow_off=explicit_on or (regular and allow_absolute_wake and operation=='brightness')
        points=curve_map.get(mid,())
        if (operation!='brightness' or allow_absolute_wake) and curve_stamp and state.state=='on' and s.state=='off' and curve_brightness is not None and any(x!=y for x,y in points):
            logical=state.attributes.get('brightness')
            allow_off=allow_off or (numeric(logical) and 1<=logical<=255 and curves.translated_raw(points,round(logical))==0)
        effect=next((settings.effect_name(s,v) for op,v in ops if op=='effect'),None)
        if any(op=='effect' for op,v in ops) and effect is None:
            raise settings.EffectUnavailable('Unknown or ambiguous light effect')
        if not all(capability(s,op,v,allow_off=allow_off) for op,v in ops):
            raise ApprovalError('Unsupported target capability')
        modes=[color_mode(s) for op,v in ops if op in settings.COLOR_OPS]
        transport=modes[0] if modes else None
        # Freeze the advertised native effect for verification as well as dispatch.
        if effect is not None:
            ops=tuple((op,normalize(effect)) if op=='effect' else (op,v) for op,v in ops)
        # Apply the exact configured curve to a logical group brightness.
        if any(x!=y for x,y in points):
            b=next((v for op,v in ops if op=='brightness'),None)
            if b is not None:
                raw=curves.translated(points,b)
                ops=(('off',None),) if raw==0 else tuple(('brightness_raw',raw) if op=='brightness' else (op,v) for op,v in ops)
        # Curve-induced power changes need the corresponding regular right.
        if regular and ((s.state=='off' and ops!= (('off',None),)) or (s.state=='on' and ops==(('off',None),))):
            from .light_regular import permitted
            power='off' if ops==(('off',None),) else 'on'
            if operation not in ('on','off','toggle') and not permitted(options,user_id,eid,power,None):
                raise ApprovalError('Power change requires switching permission')
        leaf_plan.append((mid,ops,transport,effect))
    if operation=='effect' and len({normalize(effect) for _,_,_,effect in leaf_plan})!=1:
        raise settings.EffectUnavailable('No common native group effect')
    already_satisfied=all(all(matches(s,op,v) for op,v in ops)
                          for (_,s,_),(_,ops,_,_) in zip(targets,leaf_plan))
    # Duplicate absolute requests are idempotent in regular mode. Preserve the
    # one-shot pilot's old guard, and never treat effects/relative changes as no-op.
    if already_satisfied and (not regular or operation in ("effect","flash","toggle","brightness_step")):
        raise ApprovalError("Already satisfied target")
    if operation=='brightness_step':
        effective_operation='brightness'
        values={ops[0][1] for _,ops,_,_ in leaf_plan}
        effective_value=next(iter(values)) if len(values)==1 else None
    transports={mode for _,_,mode,_ in leaf_plan}
    transport=next(iter(transports)) if len(transports)==1 else None
    effects={effect for _,_,_,effect in leaf_plan}
    effect=next(iter(effects)) if len(effects)==1 else None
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
    # Snapshot all relevant member parameters, including native white channels.
    snapshots=tuple((mid,identity,state_snapshot(s)) for mid,s,identity in targets)
    digest=hashlib.sha256(repr((options,user_id,eid,operation,value,fingerprint,label,
                                state_snapshot(state),members,snapshots,transport,transition,effective_operation,effective_value,effect,relay,
                                state_snapshot(hass.states.get(relay['source'])) if relay else None,leaf_plan,regular,curve_stamp,allow_absolute_wake)).encode()).hexdigest()
    return Review(eid,label,state.state,operation,digest,value,members,transport,
                  tuple((mid,identity) for mid,_,identity in targets),fingerprint if members else None,
                  transition,effective_operation,effective_value,effect,
                  relay['source'] if relay else None,relay['source_identity'] if relay else None,
                  tuple(leaf_plan),snapshots,hashlib.sha256(repr(options).encode()).hexdigest(),regular,curve_stamp,already_satisfied,allow_absolute_wake)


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
        if not self.arm:
            self.seq+=1
            return None,None
        if key[0]!=self.arm[1]:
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
                or key[0]!=self.arm[1] or parsed!=request_key(self.arm[2].label,self.arm[2].operation,self.arm[2].value,self.arm[2].transition)):
            raise ApprovalError("Pilot not armed for this request")
        return self.arm[2]

    def challenge(self,key,seq,reviewed):
        if self.target(key,seq,request_key(reviewed.label,reviewed.operation,reviewed.value,reviewed.transition))!=reviewed:
            raise ApprovalError("Pilot changed")
        self.pending=(min(self.clock()+CONFIRM_TTL,self.arm[0]),key,reviewed)

    def consume(self,key,seq,pending,reviewed):
        if (pending is None or pending[1]!=key or pending[2]!=reviewed or self.clock()>=pending[0]
                or self.target(key,seq,request_key(reviewed.label,reviewed.operation,reviewed.value,reviewed.transition))!=reviewed):
            raise ApprovalError("Pilot confirmation changed")
        self.clear()
        self.running=True


async def prepare(hass,entry,pilot,key,seq,parsed):
    wanted=pilot.target(key,seq,parsed)
    current=await review(hass,entry,key[0],wanted.entity,wanted.operation,wanted.value,wanted.transition,wanted.regular,
                         allow_absolute_wake=wanted.allow_absolute_wake)
    if current!=wanted or getattr(entry.runtime_data,"light_pilot",None) is not pilot:
        pilot.clear()
        raise ApprovalError("Pilot target changed")
    pilot.challenge(key,seq,current)
    return current


def state_snapshot(s):
    if s is None:
        return None
    return (s.state,s.last_changed,repr(tuple((k,s.attributes.get(k)) for k in
            ("supported_color_modes","color_mode","brightness","color_temp_kelvin","hs_color","xy_color",
             "min_color_temp_kelvin","max_color_temp_kelvin","effect","effect_list","supported_features",
             "rgb_color","rgbw_color","rgbww_color"))))


def leaf_service(ops,transport,effect,transition):
    data={}
    for op,value in ops:
        if op=="brightness_raw":
            data["brightness"]=value
        elif op=="brightness":
            data["brightness_pct"]=value
        elif op=="kelvin":
            data["color_temp_kelvin"]=value
        elif op in settings.COLOR_OPS:
            if transport=="xy":
                data["xy_color"]=xy_target(value) if op=="color" else settings.xy_value(op,value)
            elif transport=="rgb":
                data["rgb_color"]=settings.rgb_value(op,value)
            else:
                data["hs_color"]=settings.hs_value(op,value)
        elif op in ("rgbw","rgbww"):
            data[op+"_color"]=tuple(map(int,value.split(",")))
        elif op=="effect":
            data["effect"]=effect
        elif op=="flash":
            data["flash"]=value
    if transition is not None:
        data["transition"]=transition
    return ("turn_off" if ops==(("off",None),) else "turn_on"),data


def still_bound(hass,current):
    if any(binding(hass,mid)!=identity for mid,identity in current.identities):
        return False
    if current.members and (binding(hass,current.entity)!=current.group_identity
            or not group_members_match(hass,current.entity,current.members)):
        return False
    if current.curve_stamp:
        from homeassistant.helpers import entity_registry as er
        try:
            if curves.curves(hass,er.async_get(hass).async_get(current.entity),current.members)!=current.curve_stamp:
                return False
        except ApprovalError:
            return False
    if current.relay and (binding(hass,current.relay)!=current.relay_identity
            or not wrappers.relation_matches(hass,current.entity,current.relay)):
        return False
    return True


async def remaining_valid(hass,entry,pilot,current,key,remaining,generation):
    # All actions prevalidated before the first call. For a heterogeneous
    # group revalidate every not-yet-executed member before subsequent calls.
    from homeassistant.helpers import entity_registry as er
    from homeassistant.components.homeassistant.exposed_entities import async_should_expose
    user=await hass.auth.async_get_user(key[0])
    options={**DEFAULTS,**entry.data,**entry.options}
    if (not user or not user.is_active or (not user.is_admin and not current.regular)
            or getattr(entry.runtime_data,"light_pilot",None) is not pilot
            or pilot.seq!=generation or not pilot.running
            or getattr(entry.state,"value",None)!="loaded"
            or hashlib.sha256(repr(options).encode()).hexdigest()!=current.policy_stamp
            or not still_bound(hass,current)):
        return False
    if current.regular:
        from .light_regular import permitted
        if not permitted(options,key[0],current.entity,current.operation,current.value,current.transition):
            return False
    for mid in {current.entity,*(mid for mid,_ in current.identities)}:
        row=er.async_get(hass).async_get(mid)
        if (row is None or row.disabled_by is not None
                or not all(user.permissions.check_entity(mid,p) for p in ("read","control"))
                or (options["exposure"]=="assist" and not async_should_expose(hass,"conversation",mid))):
            return False
    return all(state_snapshot(hass.states.get(mid))==snap for mid,_,snap in current.initial_snapshots if mid in remaining)


class ExecutionResult(Enum):
    VERIFIED="verified"
    SENT="command_sent"
    UNVERIFIED="unverified"
    FAILED="execution_error"

    def __bool__(self):
        # Compatibility: only a verified device state counts as success.
        return self is ExecutionResult.VERIFIED


def transient_effect_unreported(hass,current):
    """Only effect/flash calls may be acknowledged without a matching state."""
    if current.operation not in ("effect","flash") or not still_bound(hass,current):
        return False
    for mid,ops,_,_ in current.leaf_plan:
        state=hass.states.get(mid)
        if state is None or state.state!="on":
            return False
        if current.operation=="effect":
            if not all(op=="effect" for op,_ in ops):
                return False
            if state.attributes.get("effect") is not None and not all(matches(state,op,value) for op,value in ops):
                return False
        elif not all(op=="flash" for op,_ in ops):
            return False
    return True


async def execute_confirmed(hass,entry,pilot,key,seq,pending,context):
    if pending is None or getattr(context,"user_id",None)!=key[0]:
        raise ApprovalError("Confirmation identity changed")
    wanted=pending[2]
    current=await review(hass,entry,key[0],wanted.entity,wanted.operation,wanted.value,wanted.transition,wanted.regular,
                         allow_absolute_wake=wanted.allow_absolute_wake)
    if current!=wanted or getattr(entry.runtime_data,"light_pilot",None) is not pilot:
        pilot.clear()
        raise ApprovalError("Pilot target changed")
    pilot.consume(key,seq,pending,current)
    generation=pilot.seq
    try:
        # Exact pre-reviewed leaf IDs and parameters; combine identical
        # service payloads. Multiple batches are not atomic and never retried.
        batches={}
        for mid,ops,transport,effect in current.leaf_plan:
            action,data=leaf_service(ops,transport,effect,current.transition)
            k=(action,tuple(data.items()))
            batches.setdefault(k,[]).append(mid)
        try:
            remaining={mid for mid,_,_,_ in current.leaf_plan}
            for index,((action,items),ids) in enumerate(batches.items()):
                if index and not await remaining_valid(hass,entry,pilot,current,key,remaining,generation):
                    return ExecutionResult.UNVERIFIED
                data=dict(items)
                if current.relay:
                    if action not in ("turn_on","turn_off") or data:
                        return ExecutionResult.FAILED
                    await hass.services.async_call("switch",action,{"entity_id":current.relay},blocking=True,context=context)
                else:
                    data["entity_id"]=ids if current.members else current.entity
                    await hass.services.async_call("light",action,data,blocking=True,context=context)
                remaining.difference_update(ids)
        except Exception:
            return ExecutionResult.FAILED
        if current.operation=='flash':
            return ExecutionResult.SENT if transient_effect_unreported(hass,current) else ExecutionResult.UNVERIFIED
        for _ in range(10+5*(current.transition or 0)):
            if not still_bound(hass,current):
                return ExecutionResult.UNVERIFIED
            if current.relay and not matches(hass.states.get(current.relay),current.effective_operation,current.effective_value):
                await asyncio.sleep(.2)
                continue
            if all(all(matches(hass.states.get(mid),op,value)
                       and (op not in settings.COLOR_OPS or hass.states.get(mid).attributes.get("color_mode")==mode)
                       for op,value in ops)
                   for mid,ops,mode,_ in current.leaf_plan):
                return ExecutionResult.VERIFIED
            await asyncio.sleep(.2)
        return ExecutionResult.SENT if transient_effect_unreported(hass,current) else ExecutionResult.UNVERIFIED
    finally:
        pilot.running=False
