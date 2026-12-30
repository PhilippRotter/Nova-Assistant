"""Service-free routing shared by the conversation and local benchmark."""
from dataclasses import dataclass
from typing import Literal

from . import device_commands, intent_router, semantic_light
from .approvals import ApprovalError, parse_catalog
from .core import (CONFIRMABLE_OPS, CONTROL_OPS, Invalid, Rule, approved_clauses,
                   confirmation_answer, explicit_control, exact_read, module_aware_history, module_scope)
from .dynamic_access import profiles, resolve_target
from .dynamic_history import HistoricalMeasurement, grounded_history, parse_dynamic_history
from .dynamic_query import Request, parse_request
from .followups import (Anchor, Clarification, PeriodClarification, aggregation_reply, historical_followup,
                        is_aggregation_reply, is_followup, is_period_reply, is_room_reply, is_topic_reply,
                        known_room_reply, missing_room, resolve_followup, room_reply)
from .history_query import HistoryRequest
from .light_pilot import command as light_command
from .light_regular import active_policy, resolve_label
from .light_settings import canonical, effect_name
from .semantic_contract import Target
from .shopping_intent import ShoppingAnchor, followup_items, implicit_items, interpret, list_only, read_query, reporting_only
from .utterance_intent import action_form, non_executable
from .semantic_query import candidate as semantic_candidate, is_setpoint_read, missing_scope, refine_parsed_room, review_focus


@dataclass(frozen=True)
class TurnScope:
    strict_catalog: bool
    configured_enabled: dict[str,Rule]
    module_configured: dict[str,Rule]
    scoped_module: tuple | None
    legacy_exact: list | None
    device_candidates: tuple[device_commands.Match,...]
    room_missing: str | None
    continuation: bool
    followup: Request | None
    history_followup: HistoricalMeasurement | None
    period_question: PeriodClarification | None
    fixed_history: HistoryRequest | None


@dataclass(frozen=True)
class LightingRoute:
    request: tuple | None
    conflict: bool
    target: Target | None
    rejected: bool
    mode: str


@dataclass(frozen=True)
class LocalPlan:
    kind: Literal["device","clarify_room","clarify_aggregation","orphaned_followup","rule_history","denied",
                  "dynamic_history","measurement","measurement_scope_review","shopping_clarify","shopping_implicit","exact_read","hybrid","legacy"]
    history: HistoryRequest | HistoricalMeasurement | None = None
    measurement: Request | None = None
    semantic_measurement: bool = False


def scope_turn(hass,text,options,configured,now,anchor=None):
    # Recognize configured legacy targets even when permission filtering
    # removed them. Never reinterpret a denied exact/historical request.
    configured_enabled={r.id:r for r in configured if r.enabled}
    strict_catalog="approval_catalog" in options
    module_configured={r.id:r for r in configured if r.enabled or r.module}
    scoped_module=module_scope(text,module_configured)
    legacy_exact=exact_read(text,configured_enabled) if strict_catalog else None
    device_candidates=(device_commands.candidates(text,configured)
                       if strict_catalog and not options["allow_control"] and not non_executable(text) else ())
    if strict_catalog and not legacy_exact and not device_candidates and not non_executable(text):
        shopping_query=read_query(text)
        shopping_overview=interpret(text,"Einkaufsliste")==("shopping_status","items")
    else:
        shopping_query=None
        shopping_overview=False
    if shopping_query or shopping_overview:
        from homeassistant.helpers import entity_registry as er

        native_lists={row.entity_id for row in er.async_get(hass).entities.values()
                      if row.platform=="shopping_list" and row.entity_id.startswith("todo.")}
        matches=[r.id for r in configured_enabled.values()
                 if r.operation=="list" and len(r.entities)==1 and r.entities[0] in native_lists]
        if shopping_query and shopping_query.kind=="context_count":
            if (not options["history"] or not isinstance(anchor,ShoppingAnchor)
                    or not matches or configured_enabled.get(matches[0])!=anchor.rule):
                matches=[]
        if matches or shopping_query:
            legacy_exact=([(matches[0],shopping_query)] if len(native_lists)==len(matches)==1
                          else [("unknown",shopping_query)])
    if (strict_catalog and options["history"] and not device_candidates and not legacy_exact
            and isinstance(anchor,ShoppingAnchor) and anchor.rule.operation=="shopping_add"
            and configured_enabled.get(anchor.rule.id)==anchor.rule
            and (value:=followup_items(text)) is not None):
        device_candidates=(device_commands.Match(anchor.rule,value,anchor.rule.commands[0],text,
                                                 shopping_origin="followup"),)
    if strict_catalog and list_only(text):
        device_candidates=tuple(d for d in device_candidates if d.rule.operation in
                                device_commands.SHOPPING_OPS | {"shopping_status"})
    if legacy_exact:
        device_candidates=tuple(d for d in device_candidates
                                if not (d.rule.operation=="shopping_status" and d.value=="items"))
    # Recognized short replies never go through the general router.
    continuation=strict_catalog and (is_followup(text)
        or is_aggregation_reply(text)
        or is_room_reply(text)
        or (isinstance(anchor,Anchor) and not legacy_exact and scoped_module is None
            and (is_topic_reply(text) or is_period_reply(text,now))))
    # Full questions beginning with "in" may be ordinary configured
    # queries. Only reserve explicit room replies or recognized fragments.
    if continuation and is_room_reply(text) and not isinstance(anchor,Clarification):
        continuation=known_room_reply(text,profiles(hass)) and not legacy_exact and scoped_module is None
    # A continuation keeps its classification even when the context is
    # missing. Only a new measurement question may open a room clarification.
    room_missing=(missing_room(text) or missing_scope(text)
                  if strict_catalog and not continuation and not legacy_exact and scoped_module is None else None)
    followup=None
    history_followup=None
    period_question=None
    if continuation and options["history"] and anchor is not None:
        try:
            if isinstance(anchor,Clarification):
                followup=room_reply(text,anchor.measurement)
            elif isinstance(anchor,Anchor):
                catalog=parse_catalog(options["approval_catalog"])
                if resolve_target(hass,catalog,anchor.request)==anchor.entity_id:
                    if anchor.period is not None:
                        history_followup=aggregation_reply(text,anchor.request,anchor.period)
                    else:
                        h=historical_followup(text,anchor.request,now,anchor.history)
                        if isinstance(h,PeriodClarification):
                            period_question=h
                        elif h is not None:
                            history_followup=h
                        elif anchor.history is None:
                            followup=resolve_followup(text,anchor.request)
        except ApprovalError:
            pass
    fixed_history=None
    if history_followup is not None and anchor.route is not None:
        fixed_history=HistoryRequest(anchor.route,history_followup.aggregation,history_followup.window)
    return TurnScope(strict_catalog,configured_enabled,module_configured,scoped_module,legacy_exact,
                     device_candidates,room_missing,continuation,followup,history_followup,period_question,fixed_history)


def route_lighting(hass,options,text,routing,*,user_id,session_id,light_anchor=None,
                   pilot_seq=None,pilot_pending=None,pilot_armed=False,pilot_running=False):
    strict_catalog,device_candidates,legacy_exact,module_configured=(
        routing.strict_catalog,routing.device_candidates,routing.legacy_exact,routing.module_configured)
    decision=confirmation_answer(text)
    reporting=(intent_router.reporting_shape(text) or non_executable(text) or list_only(text)
               or implicit_items(text) is not None or followup_items(text) is not None)
    light_request=(light_command(text)
                   if strict_catalog and not device_candidates and not reporting else None)
    non_light=bool(strict_catalog and not device_candidates
                   and (light_request or intent_router.write_shape(text))
                   and intent_router.names_non_light(hass,text))
    # An exact light label can also name a helper, such as the
    # backing input_boolean of a template light. Keep the light
    # rejection boundary instead of reinterpreting the command.
    light_conflict=bool(non_light and light_request and resolve_label(hass,light_request[0]))
    if non_light and not light_conflict:
        light_request=None
    # The semantic route may recover a malformed exact target or an
    # unrecognized effect, but never a denied permission or a failed
    # service. Exact working commands and armed pilots take priority.
    semantic_target=None
    semantic_rejected=False
    light_mode=semantic_light.mode(options)
    if (strict_catalog and not device_candidates and not non_light and not reporting and light_mode!="off" and pilot_seq is None
            and pilot_pending is None and not pilot_armed and not pilot_running
            and decision is None and not legacy_exact and not exact_read(text,module_configured)
            and user_id and session_id
            and (light_request is None or active_policy(options,user_id) is not None)):
        exact_eid=resolve_label(hass,light_request[0]) if light_request else None
        unknown_effect=False
        if exact_eid and light_request[1]=="effect":
            try:
                grant=parse_catalog(options["approval_catalog"]).entries.get(exact_eid)
                ids=grant.members if grant and grant.members else (exact_eid,)
                value=canonical("effect",light_request[2])
                unknown_effect=any(not (st:=hass.states.get(eid)) or
                    effect_name(st,value) is None for eid in ids)
            except ApprovalError:
                pass
        if not light_request or not exact_eid or unknown_effect:
            try:
                semantic_target=semantic_light.candidate(hass,options,user_id,text,
                    light_anchor if options["history"] else None)
            except ApprovalError:
                semantic_rejected=True
    return LightingRoute(light_request,light_conflict,semantic_target,semantic_rejected,light_mode)


def plan_local(hass,text,routing,rules,now):
    """Choose the non-light route in exactly the conversation's dispatch order."""
    if routing.device_candidates:
        return LocalPlan("device")
    if routing.strict_catalog and not routing.legacy_exact and implicit_items(text) is not None:
        return LocalPlan("shopping_implicit")
    if routing.strict_catalog and not routing.legacy_exact and followup_items(text) is not None:
        return LocalPlan("shopping_clarify")
    if routing.strict_catalog and list_only(text) and not routing.legacy_exact:
        return LocalPlan("hybrid" if reporting_only(text) else "shopping_clarify")
    if routing.strict_catalog and action_form(text):
        return LocalPlan("hybrid")
    if routing.room_missing is not None:
        return LocalPlan("clarify_room")
    if routing.period_question is not None:
        return LocalPlan("clarify_aggregation")
    if routing.continuation and routing.followup is None and routing.history_followup is None:
        return LocalPlan("orphaned_followup")
    historical=routing.fixed_history or (not routing.continuation and module_aware_history(
        text,routing.module_configured,routing.configured_enabled if routing.strict_catalog else rules,now))
    if historical:
        return LocalPlan("rule_history",history=historical)
    if not routing.continuation and routing.legacy_exact and any(rid not in rules for rid,_ in routing.legacy_exact):
        return LocalPlan("denied")
    fallback=routing.strict_catalog and not routing.legacy_exact and routing.scoped_module is None
    query=routing.history_followup or (parse_dynamic_history(text,now) if fallback and not routing.continuation else None)
    if query is not None:
        return LocalPlan("dynamic_history",history=query)
    if routing.followup is not None:
        return LocalPlan("measurement",measurement=routing.followup)
    if fallback:
        if is_setpoint_read(text):
            return LocalPlan("hybrid")
        query=grounded_history(text,profiles(hass),now)
        if query is not None:
            return LocalPlan("dynamic_history",history=query)
        request=parse_request(text)
        if request is not None:
            return LocalPlan("measurement",measurement=refine_parsed_room(request,profiles(hass)))
        try:
            request=semantic_candidate(text,profiles(hass))
        except ApprovalError:
            if review_focus(text):
                # Preserve the unresolved scope. Do not re-run selection with
                # a shortened utterance or choose another configured source.
                return LocalPlan("measurement_scope_review")
            raise
        if request is not None:
            return LocalPlan("measurement",measurement=request,semantic_measurement=True)
        return LocalPlan("hybrid")
    if routing.legacy_exact:
        return LocalPlan("exact_read")
    return LocalPlan("legacy")

def legacy_clauses(text,plan,rules,options):
    """Return guarded ordered clauses, or None when the existing gate needs confirmation."""
    if not any(rules[rid].operation in CONTROL_OPS for rid,_ in plan):
        return [text]*len(plan)
    try:
        return approved_clauses(text,plan,rules)
    except Invalid:
        rid,_=plan[0]
        if (len(plan)==1 and options["confirm_semantic_writes"]
                and rules[rid].operation in CONFIRMABLE_OPS and explicit_control(text)):
            return None
        raise
