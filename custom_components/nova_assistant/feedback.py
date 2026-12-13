"""Allowlisted diagnostic outcomes and administrator review, without raw errors."""
from .core import Invalid

OUTCOMES = frozenset({
    "success", "unresolved", "policy_rejected", "data_unavailable",
    "invalid_output", "timeout", "connection_error", "execution_error",
    "confirmation_required", "cancelled", "no_pending_confirmation",
    "unverified", "partial_success", "legacy_unknown",
})

# Only exact, known internal error messages; never store the exception text.
_DATA_ERRORS = frozenset({
    "Unavailable entity", "State is too old", "Unavailable data",
    "Inconsistent power balance", "Source units differ", "Power units required",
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
