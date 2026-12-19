"""Fixed synthetic model probes: never access a registry, policy or service."""
import time
from .approvals import ApprovalError
from .followups import normalize
from .semantic_light import (accept, identify, power_only, grounded, gate,
                             safe_metrics)

LABEL="Beispiel Leuchte"
OPERATIONS=frozenset({"on","off","toggle","brightness","brightness_step","kelvin",
                      "color","rgb","rgbw","rgbww","effect","combined","on_settings"})
EFFECTS=["breathe","colorloop","stop_colorloop"]
CASES={
    "on":("Kannst du bitte Beispiel Leuchte einschalten?",("on",None,None)),
    "off":("Könntest du Beispiel Leuchte bitte ausschalten?",("off",None,None)),
    "brightness":("Kannst du Beispiel Leuchte auf vierzig Prozent stellen?",("brightness",40,None)),
    "relative":("Mach bitte Beispiel Leuchte um fünfzehn Prozent heller",("brightness_step",15,None)),
    "kelvin":("Kannst du Beispiel Leuchte auf dreitausend Kelvin stellen?",("kelvin",3000,None)),
    "color":("Kannst du Beispiel Leuchte bitte blau machen?",("color","blau",None)),
    "effect":("Lass Beispiel Leuchte pulsieren",("effect","breathe",None)),
    "combined":("Kannst du Beispiel Leuchte auf 40 Prozent und rot stellen?",("combined","40;color;rot",None)),
}

async def run_case(provider,case,variant="auto"):
    # The caller selects only a fixed case and a bounded schema variant.
    # No raw user text, model output, IDs or services can be supplied.
    if case not in CASES or variant not in ("auto","full"):
        raise ValueError("Invalid benchmark case")
    if provider.light_benchmark_lock.locked():
        return {"case":case,"status":"busy"}
    async with provider.light_benchmark_lock:
        text,expected=CASES[case]
        target=identify(text,{"synthetic":(normalize(LABEL),)})
        if target is None or not gate(text):
            raise ValueError("Invalid synthetic benchmark")
        compact=variant=="auto" and power_only(text,target)
        operations=OPERATIONS&{"on","off"} if compact else OPERATIONS
        provider.last_metrics={}
        started=time.monotonic()
        observed=None
        status="unresolved"
        try:
            raw=await provider.classify_light(text,LABEL,operations,[] if compact else EFFECTS,compact)
            result=accept(raw,operations)
            if result is not None:
                observed=result[0]
                grounded(text,target,*result)
                status="correct" if result==expected else "incorrect"
        except TimeoutError:
            status="timeout"
        except ApprovalError:
            status="rejected"
        seconds=round(time.monotonic()-started,3)
        return {"case":case,"variant":"power" if compact else "full",
                "status":status,"seconds":seconds,"within_target":status=="correct" and seconds<=3,
                "expected":expected[0],"observed":observed,
                "metrics":safe_metrics(provider)}
