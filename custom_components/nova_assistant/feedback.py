"""Allowlisted diagnostic outcomes and administrator review, without raw errors."""
import hashlib
import json
from .core import Invalid, parse_rules, CONTROL_OPS, exact_read, looks_like_read_command, confirmation_answer

OUTCOMES = frozenset({
    "success", "unresolved", "policy_rejected", "data_unavailable",
    "invalid_output", "timeout", "connection_error", "execution_error",
    "confirmation_required", "cancelled", "no_pending_confirmation",
    "unverified", "command_sent", "simulation", "partial_success", "legacy_unknown",
})

# Only exact, known internal error messages; never store the exception text.
_DATA_ERRORS = frozenset({
    "Unavailable entity", "State is too old", "Unavailable data",
    "Inconsistent power balance", "Source units differ", "Source timestamps differ", "Power units required",
    "No forecast for requested day", "Target unavailable",
    "Current brightness unavailable", "Non-finite number", "Invalid number",
})
_POLICY_ERRORS = frozenset({
    "Permission denied", "Action not explicitly allowed", "Confirmed target changed or is no longer allowed",
    "Every action needs a distinct clause", "Every action needs an unambiguous approved command",
    "Read clause appears to request an action", "Outside thermostat limits",
    "Confirmation cannot be bound to a user/session", "Action cannot be confirmed",
})

def failure_outcome(err, stage):
    if isinstance(err, TimeoutError):
        return "timeout"
    if isinstance(err, Invalid):
        if str(err) in _POLICY_ERRORS:
            return "policy_rejected"
        if stage != "routing" and str(err) in _DATA_ERRORS:
            return "data_unavailable"
        if stage == "routing":
            return "invalid_output"
    # aiohttp transport errors, without requiring aiohttp in pure unit tests.
    if any(c.__module__.startswith("aiohttp.") and c.__name__=="ClientError"
           for c in type(err).__mro__):
        return "connection_error"
    return "execution_error"

def review_record(row, verdict, expected_route, valid_read_ids):
    """Review is an explicit human annotation, never a routing rule."""
    if verdict not in {"correct", "incorrect", "uncertain", "clear"}:
        raise Invalid("Invalid review")
    if expected_route is not None and (verdict!="incorrect" or expected_route not in valid_read_ids):
        raise Invalid("Expected route must be an eligible read intent")
    result=dict(row)
    result.pop("review",None)
    result.pop("expected_route",None)
    if verdict!="clear":
        result["review"]=verdict
        if expected_route is not None:
            result["expected_route"]=expected_route
    return result

def rules_digest(raw_rules):
    return hashlib.sha256(json.dumps(raw_rules,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode("utf-8")).hexdigest()

def propose_read_alias(raw_rules, row, phrase, eligible_read_ids):
    """Build a reviewable draft, never save it or execute any device action."""
    if row.get("review")!="incorrect" or row.get("expected_route") not in eligible_read_ids:
        raise Invalid("Review with an eligible read correction required")
    target=row["expected_route"]
    if not isinstance(phrase,str) or not 1<=len(phrase.strip())<=100 or any(not c.isprintable() for c in phrase):
        raise Invalid("Use one explicit standalone phrase of at most 100 characters")
    phrase=phrase.strip()
    if looks_like_read_command(phrase) or confirmation_answer(phrase) is not None or ";" in phrase:
        raise Invalid("Only standalone read phrases are allowed")
    parsed=parse_rules(raw_rules)
    def norm(text):
        return " ".join(text.casefold().strip().rstrip(".?!").split())
    normalized=norm(phrase)
    if not normalized:
        raise Invalid("Empty read phrase")
    # Reject collisions including disabled rules, so enabling them later cannot introduce ambiguity.
    if any(normalized in {norm(s) for s in (r.label,*r.aliases,*r.fast_aliases,*r.commands)} for r in parsed):
        raise Invalid("Phrase already exists or conflicts")
    selected=next((r for r in parsed if r.id==target and r.enabled and r.operation not in CONTROL_OPS),None)
    if not selected or len(selected.fast_aliases)>=24:
        raise Invalid("Read rule unavailable or alias limit reached")
    draft=[{**r,"fast_aliases":[*r.get("fast_aliases",[]),phrase]} if r["id"]==target else dict(r) for r in raw_rules]
    candidate={r.id:r for r in parse_rules(draft) if r.enabled and r.id in eligible_read_ids}
    if exact_read(phrase,candidate)!=[(target,None)]:
        raise Invalid("Candidate is not an unambiguous exact read")
    return {"rules":draft,"base_sha256":rules_digest(raw_rules),"case":{"text":phrase,"expected":[target]},
            "simulation":True,"source":"exact_read"}
