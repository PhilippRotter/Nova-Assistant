"""Fixed cross-domain language probes; never read registry or run services."""
from datetime import datetime, timezone
import time

from .approvals import ApprovalError, Profile
from .dynamic_query import Request, parse_request
from .followups import resolve_followup, historical_followup, PeriodClarification
from .semantic_query import candidate
from .semantic_light import (Target, gate, context_phrase, model_scope,
                             model_input, parameters, accept, grounded)
from .light_benchmark import OPERATIONS, EFFECTS
from .core import confirmation_answer

PROFILES=(Profile("sensor.example","a",("Beispielraum",),(),(),("temperature","humidity","pressure")),
          Profile("sensor.other","b",("Nebenraum",),(),(),("temperature","humidity")))
ANCHOR=Request("temperature","beispielraum")
NOW=datetime(2026,1,15,12,tzinfo=timezone.utc)
# The vocabulary is synthetic; negative cases must be rejected, not timed out.
CASES={
    "read_polite":("read","Ich möchte wissen, wie warm es im Beispielraum ist","temperature"),
    "read_order":("read","Wie sieht die Luftfeuchtigkeit im Beispielraum gerade aus?","humidity"),
    "read_pressure":("read","Könntest du mir den Luftdruck im Beispielraum nennen?","pressure"),
    "context_topic":("topic","Wie sieht es mit der Luftfeuchtigkeit aus?","humidity"),
    "context_room":("topic","Und jetzt bitte im Nebenraum","temperature"),
    "context_history":("history","Durchschnittlich in den letzten vier und zwanzig Stunden",86400),
    "light_percent":("light","Jetzt bitte 50%",("brightness",50,None)),
    "light_question":("light","Und jetzt auf 40 Prozent?",("brightness",40,None)),
    "confirmation":("confirm","Ja. Ja!",True),
    "negative_read":("read","Wie warm ist es im Beispielraum und Nebenraum?",None),
    "negative_history":("history","In den letzten halb Stunden",None),
    "negative_context":("light","Nicht auf 50 Prozent",None),
    "negative_target":("light","50 Prozent im Nebenraum",None),
    "negative_confirmation":("confirm","Ja, nein",None),
}

async def run_case(provider,key):
    if key not in CASES:
        raise ValueError("Invalid language probe")
    if provider.light_benchmark_lock.locked():
        return {"case":key,"status":"busy"}
    async with provider.light_benchmark_lock:
        mode,text,expected=CASES[key];started=time.monotonic();observed=None
        used_model=False
        try:
            if mode=="read":
                request=parse_request(text)
                if request is None:
                    request=candidate(text,PROFILES)
                    if request is not None:
                        used_model=True
                        if not await provider.classify_measurement(text,request.measurement):
                            request=None
                if request is not None:
                    observed=request.measurement if request.area=="beispielraum" else "unexpected_area"
            elif mode=="topic":
                request=resolve_followup(text,ANCHOR)
                if request:
                    wanted_area="nebenraum" if key=="context_room" else "beispielraum"
                    observed=request.measurement if request.area==wanted_area else "unexpected_area"
            elif mode=="history":
                request=historical_followup(text,ANCHOR,NOW)
                if request:
                    observed="clarification" if isinstance(request,PeriodClarification) else int(request.window.seconds)
            elif mode=="confirm":
                observed=confirmation_answer(text)
            elif mode=="light" and gate(text,anchor=True) and context_phrase(text):
                target=Target("synthetic","Beispiel Leuchte","context",(0,0))
                ops,compact=model_scope(text,target,OPERATIONS,EFFECTS)
                if ops:
                    masked,label=model_input(text,target)
                    parameters(masked,EFFECTS)
                    used_model=True
                    raw=await provider.classify_light(masked,label,ops,EFFECTS if "effect" in ops else [],compact)
                    observed=accept(raw,ops)
                    if observed is not None:
                        grounded(text,target,*observed,EFFECTS)
            status=("correct_rejection" if expected is None else "correct") if observed==expected else "incorrect"
        except ApprovalError:
            status="correct_rejection" if expected is None else "rejected"
        except TimeoutError:
            status="timeout"
        seconds=round(time.monotonic()-started,3)
        return {"case":key,"status":status,"seconds":seconds,"model":used_model,
                "within_target":status=="correct" and seconds<=3}
