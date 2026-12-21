"""Fixed synthetic model probes: never access a registry, policy or service."""
import time
from .approvals import ApprovalError
from .followups import normalize
from .light_settings import EFFECT_ALIASES
from .semantic_light import (accept, identify, model_scope, model_input, grounded, gate,
                             safe_metrics, explicit_choices, effect_mentions)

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
    "brightness_symbol":("Kannst du die Beispiel Leuchte auf 40 % stellen?",("brightness",40,None)),
    "color_direct":("Mach bitte die Beispiel Leuchte blau.",("color","blau",None)),
    "effect_plural":("Lasst die Beispiel Leuchte pulsieren.",("effect","breathe",None)),
    "combined_kelvin":("Mach Beispiel Leuchte auf 40 Prozent und 3000 Kelvin",("combined","40;kelvin;3000",None)),
    "cycle":("Lass Beispiel Leuchte die Farben wechseln",("effect","colorloop",None)),
    "cycle_stop":("Stoppe den Farbwechsel von Beispiel Leuchte",("effect","stop_colorloop",None)),
    "brightness_60":("Kannst du Beispiel Leuchte auf 60 % stellen?",("brightness",60,None)),
    "on_settings":("Schalte Beispiel Leuchte an mit 40 Prozent und blau",("on_settings","combined;40;color;blau",None)),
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
        operations,compact=model_scope(text,target,OPERATIONS,EFFECTS) if variant=="auto" else (OPERATIONS,False)
        model_text,model_label=model_input(text,target)
        selected="power" if compact else "choice" if explicit_choices(model_text,operations,EFFECTS) else "effect" if operations=={"effect"} else "compound" if operations and operations<={"combined","on_settings"} else "full"
        provider.last_metrics={}
        started=time.monotonic()
        observed=None
        observed_value=None
        status="unresolved"
        try:
            raw=await provider.classify_light(model_text,model_label,operations,EFFECTS if "effect" in operations else [],compact)
            result=accept(raw,operations)
            if result is not None:
                observed=result[0]
                observed_value=result[1]
                grounded(text,target,*result)
                if observed=="effect" and result[1] not in EFFECTS:
                    result=(observed,EFFECT_ALIASES.get(result[1],result[1]),result[2])
                if observed=="effect" and effect_mentions(model_text,EFFECTS)!={result[1]}:
                    raise ApprovalError("Effect mismatch")
                status="correct" if result==expected else "incorrect"
        except TimeoutError:
            status="timeout"
        except ApprovalError:
            status="rejected"
        seconds=round(time.monotonic()-started,3)
        return {"case":case,"variant":selected,
                "status":status,"seconds":seconds,"within_target":status=="correct" and seconds<=3,
                "expected":expected[0],"observed":observed,
                "expected_value":expected[1],"observed_value":observed_value if status=="correct" else None,
                "metrics":safe_metrics(provider)}
