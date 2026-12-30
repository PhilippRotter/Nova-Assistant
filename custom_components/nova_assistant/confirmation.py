"""One-shot confirmation of safe, user-bound ordinary controls."""
from decimal import Decimal
import time
from .core import CONFIRMABLE_OPS, CONTROL_OPS, DEVICE_COMMAND_OPS, DEVICE_PREVIEW_OPS, Invalid

class Pending:
    def __init__(self):
        self.items={}
    def _clean(self):
        now=time.monotonic()
        self.items={k:v for k,v in self.items.items() if v[0]>now}
    def set(self,key,rule,value,*,device_command=False):
        self._clean()
        if not key[0] or not key[1] or rule.operation not in ((DEVICE_COMMAND_OPS & CONTROL_OPS)-DEVICE_PREVIEW_OPS if device_command else CONFIRMABLE_OPS):
            raise Invalid("Confirmation cannot be bound to a user/session")
        self._store(key,rule,value)

    def set_export(self,key,rule,value):
        self._clean()
        if not key[0] or not key[1] or rule.operation!="list":
            raise Invalid("Export confirmation cannot be bound to a user/session")
        self._store(key,rule,value)

    def _store(self,key,rule,value):
        if len(self.items)>=100:
            self.items.pop(next(iter(self.items)))
        self.items[key]=(time.monotonic()+45,rule,value)
    def pop(self,key):
        self._clean()
        item=self.items.pop(key,None)
        return (item[1],item[2]) if item else None

def question(hass,rule,value,language):
    s=hass.states.get(rule.entities[0])
    if not s or s.state in {"unknown","unavailable"}:
        raise Invalid("Target unavailable")
    de=language.startswith("de")
    name=s.name
    number=str(value).replace(".",",") if de else str(value)
    verbs={"on":("einschalten","turn on"),"off":("ausschalten","turn off"),
           "brightness":(f"auf {number} Prozent Helligkeit stellen",f"set brightness to {number} percent"),
           "dim_relative":(f"um {abs(rule.factor):g} Prozentpunkte {'heller' if rule.factor>0 else 'dunkler'} stellen",f"change brightness by {rule.factor:g} percentage points"),
           "volume":(f"auf {number} Prozent Lautstärke stellen",f"set volume to {number} percent"),
           "temperature":(f"auf {number} Grad einstellen",f"set target temperature to {number} degrees"),
           "media_play":("Wiedergabe starten","start playback"),"media_pause":("Wiedergabe pausieren","pause playback")}
    verbs["switch_on"]=verbs["on"]
    verbs["switch_off"]=verbs["off"]
    verbs.update(timer_pause=("Timer pausieren","pause the timer"),
                 timer_resume=("Timer fortsetzen","resume the timer"))
    article_text=", ".join(value) if isinstance(value,tuple) else value
    if rule.operation=="shopping_complete":
        return (f"Möchtest du wirklich „{article_text}“ auf „{name}“ abhaken?" if de
                else f"Do you want to mark “{article_text}” complete on “{name}”?")
    verbs.update(relay_on=verbs["on"],relay_off=verbs["off"],
                 vacuum_start=("Reinigung starten","start cleaning"),
                 vacuum_pause=("Reinigung pausieren","pause cleaning"),
                 vacuum_dock=("zur Ladestation schicken","return to the dock"),
                 shopping_add=(f"„{article_text}“ zur Liste hinzufügen",f'add “{article_text}” to the list'),
                 shopping_remove=(f'„{article_text}“ gezielt entfernen',f'remove “{article_text}”'))
    verbs["timer_cancel"]=("Timer abbrechen","cancel the timer")
    if rule.operation=="timer_start":
        seconds=int(Decimal(str(value))*int(rule.factor))
        verbs["timer_start"]=(f"Timer für {seconds} Sekunden starten",f"start the timer for {seconds} seconds")
    if rule.operation not in verbs:
        raise Invalid("Action cannot be confirmed")
    return f"Soll ich {name} ({rule.label}) {verbs[rule.operation][0]}?" if de else f"Should I {verbs[rule.operation][1]} for {name} ({rule.label})?"
