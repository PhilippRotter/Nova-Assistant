"""Native conversation entity. The original HA pipeline remains independent."""
import logging
import hashlib
import time
from homeassistant.components import conversation
from homeassistant.components.conversation import ChatLog, ConversationEntity, ConversationInput, ConversationResult
from homeassistant.components.conversation.chat_log import AssistantContent
from .const import DEFAULTS
from .core import CONTROL_OPS, CONFIRMABLE_OPS, Invalid, parse_rules, approved_clauses, confirmation_answer, explicit_control, knowledge_safe, looks_like_read_command
from .confirmation import question
from .feedback import failure_outcome
from .executor import eligible, execute, execute_native_device, msg, quality_failure
from .core import module_aware_history
from .history_access import read_history
from homeassistant.util import dt as dt_util
from .data_quality import QualityError
from .knowledge import answer_knowledge
from .approvals import ApprovalError, parse_catalog
from .dynamic_query import UNITS, parse_request
from .dynamic_access import read_dynamic, read_dynamic_history, profiles, resolve_target, fixed_read_request
from .dynamic_history import HistoricalMeasurement, parse_dynamic_history
from .history_query import HistoryRequest
from .followups import (is_followup, resolve_followup, ROOM_MEASUREMENTS, Anchor, Clarification,
                        PeriodClarification, historical_followup, aggregation_reply, missing_room,
                        room_reply, is_room_reply, is_aggregation_reply, known_room_reply, is_topic_reply, is_period_reply)
from .semantic_query import candidate as semantic_candidate, measurement_cues
from .read_names import has_light_location
from .core import exact_read, module_scope
from .light_pilot import command as light_command, prepare as prepare_light, execute_confirmed as execute_light, question as light_question, ExecutionResult
from .light_regular import prepare_regular, requires_confirmation, resolve_label, active_policy, options_for as light_options
from .light_settings import EffectUnavailable, effect_name, canonical
from . import device_commands, intent_router, semantic_light
from .light_pilot import review as review_light, phrases as light_phrases
_LOGGER=logging.getLogger(__name__)

def light_feedback(result,reviewed,language):
    """Separate service acceptance from physical state verification."""
    count=len(reviewed.members)
    if result is ExecutionResult.VERIFIED:
        answer=msg(language,f"Lichtgruppe: Zielzustand aller {count} Leuchten in Home Assistant bestätigt.",f"Light group: target state verified for all {count} lights in Home Assistant.") if count else msg(language,"Licht: Zielzustand in Home Assistant bestätigt.","Light: target state verified in Home Assistant.")
        return True,"success",answer
    if result is ExecutionResult.SENT:
        answer=msg(language,f"Lichteffekt-Befehl für {count} Leuchten von Home Assistant angenommen. Ausführung am Gerät nicht überprüfbar.",f"Home Assistant accepted the light effect command for {count} lights. Device execution cannot be verified.") if count else msg(language,"Lichteffekt-Befehl von Home Assistant angenommen. Ausführung am Gerät nicht überprüfbar.","Home Assistant accepted the light effect command. Device execution cannot be verified.")
        return False,"command_sent",answer
    if result is ExecutionResult.FAILED:
        return False,"execution_error",msg(language,"Lichtaktion: Dienstaufruf fehlgeschlagen. Teiländerungen sind möglich. Bitte prüfe die Leuchten.","Light action: service call failed. Partial changes are possible. Please check the lights.")
    answer=msg(language,"Lichtgruppe: Nicht alle Zielzustände bestätigt. Teiländerungen sind möglich. Bitte prüfe alle Leuchten.","Light group: not all target states verified. Partial changes are possible. Please check all lights.") if count else msg(language,"Lichtaktion: Zielzustand nicht bestätigt. Bitte prüfe das Gerät.","Light action: target state not verified. Please check the device.")
    return False,"unverified",answer


def light_already_feedback(reviewed,language):
    count=len(reviewed.members)
    return msg(language,f"Der gewünschte Zustand ist bereits bei allen {count} Leuchten erreicht.",
               f"The requested state is already reached for all {count} lights.") if count else msg(
               language,"Die Leuchte ist bereits wie gewünscht eingestellt.","The light is already in the requested state.")


def add_model_timings(timings,provider):
    metrics=provider.last_metrics
    for field in ("load_duration","prompt_eval_duration","eval_duration","api_duration","total_duration","overhead_duration","queue_duration"):
        if type(metrics.get(field)) is int and metrics[field]>=0:
            timings[field.replace("_duration","_seconds")]=metrics[field]/1e9
    if metrics.get("timeout_phase") in ("queue","headers","body"):
        timings["timeout_phase"]=metrics["timeout_phase"]
    if metrics.get("variant") in ("power","full","effect","compound","choice"):
        timings["model_variant"]=metrics["variant"]


async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([NovaConversation(entry)])

class NovaConversation(ConversationEntity):
    _attr_name="Nova Assistant"
    _attr_should_poll=False
    def __init__(self,entry):
        self.entry=entry
        self._attr_unique_id=entry.entry_id
        self.provider=entry.runtime_data
        self.options={**DEFAULTS,**entry.data,**entry.options}
        self._attr_supported_features=conversation.ConversationEntityFeature.CONTROL if self.options['allow_control'] else conversation.ConversationEntityFeature(0)
    @property
    def supported_languages(self):
        return ["de","en"]
    async def _scoped_device(self, user_input, options, key, token, match, language):
        if self.provider.light_pilot.arm or self.provider.light_pilot.running:
            raise device_commands.AmbiguousCommand("Another action is armed")
        reviewed=await device_commands.review(self.hass,self.entry,user_input.context,options,match)
        if not self.provider.followups.is_current(key,token) or self.entry.runtime_data is not self.provider:
            raise ApprovalError("Command turn changed")
        if reviewed.reading is not None:
            answer=reviewed.label+": "+msg(language,*reviewed.reading)
            if match.rule.operation in device_commands.DEVICE_PREVIEW_OPS:
                return msg(language,"Simulation. ","Simulation. ")+answer,False,"simulation"
            return answer,True,"success"
        answer=question(self.hass,match.rule,match.value,language)
        self.provider.pending.set(key,match.rule,reviewed,device_command=True)
        return answer,False,"confirmation_required"

    async def _async_handle_message(self,user_input:ConversationInput,chat_log:ChatLog)->ConversationResult:
        options={**DEFAULTS,**self.entry.data,**self.entry.options}
        language=user_input.language or "de"
        start=time.monotonic()
        answer=msg(language,"Ich konnte die Anfrage nicht sicher zuordnen. Was genau möchtest du wissen?","I could not identify the request safely. What do you mean?")
        plan=[]
        self.provider.last_metrics={}
        success=False
        timings={}
        quality_details=[]
        outcome='unresolved'
        stage='eligibility'
        try:
            # Consume old context before the first await. Concurrent or
            # unsuccessful turns must not restore a superseded anchor.
            key=(user_input.context.user_id if user_input.context else None,chat_log.conversation_id,user_input.device_id)
            fingerprint=hashlib.sha256(repr(options).encode()).digest()
            token,anchor=self.provider.followups.begin(key,fingerprint)
            light_token,light_anchor=self.provider.light_context.begin(key,fingerprint)
            pilot=self.provider.light_pilot
            pilot_seq,pilot_pending=pilot.begin(key)
            pilot_generation=pilot.seq
            configured=parse_rules(options["rules"])
            rules=await eligible(self.hass,user_input.context,configured,options)
            # Recognize configured legacy targets even when permission filtering
            # removed them. Never reinterpret a denied exact/historical request.
            configured_enabled={r.id:r for r in configured if r.enabled}
            strict_catalog="approval_catalog" in options
            module_configured={r.id:r for r in configured if r.enabled or r.module}
            scoped_module=module_scope(user_input.text,module_configured)
            legacy_exact=exact_read(user_input.text,configured_enabled) if strict_catalog else None
            timings["eligibility_seconds"]=time.monotonic()-start
            pending=self.provider.pending.pop(key)
            device_candidates=device_commands.candidates(user_input.text,configured) if strict_catalog and not options["allow_control"] else ()
            # Recognized short replies never go through the general router.
            room_missing=missing_room(user_input.text) if strict_catalog and not legacy_exact and scoped_module is None else None
            continuation=strict_catalog and (is_followup(user_input.text)
                or is_aggregation_reply(user_input.text)
                or is_room_reply(user_input.text)
                or (isinstance(anchor,Anchor) and not legacy_exact and scoped_module is None
                    and (is_topic_reply(user_input.text) or is_period_reply(user_input.text,dt_util.now()))))
            # Full questions beginning with "in" may be ordinary configured
            # queries. Only reserve explicit room replies or recognized fragments.
            if continuation and is_room_reply(user_input.text) and not isinstance(anchor,Clarification):
                continuation=known_room_reply(user_input.text,profiles(self.hass)) and not legacy_exact and scoped_module is None
            followup=None
            history_followup=None
            period_question=None
            if continuation and options["history"] and anchor is not None:
                try:
                    if isinstance(anchor,Clarification):
                        followup=room_reply(user_input.text,anchor.measurement)
                    elif isinstance(anchor,Anchor):
                        catalog=parse_catalog(options["approval_catalog"])
                        if resolve_target(self.hass,catalog,anchor.request)==anchor.entity_id:
                            if anchor.period is not None:
                                history_followup=aggregation_reply(user_input.text,anchor.request,anchor.period)
                            else:
                                h=historical_followup(user_input.text,anchor.request,dt_util.now(),anchor.history)
                                if isinstance(h,PeriodClarification):
                                    period_question=h
                                elif h is not None:
                                    history_followup=h
                                elif anchor.history is None:
                                    followup=resolve_followup(user_input.text,anchor.request)
                except ApprovalError:
                    pass
            fixed_history=None
            if history_followup is not None and anchor.route is not None:
                fixed_history=HistoryRequest(anchor.route,history_followup.aggregation,history_followup.window)
            request=followup
            query=history_followup
            decision=confirmation_answer(user_input.text)
            if pilot_pending is not None and decision is not True:
                # A cancel or unrelated owner turn discards the one-shot arm.
                pilot.clear()
            reporting=intent_router.reporting_shape(user_input.text)
            light_request=(light_command(user_input.text)
                           if strict_catalog and not device_candidates and not reporting else None)
            non_light=bool(strict_catalog and not device_candidates
                           and (light_request or intent_router.write_shape(user_input.text))
                           and intent_router.names_non_light(self.hass,user_input.text))
            # An exact light label can also name a helper, such as the
            # backing input_boolean of a template light. Keep the light
            # rejection boundary instead of reinterpreting the command.
            light_conflict=bool(non_light and light_request and resolve_label(self.hass,light_request[0]))
            if non_light and not light_conflict:
                light_request=None
            # The semantic route may recover a malformed exact target or an
            # unrecognized effect, but never a denied permission or a failed
            # service. Exact working commands and armed pilots take priority.
            semantic_target=None
            semantic_rejected=False
            light_mode=semantic_light.mode(options)
            if (strict_catalog and not device_candidates and not non_light and not reporting and light_mode!="off" and pilot_seq is None
                    and pilot_pending is None and not pilot.arm and not pilot.running
                    and decision is None and not legacy_exact and not exact_read(user_input.text,module_configured)
                    and key[0] and key[1]
                    and (light_request is None or active_policy(options,key[0]) is not None)):
                exact_eid=resolve_label(self.hass,light_request[0]) if light_request else None
                unknown_effect=False
                if exact_eid and light_request[1]=="effect":
                    try:
                        grant=parse_catalog(options["approval_catalog"]).entries.get(exact_eid)
                        ids=grant.members if grant and grant.members else (exact_eid,)
                        value=canonical("effect",light_request[2])
                        unknown_effect=any(not (st:=self.hass.states.get(eid)) or
                            effect_name(st,value) is None for eid in ids)
                    except ApprovalError:
                        pass
                if not light_request or not exact_eid or unknown_effect:
                    try:
                        semantic_target=semantic_light.candidate(self.hass,options,key[0],user_input.text,
                            light_anchor if options["history"] else None)
                    except ApprovalError:
                        semantic_rejected=True
            if pilot_pending is not None and decision is not None:
                timings["source"]="light_pilot"
                if not decision:
                    outcome="cancelled"
                    answer=msg(language,"Lichtaktion abgebrochen.","Light action cancelled.")
                else:
                    stage="execution"
                    try:
                        result=await execute_light(self.hass,self.entry,pilot,key,pilot_seq,pilot_pending,user_input.context)
                        success,outcome,answer=light_feedback(result,pilot_pending[2],language)
                        if success and options["history"]:
                            self.provider.light_context.remember(key,light_token,fingerprint,pilot_pending[2])
                    except ApprovalError:
                        outcome="policy_rejected"
                        answer=msg(language,"Lichtaktion nicht mehr freigegeben. Keine Aktion ausgeführt.","Light action no longer approved. No action executed.")
            elif semantic_rejected:
                timings["source"]="semantic_light"
                outcome="policy_rejected"
                answer=(msg(language,"Diese Lichtaktion ist nicht für den Einzeltest freigegeben.","This light action is not approved for the single-action pilot.") if light_request is not None else
                    msg(language,"Das Lichtziel ist nicht eindeutig oder nicht freigegeben. Bitte nenne genau eine Leuchte oder freigegebene Lichtgruppe.","The light target is ambiguous or not approved. Please name one light or approved light group."))
            elif semantic_target is not None:
                stage="routing"
                started=time.monotonic()
                timings["source"]="semantic_light_shadow" if light_mode=="shadow" else "semantic_light"
                try:
                    proposal=await semantic_light.propose(self.hass,self.entry,self.provider,key[0],user_input.text,semantic_target)
                    timings["routing_seconds"]=time.monotonic()-started
                    if proposal is None:
                        answer=msg(language,"Welche Lichtaktion genau? Bitte nenne den gewünschten Wert oder Effekt.","Which lighting action? Please specify the value or effect.")
                    elif options!=light_options(self.entry) or pilot_generation!=pilot.seq or pilot.arm or pilot.running:
                        raise ApprovalError("Lighting context changed")
                    elif light_mode=="shadow":
                        reviewed=await review_light(self.hass,self.entry,key[0],semantic_target.entity,
                            proposal.operation,proposal.value,proposal.transition,regular=True,allow_absolute_wake=proposal.absolute_brightness)
                        outcome="simulation"
                        de,en=light_phrases(reviewed)
                        count=len(reviewed.members)
                        members=msg(language,f" (alle {count} Leuchten)",f" (all {count} lights)") if count else ""
                        confirm_needed=not proposal.grounded or requires_confirmation(light_options(self.entry),key[0],reviewed)
                        confirmation=msg(language," Im Aktivbetrieb mit Bestätigung."," Confirmation required in active mode.") if confirm_needed else msg(language," Im Aktivbetrieb ohne Bestätigung."," No confirmation in active mode.")
                        answer=msg(language,"Simulation – keine Aktion. Erkannt: ","Simulation – no action. Recognized: ")+msg(language,de,en)+members+"."+confirmation
                    else:
                        reviewed=await prepare_regular(self.hass,self.entry,pilot,key,pilot_generation,
                            proposal.parsed,expected_entity=semantic_target.entity,allow_absolute_wake=proposal.absolute_brightness)
                        if reviewed.already_satisfied:
                            success,outcome,answer=True,"success",light_already_feedback(reviewed,language)
                            if options["history"]:
                                self.provider.light_context.remember(key,light_token,fingerprint,reviewed)
                        elif not proposal.grounded or requires_confirmation(light_options(self.entry),key[0],reviewed):
                            answer=light_question(reviewed,language)
                            outcome="confirmation_required"
                        else:
                            seq,immediate=pilot.begin(key)
                            stage="execution"
                            result=await execute_light(self.hass,self.entry,pilot,key,seq,immediate,user_input.context)
                            success,outcome,answer=light_feedback(result,reviewed,language)
                            if success and options["history"]:
                                self.provider.light_context.remember(key,light_token,fingerprint,reviewed)
                except ApprovalError:
                    outcome="policy_rejected"
                    answer=msg(language,"Die Lichtaktion konnte nicht eindeutig und sicher zugeordnet werden. Bitte nenne Leuchte und gewünschten Wert oder Effekt.","The light action could not be resolved safely. Please name the light and desired value or effect.")
                finally:
                    timings.setdefault("routing_seconds",time.monotonic()-started)
                    add_model_timings(timings,self.provider)
            elif light_request is not None:
                timings["source"]="light_pilot"
                timings["routing_seconds"]=0
                try:
                    if light_conflict:
                        raise ApprovalError("Light command matches another device")
                    if pilot_seq is None:
                        reviewed=await prepare_regular(self.hass,self.entry,pilot,key,pilot_generation,light_request)
                    else:
                        reviewed=await prepare_light(self.hass,self.entry,pilot,key,pilot_seq,light_request)
                    if reviewed.already_satisfied:
                        success,outcome,answer=True,"success",light_already_feedback(reviewed,language)
                        if options["history"]:
                            self.provider.light_context.remember(key,light_token,fingerprint,reviewed)
                    elif requires_confirmation(light_options(self.entry),key[0],reviewed):
                        answer=light_question(reviewed,language)
                        outcome="confirmation_required"
                    else:
                        # Explicit user profile permits confirmation-free basic
                        # lighting; use the same one-shot execution boundary.
                        seq,immediate=pilot.begin(key)
                        stage="execution"
                        result=await execute_light(self.hass,self.entry,pilot,key,seq,immediate,user_input.context)
                        success,outcome,answer=light_feedback(result,reviewed,language)
                        if success and options["history"]:
                            self.provider.light_context.remember(key,light_token,fingerprint,reviewed)
                except EffectUnavailable:
                    outcome="policy_rejected"
                    answer=msg(language,"Der Lichteffekt ist nicht verfügbar oder wurde falsch erkannt. Keine Aktion ausgeführt.","The light effect is unavailable or was not recognized correctly. No action executed.")
                except ApprovalError:
                    outcome="policy_rejected"
                    answer=msg(language,"Diese Lichtaktion ist nicht für den Einzeltest freigegeben.","This light action is not approved for the single-action pilot.")
            elif decision is not None:
                stage="confirmation"
                timings["source"]="confirmation"
                if not decision and (isinstance(anchor,Clarification) or
                        (isinstance(anchor,Anchor) and anchor.period is not None)):
                    outcome="cancelled"
                    answer=msg(language,"Rückfrage abgebrochen.","Clarification cancelled.")
                elif not pending:
                    outcome="no_pending_confirmation"
                    answer=msg(language,"Es gibt keine offene Bestätigung.","There is no pending confirmation.")
                elif not decision:
                    outcome="cancelled"
                    answer=msg(language,"Abgebrochen.","Cancelled.")
                else:
                    previous,value=pending
                    if isinstance(value,device_commands.Review):
                        timings["source"]="device_command"
                        plan=[(previous.id,value.value)]
                        stage="execution"
                        eid=previous.entities[0]
                        busy=self.provider.native_busy
                        if eid in busy:
                            raise Invalid("Confirmed target changed or is no longer allowed")
                        busy.add(eid)
                        try:
                            try:
                                match=device_commands.Match(previous,value.value,value.template,value.spoken)
                                if (previous.operation in device_commands.DEVICE_PREVIEW_OPS
                                        or configured_enabled.get(previous.id)!=previous):
                                    raise ApprovalError("Command changed")
                                current=await device_commands.review(self.hass,self.entry,user_input.context,options,match)
                                if (current!=value or not self.provider.followups.is_current(key,token)
                                        or self.entry.runtime_data is not self.provider):
                                    raise ApprovalError("Command confirmation changed")
                            except ApprovalError:
                                raise Invalid("Confirmed target changed or is no longer allowed") from None
                            if previous.operation in device_commands.SHOPPING_OPS:
                                from .device_types import execute_shopping
                                answer=await execute_shopping(self.hass,user_input.context,previous,current,options,language)
                            else:
                                answer=await execute_native_device(self.hass,user_input.context,previous,value.value,language,
                                                                   already_satisfied=True)
                        finally:
                            busy.remove(eid)
                    else:
                        if rules.get(previous.id)!=previous:
                            raise Invalid("Confirmed target changed or is no longer allowed")
                        plan=[(previous.id,value)]
                        stage="execution"
                        answer=await execute(self.hass,user_input.context,previous,value,options,user_input.text,language,
                                             confirmed=True,quality_details=quality_details)
                    success="nicht bestätigt" not in answer and "not verified" not in answer
                    outcome="success" if success else "unverified"
            elif device_candidates:
                timings.update(source="device_command",routing_seconds=0)
                try:
                    if len(device_candidates)!=1 or legacy_exact or pilot.arm or pilot.running:
                        raise device_commands.AmbiguousCommand("Ambiguous command")
                    match=device_candidates[0]
                    plan=[(match.rule.id,match.value)]
                    answer,success,outcome=await self._scoped_device(user_input,options,key,token,match,language)
                except device_commands.AmbiguousCommand:
                    outcome="policy_rejected"
                    answer=msg(language,"Welches einzelne Gerät meinst du? Bitte nenne einen eindeutigen Namen.",
                               "Which individual device do you mean? Please give an unambiguous name.")
                except ApprovalError:
                    outcome="policy_rejected"
                    answer=msg(language,"Der Gerätebefehl ist nicht eindeutig, freigegeben oder verfügbar.","The device command is ambiguous, unapproved or unavailable.")
            elif room_missing is not None:
                timings["source"]="clarification"
                if options["history"] and token is not None:
                    self.provider.followups.clarify_room(key,token,room_missing,fingerprint)
                    answer=msg(language,"In welchem Raum?","Which room?")
                else:
                    answer=msg(language,"Bitte nenne die Messgröße und den Raum in einer vollständigen Frage.","Please name the measurement and room in one complete question.")
            elif period_question is not None:
                timings["source"]="clarification"
                self.provider.followups.remember(key,token,anchor.request,anchor.entity_id,fingerprint,period=period_question.window,route=anchor.route)
                answer=msg(language,"Möchtest du den Mittelwert, das Minimum oder das Maximum?","Would you like the mean, minimum or maximum?")
            elif continuation and followup is None and history_followup is None:
                timings["source"]="followup_unresolved"
                answer=msg(language,"Bitte nenne die Messgröße, den Raum und gegebenenfalls den Zeitraum vollständig. Es gibt keinen eindeutigen passenden Gesprächskontext.","Please name the measurement, room and, if needed, time period explicitly. There is no matching unambiguous conversation context.")
            elif (historical:=fixed_history or (not continuation and module_aware_history(
                    user_input.text,module_configured,configured_enabled if strict_catalog else rules,dt_util.now()))):
                stage="execution"
                timings["source"]="followup_history" if continuation else "history"
                timings["routing_seconds"]=0
                if historical.window is None:
                    answer=msg(language,"Bitte nenne einen eindeutigen historischen Zeitraum von höchstens 1.830 Tagen.","Please specify an unambiguous historical period of at most 1,830 days.")
                elif historical.route not in rules:
                    outcome="policy_rejected"
                    answer=msg(language,"Diese historische Abfrage ist nicht freigegeben.","This historical request is not approved.")
                else:
                    rule=rules[historical.route]
                    plan=[(rule.id,None)]
                    try:
                        if fixed_history and (rule.entities!=(anchor.entity_id,) or historical.aggregation not in
                                {item.aggregation for item in rule.history_phrases}):
                            raise Invalid("Historical aggregation not approved")
                        result=await read_history(self.hass,self.entry,user_input.context,rule,historical.window,historical.aggregation,options)
                        if fixed_history and (result["unit"] not in UNITS[anchor.request.measurement]
                                or resolve_target(self.hass,parse_catalog(options["approval_catalog"]),
                                                  anchor.request)!=anchor.entity_id):
                            raise Invalid("Historical source changed")
                        quality_details.append({"route":rule.id,"status":"history_"+result["status"],"coverage":result["coverage"],"missing_hour_count":result["missing_hour_count"],"covered_seconds":result["covered_seconds"],"requested_seconds":result["requested_seconds"],"sources":[{"entity":eid,"status":"history_source"} for eid in result["sources"]]})
                        if result["value"] is None:
                            raise QualityError("statistics_unavailable")
                        a=dt_util.as_local(historical.window.start).strftime("%d.%m.%Y %H:%M")
                        b=dt_util.as_local(historical.window.end).strftime("%d.%m.%Y %H:%M")
                        number=f'{result["value"]:.{rule.decimals if result["unit"]!="kWh" else 3}f}'
                        if language.startswith("de"):
                            number=number.replace(".",",")
                        kind={"energy":msg(language,"Energie","Energy"),"mean":msg(language,"Mittelwert","Mean"),"min":msg(language,"Minimum","Minimum"),"max":msg(language,"Maximum","Maximum")}[historical.aggregation]
                        answer=f'{rule.label}, {kind}, {a} – {b}: {number} {result["unit"]}.'
                        if result["status"]!="complete":
                            answer+=" "+msg(language,f'Teilwert: {result["covered_seconds"]/3600:.0f} von {result["requested_seconds"]/3600:.1f} Stunden ({result["coverage"]*100:.1f} Prozent Statistikabdeckung); nicht hochgerechnet.',f'Partial value: {result["covered_seconds"]/3600:.0f} of {result["requested_seconds"]/3600:.1f} hours ({result["coverage"]*100:.1f} percent statistics coverage); not extrapolated.')
                        if strict_catalog and options["history"] and historical.aggregation in {"mean","min","max"}:
                            historical_request=fixed_read_request(self.hass,parse_catalog(options["approval_catalog"]),rule)
                            if historical_request is not None and result["unit"] in UNITS[historical_request.measurement]:
                                self.provider.followups.remember(key,token,historical_request,rule.entities[0],fingerprint,
                                    history=HistoricalMeasurement(historical_request,historical.aggregation,historical.window),
                                    route=rule.id)
                        success=True
                        outcome="success"
                    except (ApprovalError,Invalid,QualityError):
                        outcome="data_unavailable"
                        answer=msg(language,"Für diesen Zeitraum sind keine ausreichend belastbaren historischen Statistikwerte verfügbar.","No reliable historical statistics are available for this period.")
            elif not continuation and legacy_exact and any(rid not in rules for rid,_ in legacy_exact):
                outcome="policy_rejected"
                answer=msg(language,"Diese Abfrage ist nicht eindeutig freigegeben.","This request is not uniquely approved.")
            elif (history_followup is not None or (not continuation and strict_catalog and not legacy_exact
                    and scoped_module is None and (query:=parse_dynamic_history(user_input.text,dt_util.now())) is not None)):
                stage="execution"
                timings["source"]="followup_history" if continuation else "dynamic_history"
                timings["routing_seconds"]=0
                try:
                    result=await read_dynamic_history(self.hass,self.entry,user_input.context,query,options,configured)
                    plan=[(result["route"],None)]
                    if result["value"] is None:
                        raise QualityError("statistics_unavailable")
                    value=f'{result["value"]:.1f}'
                    if language.startswith("de"):
                        value=value.replace(".",",")
                    label={"mean":msg(language,"Mittelwert","Mean"),"min":msg(language,"Minimum","Minimum"),"max":msg(language,"Maximum","Maximum")}[query.aggregation]
                    a=dt_util.as_local(query.window.start).strftime("%d.%m.%Y %H:%M")
                    b=dt_util.as_local(query.window.end).strftime("%d.%m.%Y %H:%M")
                    answer=f'{label}, {a} – {b}: {value} {result["unit"]}.'
                    if result["status"]!="complete":
                        answer+=" "+msg(language,f'Teilwert: {result["coverage"]*100:.1f} Prozent Statistikabdeckung; nicht hochgerechnet.',f'Partial value: {result["coverage"]*100:.1f} percent statistical coverage; not extrapolated.')
                    if options["history"] and query.request.device is None and query.request.measurement in ROOM_MEASUREMENTS:
                        eid=resolve_target(self.hass,parse_catalog(options["approval_catalog"]),query.request)
                        self.provider.followups.remember(key,token,query.request,eid,fingerprint,history=query)
                    success=True
                    outcome="success"
                except (ApprovalError, Invalid, QualityError):
                    outcome="data_unavailable"
                    answer=msg(language,"Keine eindeutigen freigegebenen und belastbaren historischen Werte.","No unique approved reliable historical values.")
            elif (followup is not None or (strict_catalog and not legacy_exact and scoped_module is None
                  and ((request:=parse_request(user_input.text)) is not None
                       or (request:=semantic_candidate(user_input.text,profiles(self.hass))) is not None))):
                stage="execution"
                timings["source"]="followup_read" if continuation else "dynamic_read"
                timings["routing_seconds"]=0
                try:
                    if not continuation and parse_request(user_input.text) is None:
                        stage="routing"
                        started=time.monotonic()
                        try:
                            if not await self.provider.classify_measurement(user_input.text,request.measurement):
                                raise ApprovalError("Unresolved measurement request")
                        finally:
                            timings["routing_seconds"]=time.monotonic()-started
                            timings["source"]="semantic_measurement"
                            add_model_timings(timings,self.provider)
                        stage="execution"
                    result=await read_dynamic(self.hass,self.entry,user_input.context,request,options,configured,language)
                    plan=[(result.route,None)]
                    value=f"{result.value:.1f}"
                    if language.startswith("de"):
                        value=value.replace(".",",")
                    answer=result.answer or f"{result.label}: {value} {result.unit}; "+msg(language,"HA-Datenstand ","HA report time ")+result.reported+"."
                    if options["history"] and request.device is None and request.measurement in ROOM_MEASUREMENTS:
                        self.provider.followups.remember(key,token,request,result.entity_id,fingerprint,
                            route=result.history_route)
                    success=True
                    outcome="success"
                except ApprovalError:
                    outcome="unresolved"
                    answer=msg(language,"Keine eindeutige freigegebene Messquelle. Bitte nenne den Raum und gegebenenfalls das Gerät genauer.","No unique approved measurement source. Please specify the room and, if necessary, the device.")
                except Invalid as err:
                    outcome=failure_outcome(err,"execution")
                    answer=msg(language,"Für diese Messung ist kein belastbarer oder freigegebener Wert verfügbar.","No reliable approved value is available for this measurement.")
            elif strict_catalog and not legacy_exact and scoped_module is None:
                timings["source"]="hybrid_local"
                started=time.monotonic()
                try:
                    choices,scoped=await intent_router.candidates(self.hass,user_input.context,options,
                        configured,rules,user_input.text)
                    stage="routing"
                    started=time.monotonic()
                    proposal=await intent_router.select(self.provider,user_input.text,choices)
                    if proposal is not None:
                        timings["routing_seconds"]=time.monotonic()-started
                    if proposal is None:
                        timings["routing_reason"]="no_match" if choices else "no_candidates"
                        if not scoped and options["allow_knowledge"] and knowledge_safe(user_input.text):
                            # Preserve general knowledge behind its independent policy.
                            plan=await self.provider.classify(user_input.text,{},configured_rules={})
                            if plan==[("knowledge",None)]:
                                answer=(await answer_knowledge(self.hass,self.provider,user_input,language,self.entity_id)
                                        if options["knowledge_agent"] else
                                        await self.provider.knowledge(user_input.text,language))
                                success,outcome=True,"success"
                        elif scoped and measurement_cues(user_input.text.casefold()):
                            answer=msg(language,"Welche Messgröße und welchen Raum oder Sensor meinst du?",
                                       "Which measurement and room or sensor do you mean?")
                        elif scoped:
                            answer=msg(language,"Bitte nenne das freigegebene Gerät und den gewünschten Zustand oder Vorgang genauer.",
                                       "Please specify the approved device and the requested state or action.")
                    else:
                        stage="execution"
                        fresh,_=await intent_router.candidates(self.hass,user_input.context,options,
                            configured,rules,user_input.text)
                        if (proposal not in fresh or not self.provider.followups.is_current(key,token)
                                or self.entry.runtime_data is not self.provider):
                            raise ApprovalError("Intent changed during review")
                        rule=proposal.rule
                        plan=[(rule.id,proposal.match.value if proposal.match else None)]
                        if proposal.match:
                            answer,success,outcome=await self._scoped_device(user_input,options,key,token,proposal.match,language)
                        else:
                            answer=(await intent_router.read_status(self.hass,user_input.context,options,proposal,language)
                                    if proposal.status else
                                    await execute(self.hass,user_input.context,rule,None,options,user_input.text,language,
                                                  quality_details=quality_details))
                            success,outcome=True,"success"
                            if options["history"] and not proposal.status:
                                fixed=fixed_read_request(self.hass,parse_catalog(options["approval_catalog"]),rule)
                                if fixed is not None:
                                    self.provider.followups.remember(key,token,fixed,rule.entities[0],fingerprint,
                                        route=rule.id if rule.history_phrases else None)
                except intent_router.ReadIssue as issue:
                    timings["routing_reason"]=issue.reason
                    outcome="data_unavailable" if issue.reason=="unavailable" else "policy_rejected"
                    question_de,question_en,noun_de,noun_en={
                        "light_status":("Welche Leuchte","Which light","Die Leuchte","The light"),
                        "tv_status":("Welchen Fernseher","Which TV","Der Fernseher","The TV"),
                        "climate_status":("Welches Thermostat","Which thermostat","Das Thermostat","The thermostat"),
                        "vacuum_status":("Welchen Saugroboter","Which robot vacuum","Der Saugroboter","The robot vacuum"),
                    }.get(issue.kind,("Welches Gerät","Which device","Das Gerät","The device"))
                    if issue.reason=="unavailable":
                        answer=msg(language,noun_de+" ist nicht erreichbar.",noun_en+" is unavailable.")
                    else:
                        answer=msg(language,question_de+" meinst du? Bitte nenne den Gerätenamen oder den Raum.",
                                   question_en+" do you mean? Please give the device name or room.")
                except (ApprovalError, Invalid):
                    outcome="policy_rejected"
                    if has_light_location(user_input.text) and not intent_router.write_shape(user_input.text):
                        answer=msg(language,"Welche Leuchte meinst du? Bitte nenne ihren Namen und den Raum.",
                                   "Which light do you mean? Please give its name and room.")
                    else:
                        answer=msg(
                            language,"Das Gerät oder der gewünschte Vorgang ist nicht eindeutig, freigegeben oder verfügbar.",
                            "The device or requested operation is ambiguous, unapproved or unavailable.")
                finally:
                    timings["source"]=self.provider.last_metrics.get("source",timings["source"])
                    timings.setdefault("routing_seconds",time.monotonic()-started)
                    add_model_timings(timings,self.provider)
            else:
                history=[]
                if options["history"]:
                    history=[{"role":"user","content":c.content[:400]} for c in chat_log.content[:-1] if c.role=="user" and isinstance(c.content,str)][-options["history"]:]
                stage="routing"
                route_start=time.monotonic()
                try:
                    plan=await self.provider.classify(user_input.text,rules,history,configured_rules=module_configured)
                finally:
                    timings["routing_seconds"]=time.monotonic()-route_start
                    metrics=dict(self.provider.last_metrics)
                    timings["source"]=metrics.get("source","unknown")
                    add_model_timings(timings,self.provider)
                stage="execution"
                if plan[0][0]=="knowledge" and options["allow_knowledge"] and knowledge_safe(user_input.text):
                    if options["knowledge_agent"]:
                        answer=await answer_knowledge(self.hass,self.provider,user_input,language,self.entity_id)
                    else:
                        stage="routing"
                        try:
                            answer=await answer_knowledge(self.hass,self.provider,user_input,language,self.entity_id)
                        finally:
                            add_model_timings(timings,self.provider)
                    success=True
                    outcome="success"
                elif plan[0][0]=="knowledge":
                    outcome="policy_rejected"
                elif plan[0][0] not in {"unknown","knowledge"}:
                    writing=any(rules[rid].operation in CONTROL_OPS for rid,_ in plan)
                    confirm=False
                    try:
                        clauses=approved_clauses(user_input.text,plan,rules) if writing else [user_input.text]*len(plan)
                    except Invalid:
                        rid,value=plan[0]
                        rule=rules[rid]
                        if (len(plan)==1 and options["confirm_semantic_writes"] and rule.operation in CONFIRMABLE_OPS and explicit_control(user_input.text)):
                            answer=question(self.hass,rule,value,language)
                            self.provider.pending.set(key,rule,value)
                            confirm=True
                            outcome="confirmation_required"
                        else:
                            raise
                    if not confirm:
                        answers=[]
                        success=True
                        outcome="success"
                        completed=0
                        for clause,(rid,value) in zip(clauses,plan):
                            try:
                                result=await execute(self.hass,user_input.context,rules[rid],value,options,clause,language,quality_details=quality_details)
                            except Exception as err:
                                success=False
                                outcome=failure_outcome(err,"execution")
                                answers.append(quality_failure(rules[rid],err,quality_details,language) or msg(language,"Diese Abfrage oder Aktion war nicht verfügbar.","This request or action was unavailable."))
                                if writing:
                                    break
                                continue
                            answers.append(result)
                            if writing and ("nicht bestätigt" in result or "not verified" in result):
                                success=False
                                outcome="unverified"
                                break
                            completed+=1
                        if completed and not success:
                            outcome="partial_success"
                        answer=" ".join(answers)
                        if (success and strict_catalog and options["history"] and len(plan)==1
                                and timings["source"]=="exact_read"):
                            rule=rules[plan[0][0]]
                            fixed=fixed_read_request(self.hass,parse_catalog(options["approval_catalog"]),rule)
                            if fixed is not None:
                                self.provider.followups.remember(key,token,fixed,rule.entities[0],fingerprint,
                                    route=rule.id if rule.history_phrases else None)
            _LOGGER.debug("Nova routing finished in %.2fs; routes=%d",time.monotonic()-start,len(plan))
        except ApprovalError:
            outcome="unresolved"
            success=False
            answer=msg(language,"Bitte formuliere die Messabfrage mit einem eindeutigen Raum, einer Messgröße und gegebenenfalls einem eindeutigen Zeitraum.","Please specify a unique room, measurement and, if needed, time period.")
        except TimeoutError:
            outcome="timeout"
            success=False
            if stage=="routing" and timings.get("timeout_phase")=="queue":
                answer=msg(language,"Die lokale KI ist noch beschäftigt. Bitte versuche es gleich erneut.","The local language model is busy. Please try again shortly.")
            elif stage=="routing":
                answer=msg(language,"Die lokale KI hat nicht rechtzeitig geantwortet. Bitte versuche es erneut.","The local language model did not respond in time. Please try again.")
            elif timings.get("source") in {"device_command","light_pilot","semantic_light","confirmation"}:
                answer=msg(language,"Die Aktion hat zu lange gedauert. Bitte prüfe vor einer Wiederholung den aktuellen Zustand.","The action took too long. Check the current state before repeating it.")
            else:
                answer=msg(language,"Die Anfrage hat zu lange gedauert. Bitte versuche es erneut.","The request took too long. Please try again.")
        except Exception as err:
            outcome=failure_outcome(err,stage)
            success=False
            # Do not log utterances, prompts, addresses or returned data.
            _LOGGER.warning("Nova request failed: %s",type(err).__name__)
            answer=msg(language,"Die Anfrage konnte nicht sicher ausgeführt oder ausgelesen werden.","The request could not be safely executed or read.")
        elapsed=time.monotonic()-start
        timings["response_seconds"]=max(0,elapsed-timings.get("eligibility_seconds",0)-timings.get("routing_seconds",0))
        self.provider.record(elapsed,[rid for rid,_ in plan],success,user_input.text,answer,timings=timings,outcome=outcome,quality_details=quality_details)
        chat_log.async_add_assistant_content_without_tools(AssistantContent(agent_id=user_input.agent_id or self.entity_id,content=answer))
        return conversation.async_get_result_from_chat_log(user_input,chat_log)
