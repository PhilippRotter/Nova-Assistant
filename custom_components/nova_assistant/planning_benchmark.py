"""Local benchmark for the shared conversation planner, without execution."""

import hashlib
from math import ceil
from types import SimpleNamespace
import time

from aiohttp import ClientError

from homeassistant.util import dt as dt_util

from . import device_commands, semantic_light
from .approvals import ApprovalError, parse_catalog
from .core import CONTROL_OPS, Invalid, confirmation_answer
from .context_transition import MeasurementContext, TurnContext, legacy_history
from .dynamic_history import HistoricalMeasurement
from .replay_results import LightResult, QualityResult, RecorderResult, parse_replay_result
from .dynamic_access import confirm_semantic_measurement, fixed_read_request, plan_dynamic_history, plan_measurement
from .followups import ROOM_MEASUREMENTS, Followups
from .history_access import history_sources
from .light_pilot import CONFIRM_TTL, review as review_light
from .light_regular import requires_confirmation, review_regular_request
from .semantic_contract import ModelSelectionError
from .semantic_query import review_focus
from .shopping_intent import ShoppingAnchor, ShoppingRead, confirmation_variant, implicit_items, model_agrees, valid_items
from .turn_planner import legacy_clauses, plan_local, route_lighting, scope_turn
from .executor import allowed, eligible
from .intent_router import ReadIssue, local_model_url, plan_hybrid

_FIELDS = {"decision","operation","targets","value","period"}
_DECISIONS = {"proposal","no_candidates","no_match","collision","category",
              "wrong_room","no_target","unavailable","policy_denied","invalid","connection_error","timeout","clarify_room",
              "clarify_aggregation","clarify_measurement_scope","orphaned_followup","confirmation_untracked","confirmation_required","cancelled","data_unavailable"}


def validate_cases(cases):
    if not isinstance(cases,list) or not 1<=len(cases)<=20:
        raise Invalid("Expected one to twenty benchmark cases")
    for case in cases:
        if (not isinstance(case,dict) or not {"text","expected"}<=set(case)<={"text","expected","dialog","fixture"}
                or not isinstance(case["text"],str) or not 1<=len(case["text"])<=350):
            raise Invalid("Invalid benchmark case")
        dialog=case.get("dialog")
        if dialog is not None and (not isinstance(dialog,str) or not 1<=len(dialog)<=64):
            raise Invalid("Invalid benchmark dialog")
        parse_replay_result(case.get("fixture"))
        expected=case["expected"]
        if (not isinstance(expected,dict) or set(expected)!=_FIELDS
                or not isinstance(expected["decision"],str) or expected["decision"] not in _DECISIONS
                or not isinstance(expected["targets"],list)
                or not all(isinstance(target,str) and len(target)<=255 for target in expected["targets"])
                or any(value is not None and not isinstance(value,str)
                       for value in (expected["operation"],expected["period"]))
                or (type(expected["value"]) not in (type(None),int,float,str,dict)
                    and not (isinstance(expected["value"],list)
                             and expected["operation"] in device_commands.SHOPPING_OPS
                             and valid_items(tuple(expected["value"]))))):
            raise Invalid("Invalid expected benchmark result")


def _result(decision, proposal=None):
    if proposal is None:
        return dict(decision=decision,operation=None,targets=[],value=None,period=None)
    rule=proposal.rule
    return dict(decision=decision,operation=proposal.operation,targets=list(rule.entities),
                value=proposal.match.value if proposal.match else None,
                period=rule.period if rule.operation in {"forecast","events"} else None)


def _wire(operation,targets,value=None,period=None):
    return dict(decision="proposal",operation=operation,targets=list(targets),value=list(value) if isinstance(value,tuple) else value,period=period)


def _window(window):
    return window.start.isoformat()+"/"+window.end.isoformat()


async def _device(hass,entry,context,options,match):
    if not await allowed(hass,context,match.rule,options,device_command=True):
        raise ReadIssue("policy_denied")
    state=hass.states.get(match.rule.entities[0])
    if not state or state.state in {"unavailable","unknown"}:
        raise ReadIssue("unavailable")
    await device_commands.review(hass,entry,context,options,match,shopping_snapshot=False)
    return _wire(match.rule.operation,match.rule.entities,match.value)


def _history_replay(wire,fixture,request,history,turn,route,remember):
    if fixture is None:
        return wire
    if not isinstance(fixture,RecorderResult):
        return _result("invalid")
    if not fixture.accepts(wire,request.measurement if request else None):
        return _result("data_unavailable")
    if remember and request is not None and history.aggregation in {"mean","min","max"}:
        turn.measurement(MeasurementContext(request,wire["targets"][0],route=route,
                            history=HistoricalMeasurement(request,history.aggregation,history.window)))
    return wire


def _light_wire(reviewed):
    value=reviewed.value
    if reviewed.transition is not None:
        value={"value":value,"transition":reviewed.transition}
    return _wire(reviewed.operation,(reviewed.entity,),value)


async def _plan_case(hass,entry,provider,context,options,rules,reads,text,turn,anchor,light_anchor,
                     pending,prior_light,history_text,fixture):
    now=dt_util.now()
    routing=scope_turn(hass,text,options,rules,now,anchor)
    lighting=route_lighting(hass,options,text,routing,user_id=turn.key[0],session_id=turn.key[1],
                            light_anchor=light_anchor)
    decision=confirmation_answer(text)
    if (decision is None and prior_light and isinstance(prior_light[1],device_commands.Match)
            and prior_light[1].rule.operation in device_commands.SHOPPING_OPS):
        decision=confirmation_variant(text)
    if decision is not None:
        if prior_light is None or prior_light[0]<time.monotonic():
            return _result("confirmation_untracked")
        if not decision:
            return _result("cancelled")
        previous,label=prior_light[1:]
        if isinstance(previous,device_commands.Match):
            if routing.configured_enabled.get(previous.rule.id)!=previous.rule:
                return _result("policy_denied")
            return await _device(hass,entry,context,options,previous)
        current=await review_regular_request(hass,entry,turn.key[0],
            (label,previous.operation,previous.value,previous.transition),
            expected_entity=previous.entity,allow_absolute_wake=previous.allow_absolute_wake)
        if current!=previous:
            return _result("policy_denied")
        if not isinstance(fixture,LightResult) or not fixture.accepts(current):
            return _result("data_unavailable")
        if options["history"]:
            turn.light(current)
        return _light_wire(current)
    if lighting.rejected or lighting.conflict:
        return _result("collision" if lighting.conflict else "policy_denied")
    if lighting.target is not None or lighting.request is not None:
        proposal=None
        if lighting.target is not None:
            proposal=await semantic_light.propose(hass,entry,provider,turn.key[0],text,lighting.target)
            if proposal is None:
                return _result("no_match")
            reviewed=await review_light(hass,entry,turn.key[0],lighting.target.entity,proposal.operation,proposal.value,
                                        proposal.transition,regular=True,allow_absolute_wake=proposal.absolute_brightness)
            label=proposal.parsed[0]
        else:
            reviewed=await review_regular_request(hass,entry,turn.key[0],lighting.request)
            label=lighting.request[0]
        if lighting.mode=="shadow" and proposal is not None:
            return _light_wire(reviewed)
        if not reviewed.already_satisfied and ((proposal is not None and not proposal.grounded)
                or requires_confirmation(options,turn.key[0],reviewed)):
            if fixture is not None:
                return _result("invalid")
            pending[turn.key]=(time.monotonic()+CONFIRM_TTL,reviewed,label)
        elif fixture is not None:
            if not isinstance(fixture,LightResult) or not fixture.accepts(reviewed):
                return _result("data_unavailable")
            if options["history"]:
                turn.light(reviewed)
        elif reviewed.already_satisfied and options["history"]:
            turn.light(reviewed)
        return _light_wire(reviewed)

    local=plan_local(hass,text,routing,reads,now)
    if (prior_light and isinstance(prior_light[1],device_commands.Match)
            and prior_light[1].rule.operation=="shopping_remove"
            and (local.kind.startswith("shopping_") or any(
                match.rule.operation in device_commands.SHOPPING_OPS for match in routing.device_candidates))):
        return _result("cancelled")
    if local.kind=="device":
        if len(routing.device_candidates)!=1 or routing.legacy_exact:
            return _result("collision")
        match=routing.device_candidates[0]
        result=await _device(hass,entry,context,options,match)
        if match.rule.operation in {"shopping_complete","shopping_remove"}:
            pending[turn.key]=(time.monotonic()+45,match,None)
            result["decision"]="confirmation_required"
        elif match.rule.operation=="shopping_add" and options["history"]:
            turn.reads.remember_shopping(turn.key,turn.read_token,ShoppingAnchor(match.rule,turn.fingerprint))
        return result
    if local.kind=="shopping_implicit":
        possible=[r for r in rules if r.operation=="shopping_add" and r.commands]
        if len(possible)!=1 or not await allowed(hass,context,possible[0],options,device_command=True):
            return _result("policy_denied")
        value=implicit_items(text)
        if not await model_agrees(provider,text,value):
            return _result("no_match")
        rule=possible[0]
        match=device_commands.Match(rule,value,rule.commands[0],text,shopping_origin="implicit")
        pending[turn.key]=(time.monotonic()+45,match,None)
        direction=await _device(hass,entry,context,options,match)
        return {**direction,"decision":"confirmation_required"}
    if local.kind=="shopping_clarify":
        return _result("no_candidates")
    if local.kind=="clarify_room":
        if options["history"]:
            turn.reads.clarify_room(turn.key,turn.read_token,routing.room_missing,turn.fingerprint)
        return _result(local.kind)
    if local.kind=="clarify_aggregation":
        turn.measurement(MeasurementContext(anchor.request,anchor.entity_id,route=anchor.route,
                            period=routing.period_question.window))
        return _result(local.kind)
    if local.kind=="orphaned_followup":
        return _result(local.kind)
    if local.kind=="denied":
        return _result("policy_denied")
    if local.kind=="rule_history":
        history=local.history
        rule=reads.get(history.route)
        if (rule is None or history.window is None or
                (routing.fixed_history and (rule.entities!=(anchor.entity_id,) or
                 history.aggregation not in {item.aggregation for item in rule.history_phrases}))):
            return _result("policy_denied")
        if not await allowed(hass,context,rule,options):
            return _result("policy_denied")
        wire=_wire("history_"+history.aggregation,history_sources(rule,history.aggregation),
                   period=_window(history.window))
        request=fixed_read_request(hass,parse_catalog(options["approval_catalog"]),rule) if routing.strict_catalog else None
        return _history_replay(wire,fixture,request,history,turn,rule.id,options["history"])
    if local.kind=="dynamic_history":
        history=local.history
        _,rule,_=await plan_dynamic_history(hass,entry,context,history,options,rules)
        wire=_wire("history_"+history.aggregation,history_sources(rule,history.aggregation),
                   period=_window(history.window))
        return _history_replay(wire,fixture,history.request,history,turn,None,options["history"])
    if local.kind=="measurement":
        request=local.measurement
        expected_entity=None
        try:
            if local.semantic_measurement:
                expected_entity=await confirm_semantic_measurement(hass,entry,provider,context,text,request,options,rules)
                if expected_entity is None:
                    return _result("no_match")
            _,rule,history_route,_,_,quality_rule,_,_=await plan_measurement(
                hass,entry,context,request,options,rules,expected_entity=expected_entity)
        except Invalid as err:
            return _result("policy_denied" if str(err)=="Permission denied" else "unavailable")
        if fixture is not None and (quality_rule is None or not isinstance(fixture,QualityResult)):
            return _result("invalid")
        if isinstance(fixture,QualityResult) and not fixture.accepts(rule.entities[0],quality_rule.quality):
            return _result("data_unavailable")
        if options["history"] and (quality_rule is None or fixture is not None) and request.measurement in ROOM_MEASUREMENTS:
            turn.measurement(MeasurementContext(request,rule.entities[0],route=history_route))
        return _wire("measure_"+request.measurement,rule.entities)
    if local.kind=="measurement_scope_review":
        kind=review_focus(text)
        return _result("clarify_measurement_scope" if await provider.classify_measurement(text,kind) else "no_match")
    if local.kind=="hybrid":
        plan=await plan_hybrid(hass,provider,context,options,rules,reads,text)
        if plan.proposal is None:
            return _result(plan.reason)
        if plan.proposal.match:
            return await _device(hass,entry,context,options,plan.proposal.match)
        return _result("proposal",plan.proposal)

    if local.kind=="exact_read" and all(reads[rid].operation=="list" for rid,_ in routing.legacy_exact):
        rid,value=routing.legacy_exact[0]
        rule=reads[rid]
        if not await allowed(hass,context,rule,options):
            return _result("policy_denied")
        if options["history"]:
            turn.reads.remember_shopping(turn.key,turn.read_token,ShoppingAnchor(rule,turn.fingerprint))
        return _wire("list",rule.entities,{"kind":value.kind,"item":value.item}
                     if isinstance(value,ShoppingRead) else None)
    legacy=await provider.classify(text,reads,history_text,configured_rules=routing.module_configured)
    if len(legacy)>1:
        if any(rid not in reads for rid,_ in legacy):
            return _result("policy_denied")
        legacy_clauses(text,legacy,reads,options)
        steps=[]
        for rid,value in legacy:
            rule=reads[rid]
            if not await allowed(hass,context,rule,options):
                return _result("policy_denied")
            steps.append(_wire(rule.operation,rule.entities,value,
                               rule.period if rule.operation in {"forecast","events"} else None))
        return _wire("multi",[target for step in steps for target in step["targets"]],{"steps":steps})
    rid,value=legacy[0]
    if rid not in reads:
        return _result("no_match")
    rule=reads[rid]
    if not await allowed(hass,context,rule,options):
        return _result("policy_denied")
    if rule.operation in CONTROL_OPS:
        if legacy_clauses(text,legacy,reads,options) is None:
            proposal=_wire(rule.operation,rule.entities,value)
            return {**proposal,"decision":"confirmation_required"}
    elif options["history"] and local.kind=="exact_read":
        state=hass.states.get(rule.entities[0])
        fixed=fixed_read_request(hass,parse_catalog(options["approval_catalog"]),rule)
        if fixed is not None and state is not None and state.state not in ("unknown","unavailable"):
            # Validate the same entity and source before simulating a read anchor.
            try:
                _,_,_,_,_,quality_rule,_,_=await plan_measurement(hass,entry,context,fixed,options,rules)
            except (ApprovalError,Invalid):
                pass
            else:
                if fixture is not None:
                    if not isinstance(fixture,QualityResult) or quality_rule is None:
                        return _result("invalid")
                    if not fixture.accepts(rule.entities[0],quality_rule.quality):
                        return _result("data_unavailable")
                if quality_rule is None or fixture is not None:
                    turn.measurement(MeasurementContext(fixed,rule.entities[0],
                                        route=rule.id if rule.history_phrases else None))
    operation=("read_setpoint" if rule.operation=="read" and rule.attribute=="temperature"
               and rule.entities[0].startswith("climate.") else rule.operation)
    return _wire(operation,rule.entities,value,rule.period if rule.operation in {"forecast","events"} else None)


async def run(hass,provider,context,options,rules,cases,*,entry=None):
    """Run only planning. No service dispatch, pending actions, or diagnostics."""
    validate_cases(cases)
    if not local_model_url(provider.url):
        raise Invalid("Local model endpoint required")
    if entry is None:
        entry=SimpleNamespace(data={},options=options,state=SimpleNamespace(value="loaded"),runtime_data=provider)
    turns=Followups()
    lights=semantic_light.LightContext()
    pending={}
    dialogue_texts={}
    fingerprint=hashlib.sha256(repr(options).encode()).digest()
    rows=[]
    for index,case in enumerate(cases):
        provider.last_metrics={}
        start=time.monotonic()
        dialog=case.get("dialog")
        key=(context.user_id,("dialog",dialog) if dialog else ("case",index),None)
        token,anchor=turns.begin(key,fingerprint)
        light_token,light_anchor=lights.begin(key,fingerprint)
        turn=TurnContext(turns,lights,key,token,light_token,fingerprint)
        prior_light=pending.pop(key,None)
        prior_texts=dialogue_texts.get(key,[])
        history_text=legacy_history(prior_texts,options["history"])
        if options["history"] and dialog:
            dialogue_texts[key]=[*prior_texts,case["text"]][-options["history"]:]
        try:
            reads=await eligible(hass,context,rules,options)
            actual=await _plan_case(hass,entry,provider,context,options,rules,reads,case["text"],
                                    turn,anchor,light_anchor,pending,prior_light,history_text,
                                    parse_replay_result(case.get("fixture")))
        except ReadIssue as issue:
            actual=_result(issue.reason)
        except ModelSelectionError:
            actual=_result("invalid")
        except TimeoutError:
            actual=_result("timeout")
        except ClientError:
            actual=_result("connection_error")
        except (ApprovalError,Invalid):
            actual=_result("policy_denied")
        metrics=provider.last_metrics
        rows.append({"actual":actual,"correct":actual==case["expected"],
                     "seconds":time.monotonic()-start,"model_api":type(metrics.get("api_duration")) is int})
    timings=sorted(row["seconds"] for row in rows)
    return {"simulation":True,"scope":"conversation_planning","cases":rows,
            "correct":sum(row["correct"] for row in rows),"model_api_calls":sum(row["model_api"] for row in rows),
            "p50_seconds":timings[ceil(len(rows)*.5)-1],"p95_seconds":timings[ceil(len(rows)*.95)-1]}
