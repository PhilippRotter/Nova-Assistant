"""Fixed synthetic model probes: never access a registry, policy or service."""
import time
from .approvals import ApprovalError
from .followups import normalize
from .light_settings import EFFECT_ALIASES
from .semantic_light import (accept, identify, model_scope, model_input, grounded, gate,
                             safe_metrics, explicit_choices, effect_mentions, parameters, joined_compound_valid)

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
    "kelvin_grouped":("Stelle Beispiel Leuchte auf 3.000 Kelvin",("kelvin",3000,None)),
    "kelvin_split":("Stelle Beispiel Leuchte auf drei tausend Kelvin",("kelvin",3000,None)),
    "combined_clause":("Stelle Beispiel Leuchte auf 30% und mache sie blau",("combined","30;color;blau",None)),
    "warm_white":("Mach Beispiel Leuchte warmweiß",("kelvin",2700,None)),
    "neutral_white":("Mach Beispiel Leuchte neutralweiß",("kelvin",4000,None)),
    "cool_white":("Mach Beispiel Leuchte kaltweiß",("kelvin",6000,None)),
    "transition":("Stelle Beispiel Leuchte auf 30 Prozent mit Übergang von drei Sekunden",("brightness",30,3)),
    "rgb":("Stelle Beispiel Leuchte auf RGB 10, 20, 200",("rgb","10,20,200",None)),
    "rgbw":("Stelle Beispiel Leuchte auf RGBW 10, 20, 200, 30",("rgbw","10,20,200,30",None)),
    "rgbww":("Stelle Beispiel Leuchte auf RGBWW 10, 20, 200, 30, 40",("rgbww","10,20,200,30,40",None)),
    "power_transition":("Schalte Beispiel Leuchte aus mit Übergang von 3 Sekunden",("off",None,3)),
    "color_change":("Wechsel die Farbe von Beispiel Leuchte auf blau",("color","blau",None)),
}
NEGATIVE_CASES={
    "negative_negation":"Schalte Beispiel Leuchte nicht ein",
    "negative_other_target":"Schalte Beispiel Leuchte an und schalte Andere Leuchte aus",
    "negative_conflicting":"Mach Beispiel Leuchte rot und blau",
    "negative_decimal":"Stelle Beispiel Leuchte auf 3,5 Kelvin",
    "negative_delay":"Schalte Beispiel Leuchte in fünf Sekunden ein",
    "negative_wrong_rgb":"Stelle Beispiel Leuchte auf RGB 10, 20",
    "negative_join":"Stelle Beispiel Leuchte auf 30 Prozent und mache sie aus",
    "negative_effect":"Mach Beispiel Leuchte blau mit Effekt beliebig",
}
ALL_CASES=tuple(CASES)+tuple(NEGATIVE_CASES)

async def run_case(provider,case,variant="auto"):
    # The caller selects only a fixed case and a bounded schema variant.
    # No raw user text, model output, IDs or services can be supplied.
    if case not in ALL_CASES or variant not in ("auto","full"):
        raise ValueError("Invalid benchmark case")
    if provider.light_benchmark_lock.locked():
        return {"case":case,"status":"busy"}
    async with provider.light_benchmark_lock:
        text,expected=CASES[case] if case in CASES else (NEGATIVE_CASES[case],None)
        selected="gate"
        provider.last_metrics={}
        started=time.monotonic()
        observed=None
        observed_value=None
        status="unresolved"
        try:
            target=identify(text,{"synthetic":(normalize(LABEL),),"other":("andere leuchte",)})
            if target is None or not gate(text):
                raise ApprovalError("Ambiguous synthetic request")
            scoped,compact=model_scope(text,target,OPERATIONS,EFFECTS)
            if not scoped:
                raise ApprovalError("Unsupported scope")
            model_text,model_label=model_input(text,target)
            parameters(model_text,EFFECTS)
            if not joined_compound_valid(model_text,EFFECTS):
                raise ApprovalError("Incomplete compound")
            operations,compact=(scoped,compact) if variant=="auto" else (OPERATIONS,False)
            selected="power" if compact else "choice" if explicit_choices(model_text,operations,EFFECTS) else "effect" if operations=={"effect"} else "compound" if operations and operations<={"combined","on_settings"} else "full"
            raw=await provider.classify_light(model_text,model_label,operations,EFFECTS if "effect" in operations else [],compact)
            result=accept(raw,operations)
            if result is not None:
                observed=result[0]
                observed_value=result[1]
                grounded(text,target,*result,EFFECTS)
                if observed=="effect" and result[1] not in EFFECTS:
                    result=(observed,EFFECT_ALIASES.get(result[1],result[1]),result[2])
                if observed=="effect" and effect_mentions(model_text,EFFECTS)!={result[1]}:
                    raise ApprovalError("Effect mismatch")
                status="correct" if result==expected else "incorrect"
        except TimeoutError:
            status="timeout"
        except ApprovalError:
            status="rejected"
        if expected is None and status in ("rejected","unresolved"):
            status="correct_rejection"
        seconds=round(time.monotonic()-started,3)
        return {"case":case,"variant":selected,
                "status":status,"seconds":seconds,"within_target":status=="correct" and seconds<=3,
                "expected":expected[0] if expected else "reject","observed":observed,
                "expected_value":expected[1] if expected else None,"observed_value":observed_value if status=="correct" else None,
                "metrics":safe_metrics(provider)}
