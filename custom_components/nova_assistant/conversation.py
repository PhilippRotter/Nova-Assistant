"""Native conversation entity. The original HA pipeline remains independent."""
import logging
import hashlib
import time
from homeassistant.components import conversation
from homeassistant.components.conversation import ChatLog, ConversationEntity, ConversationInput, ConversationResult
from homeassistant.components.conversation.chat_log import AssistantContent
from .const import DEFAULTS
from .core import CONTROL_OPS, Invalid, parse_rules, confirmation_answer, knowledge_safe
from .confirmation import question
from .context_transition import MeasurementContext, TurnContext, legacy_history
from .feedback import failure_outcome
from .executor import allowed, eligible, execute, execute_native_device, msg, quality_failure
from .history_access import read_history
from homeassistant.util import dt as dt_util
from .data_quality import QualityError
from .knowledge import answer_knowledge
from .approvals import ApprovalError, parse_catalog
from .dynamic_query import UNITS
from .dynamic_access import (confirm_semantic_measurement, fixed_read_request, read_dynamic,
                             read_dynamic_history, resolve_target)
from .dynamic_history import HistoricalMeasurement
from .followups import Clarification, ROOM_MEASUREMENTS, Anchor
from .semantic_query import measurement_cues, review_focus
from .turn_planner import legacy_clauses, plan_local, route_lighting, scope_turn
from .read_names import has_light_location
from .device_types import execute_shopping, update_shopping_quantity
from .shopping_intent import (QuantityChoice, ShoppingAnchor, ShoppingRead, confirmation_variant, implicit_items, model_agrees,
                              quantity_answer, quantity_options)
from .light_pilot import prepare as prepare_light, execute_confirmed as execute_light, question as light_question, ExecutionResult
from .light_regular import prepare_regular, requires_confirmation, options_for as light_options
from .light_settings import EffectUnavailable
from . import device_commands, intent_router, semantic_light, shopping_telegram
from .light_pilot import review as review_light, phrases as light_phrases
_LOGGER=logging.getLogger(__name__)

_SHOPPING_DENIAL_CATEGORIES = {
    "catalog_missing": "catalog_policy",
    "device_grant": "device_grant",
    "catalog_policy": "catalog_policy",
    "missing_user_context": "missing_user_context",
    "inactive_or_unknown_user": "inactive_or_unknown_user",
    "user_outside_rule_scope": "user_outside_rule_scope",
    "system_user": "system_user",
    "exposure_policy": "exposure_policy",
    "ha_entity_permission": "ha_entity_permission",
    "registry_policy": "registry_policy",
    "invalid_command_value": "invalid_command_value",
    "Device policy changed": "policy_changed",
    "Device unavailable": "state_unavailable",
    "Device state is stale": "state_stale",
    "Device groups require separate review": "group_policy",
    "Local shopping list required": "list_platform",
    "Explicit unique device name required": "list_target",
    "Shopping list capability unavailable": "list_capability",
    "Shopping list read failed": "list_read_failed",
    "Shopping list response unavailable or too large": "list_response_size_or_shape",
    "Invalid shopping item": "list_response_status",
    "Shopping item identity unavailable": "list_item_identity",
    "Shopping item not unique": "list_item_not_unique",
    "Another item summary shadows the confirmed identity": "list_item_identity",
    "Shopping list permission or state changed": "permission_or_state_changed",
    "Command turn changed": "turn_changed",
    "Shopping list is busy": "list_busy",
}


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
    def _shopping_current(self,key,token):
        return (self.provider.followups.is_current(key,token) and self.entry.runtime_data is self.provider
                and not self.provider.light_pilot.arm and not self.provider.light_pilot.running)

    def _remember_shopping(self,key,token,rule,options):
        if options["history"]:
            fingerprint=hashlib.sha256(repr(options).encode()).digest()
            self.provider.followups.remember_shopping(key,token,ShoppingAnchor(rule,fingerprint))

    async def _telegram_turn(self, user_input, options, key, token, target, pending, decision, language):
        from homeassistant.exceptions import HomeAssistantError

        context=user_input.context
        current=lambda:(self._shopping_current(key,token)
                        and options=={**DEFAULTS,**self.entry.data,**self.entry.options})
        try:
            if self.provider.light_pilot.arm or self.provider.light_pilot.running:
                raise ApprovalError("Another action is armed")
            if target is None:
                if not decision:
                    return msg(language,"Versand abgebrochen.","Sending cancelled."),False,"cancelled"
                rule,export=pending
                if not current() or (rule,export)!=(
                        await shopping_telegram.resolve(self.hass,context,options,export.alias))[:2]:
                    raise ApprovalError("Telegram confirmation changed")
            else:
                rule,export,_,is_self=await shopping_telegram.resolve(self.hass,context,options,target)
                if not current():
                    raise ApprovalError("Telegram turn changed")
                if not is_self:
                    self.provider.pending.set_export(key,rule,export)
                    return msg(language,f"Soll ich die offenen Einkaufsartikel per Telegram an „{export.alias}“ senden?",
                               f"Send the open shopping items to “{export.alias}” via Telegram?"),False,"confirmation_required"
            busy=self.provider.native_busy
            if "notify" in busy:
                raise ApprovalError("Telegram export busy")
            busy.add("notify")
            try:
                await shopping_telegram.send(self.hass,context,options,rule,export,current=current)
            finally:
                busy.remove("notify")
            return msg(language,"Die Einkaufsliste wurde an Telegram übergeben.",
                       "The shopping list was sent to Telegram."),True,"success"
        except shopping_telegram.ExportReadError:
            return msg(language,"Ich konnte die Einkaufsliste nicht lesen. Es wurde nichts gesendet.",
                       "I could not read the shopping list. Nothing was sent."),False,"data_unavailable"
        except (ApprovalError,Invalid):
            return msg(language,"Für diesen Versand ist kein eindeutiger freigegebener Telegram-Empfänger verfügbar. Nenne gegebenenfalls den freigegebenen Namen.",
                       "No unique approved Telegram recipient is available for this request. Specify an approved name if applicable."),False,"policy_rejected"
        except (TimeoutError,HomeAssistantError):
            return msg(language,"Der Telegram-Versand konnte nicht bestätigt werden.",
                       "The Telegram send could not be verified."),False,"unverified"

    async def _shopping_update_rule(self,context,options,eid):
        found=[r for r in parse_rules(options["rules"])
               if r.operation=="shopping_complete" and r.entities==(eid,) and r.enabled and r.commands]
        if len(found)==1 and await allowed(self.hass,context,found[0],options,device_command=True):
            return found[0]
        return None

    async def _scoped_device(self, user_input, options, key, token, match, language):
        if self.provider.light_pilot.arm or self.provider.light_pilot.running:
            raise device_commands.AmbiguousCommand("Another action is armed")
        current=lambda:self._shopping_current(key,token)
        try:
            reviewed=await device_commands.review(self.hass,self.entry,user_input.context,options,match)
        except device_commands.ShoppingDuplicate as err:
            if not current():
                raise ApprovalError("Shopping turn changed") from None
            existing=err.item
            choices=quantity_options(existing.summary,existing.requested) if existing.single else None
            if choices and await self._shopping_update_rule(user_input.context,options,match.rule.entities[0]) and current():
                fingerprint=hashlib.sha256(repr(options).encode()).digest()
                self.provider.pending.set(key,match.rule,QuantityChoice(match,existing,fingerprint),device_command=True)
                de,en=(f"Auf der Einkaufsliste steht schon „{existing.summary}“. Soll ich durch „{choices[0]}“ ersetzen oder auf „{choices[1]}“ erhöhen? Sag „ersetzen“ oder „erhöhen“.",
                       f"The list already has “{existing.summary}”. Replace with “{choices[0]}” or increase to “{choices[1]}”?") if choices[1] else (
                       f"„{existing.summary}“ steht ohne Menge auf der Liste. Soll ich durch „{choices[0]}“ ersetzen? Sag „ersetzen“.",
                       f"“{existing.summary}” has no quantity. Say “ersetzen” to replace it with “{choices[0]}”.")
                return msg(language,de,en),False,"confirmation_required"
            return msg(language,f"„{existing.summary}“ steht schon auf der Einkaufsliste. Ich habe nichts geändert.",
                       f"“{existing.summary}” is on the shopping list. I made no changes."),True,"success"
        if not current():
            raise ApprovalError("Command turn changed")
        if reviewed.reading is not None:
            answer=reviewed.label+": "+msg(language,*reviewed.reading)
            if match.rule.operation in device_commands.DEVICE_PREVIEW_OPS:
                return msg(language,"Simulation. ","Simulation. ")+answer,False,"simulation"
            return answer,True,"success"
        if match.rule.operation=="shopping_add" and match.shopping_origin!="implicit":
            eid=match.rule.entities[0]
            if eid in self.provider.native_busy:
                raise ApprovalError("Shopping list is busy")
            self.provider.native_busy.add(eid)
            try:
                answer,outcome=await execute_shopping(self.hass,user_input.context,match.rule,reviewed,options,language,
                                              current_turn=current)
            finally:
                self.provider.native_busy.remove(eid)
            success=outcome=="success"
            if success and match.rule.operation=="shopping_add":
                self._remember_shopping(key,token,match.rule,options)
            return answer,success,outcome
        answer=question(self.hass,match.rule,match.value,language)
        self.provider.pending.set(key,match.rule,reviewed,device_command=True)
        return answer,False,"confirmation_required"

    async def _apply_shopping_quantity(self,user_input,options,key,token,configured,choice,index,fingerprint):
        rule=choice.match.rule
        eid=rule.entities[0]
        current=lambda:(self._shopping_current(key,token) and options=={**DEFAULTS,**self.entry.data,**self.entry.options})
        if (choice.fingerprint!=fingerprint or configured.get(rule.id)!=rule or not current()
                or eid in self.provider.native_busy):
            raise ApprovalError("Quantity choice expired")
        self.provider.native_busy.add(eid)
        try:
            try:
                await device_commands.review(self.hass,self.entry,user_input.context,options,choice.match)
            except device_commands.ShoppingDuplicate as err:
                if err.item!=choice.existing:
                    raise ApprovalError("The shopping entry changed") from None
            else:
                raise ApprovalError("The shopping entry changed")
            update=await self._shopping_update_rule(user_input.context,options,eid)
            values=quantity_options(choice.existing.summary,choice.existing.requested)
            if update is None or values is None or values[index] is None or not current():
                raise ApprovalError("Shopping quantity update unavailable")
            return await update_shopping_quantity(self.hass,user_input.context,update,choice.existing,
                                                  values[index],options,current)
        finally:
            self.provider.native_busy.remove(eid)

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
        export_target=shopping_telegram.request(user_input.text)
        private_export=export_target is not None
        try:
            # Consume old context before the first await. Concurrent or
            # unsuccessful turns must not restore a superseded anchor.
            key=(user_input.context.user_id if user_input.context else None,chat_log.conversation_id,user_input.device_id)
            fingerprint=hashlib.sha256(repr(options).encode()).digest()
            token,anchor=self.provider.followups.begin(key,fingerprint)
            light_token,light_anchor=self.provider.light_context.begin(key,fingerprint)
            turn=TurnContext(self.provider.followups,self.provider.light_context,key,token,light_token,fingerprint)
            pilot=self.provider.light_pilot
            pilot_seq,pilot_pending=pilot.begin(key)
            pilot_generation=pilot.seq
            pending=self.provider.pending.pop(key)
            export_pending=pending and isinstance(pending[1],shopping_telegram.Export)
            private_export=private_export or bool(export_pending)
            configured=parse_rules(options["rules"])
            rules=await eligible(self.hass,user_input.context,configured,options)
            now=dt_util.now()
            routing=scope_turn(self.hass,user_input.text,options,configured,now,anchor)
            strict_catalog=routing.strict_catalog
            module_configured=routing.module_configured
            legacy_exact=routing.legacy_exact
            device_candidates=routing.device_candidates
            continuation=routing.continuation
            fixed_history=routing.fixed_history
            timings["eligibility_seconds"]=time.monotonic()-start
            decision=confirmation_answer(user_input.text)
            if (decision is None and pending and pilot_pending is None
                    and (export_pending or pending[0].operation in device_commands.SHOPPING_OPS)):
                decision=confirmation_variant(user_input.text)
            if pilot_pending is not None and decision is not True:
                # A cancel or unrelated owner turn discards the one-shot arm.
                pilot.clear()
            lighting=route_lighting(self.hass,options,user_input.text,routing,user_id=key[0],
                session_id=key[1],light_anchor=light_anchor,pilot_seq=pilot_seq,pilot_pending=pilot_pending,
                pilot_armed=bool(pilot.arm),pilot_running=pilot.running)
            light_request,light_conflict=lighting.request,lighting.conflict
            semantic_target,semantic_rejected,light_mode=lighting.target,lighting.rejected,lighting.mode
            local=None
            if decision is None and not (semantic_rejected or semantic_target is not None or light_request is not None):
                local=plan_local(self.hass,user_input.text,routing,rules,now)
            quantity_index=quantity_answer(user_input.text)
            if export_target is not None or (export_pending and decision is not None):
                timings["source"]="device_command"
                stage="execution"
                answer,success,outcome=await self._telegram_turn(
                    user_input,options,key,token,export_target,pending,decision,language)
            elif pending and isinstance(pending[1],QuantityChoice) and (decision is not None or quantity_index is not None):
                timings["source"]="device_command"
                if quantity_index is None:
                    outcome="cancelled"
                    answer=msg(language,"Keine Menge geändert. Für eine neue Auswahl nenne den Artikel erneut.",
                               "No quantity changed. Name the item again to make a new choice.")
                else:
                    try:
                        success=await self._apply_shopping_quantity(user_input,options,key,token,
                            routing.configured_enabled,pending[1],quantity_index,fingerprint)
                        outcome="success" if success else "unverified"
                        answer=msg(language,"Mengenänderung bestätigt.","Quantity change verified.") if success else msg(
                            language,"Mengenänderung nicht bestätigt.","Quantity change not verified.")
                    except ApprovalError:
                        outcome="policy_rejected"
                        answer=msg(language,"Der Eintrag oder die Freigabe hat sich geändert. Keine Menge geändert.",
                                   "The item or permission changed. No quantity changed.")
            elif (pending and pending[0].operation=="shopping_remove" and decision is None
                    and local is not None and (local.kind.startswith("shopping_") or
                    any(m.rule.operation in device_commands.SHOPPING_OPS for m in device_candidates))):
                outcome="cancelled"
                answer=msg(language,"Die offene Löschfrage wurde abgebrochen. Bitte wiederhole den neuen Einkaufsauftrag.",
                           "The pending deletion was cancelled. Repeat the new shopping request.")
            elif pilot_pending is not None and decision is not None:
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
                            turn.light(pilot_pending[2])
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
                                turn.light(reviewed)
                        elif not proposal.grounded or requires_confirmation(light_options(self.entry),key[0],reviewed):
                            answer=light_question(reviewed,language)
                            outcome="confirmation_required"
                        else:
                            seq,immediate=pilot.begin(key)
                            stage="execution"
                            result=await execute_light(self.hass,self.entry,pilot,key,seq,immediate,user_input.context)
                            success,outcome,answer=light_feedback(result,reviewed,language)
                            if success and options["history"]:
                                turn.light(reviewed)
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
                            turn.light(reviewed)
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
                            turn.light(reviewed)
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
                    shopping_outcome=None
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
                                match=device_commands.Match(previous,value.value,value.template,value.spoken,shopping_origin=value.shopping_origin)
                                if (previous.operation in device_commands.DEVICE_PREVIEW_OPS
                                        or routing.configured_enabled.get(previous.id)!=previous):
                                    raise ApprovalError("Command changed")
                                current=await device_commands.review(self.hass,self.entry,user_input.context,options,match)
                                if (current!=value or not self.provider.followups.is_current(key,token)
                                        or self.entry.runtime_data is not self.provider):
                                    raise ApprovalError("Command confirmation changed")
                            except ApprovalError:
                                raise Invalid("Confirmed target changed or is no longer allowed") from None
                            if previous.operation in device_commands.SHOPPING_OPS:
                                answer,shopping_outcome=await execute_shopping(
                                    self.hass,user_input.context,previous,current,options,language,
                                    current_turn=lambda:self._shopping_current(key,token))
                                if previous.operation=="shopping_add" and shopping_outcome=="success":
                                    self._remember_shopping(key,token,previous,options)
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
                    if shopping_outcome is None:
                        success="nicht bestätigt" not in answer and "not verified" not in answer
                        outcome="success" if success else "unverified"
                    else:
                        success=shopping_outcome=="success"
                        outcome=shopping_outcome
            elif local.kind=="device":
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
                except device_commands.ShoppingItemUnresolved as exc:
                    outcome="clarification"
                    _LOGGER.warning("Shopping item selection unresolved (%s)",exc.reason)
                    de,en={
                        "quantity_variant":("Ein ähnlich benannter Artikel steht schon auf der Einkaufsliste. Meinst du denselben Artikel? Bitte nenne den genauen Namen und die gewünschte Menge.",
                                            "A similarly named item is already on the shopping list. Is it the same item? Specify the exact name and quantity."),
                        "ambiguous":("Ich finde mehrere passende offene Einträge. Bitte nenne den Artikel mit seiner genauen Bezeichnung oder Menge.",
                                     "I found several matching open items. Please give the exact item name or quantity."),
                        "completed":("Der passende Eintrag ist bereits erledigt. Welchen offenen Artikel meinst du?",
                                     "The matching item is already completed. Which open item do you mean?"),
                        "missing":("Ich finde keinen passenden offenen Eintrag. Wie steht der Artikel auf der Einkaufsliste?",
                                   "I found no matching open item. How is the item named on the shopping list?"),
                    }[exc.reason]
                    answer=msg(language,de,en)
                except ApprovalError as exc:
                    outcome="policy_rejected"
                    if match.rule.operation in device_commands.SHOPPING_OPS:
                        category=_SHOPPING_DENIAL_CATEGORIES.get(str(exc),"other_policy")
                        _LOGGER.warning("Shopping command rejected (%s)",category)
                    answer=msg(language,"Der Gerätebefehl ist nicht eindeutig, freigegeben oder verfügbar.","The device command is ambiguous, unapproved or unavailable.")
            elif local.kind=="shopping_implicit":
                timings["source"]="hybrid_intent"
                proposed=[r for r in configured if r.operation=="shopping_add" and r.commands]
                if len(proposed)==1 and await allowed(self.hass,user_input.context,proposed[0],options,device_command=True):
                    value=implicit_items(user_input.text)
                    started=time.monotonic()
                    try:
                        if await model_agrees(self.provider,user_input.text,value) and self._shopping_current(key,token):
                            rule=proposed[0]
                            match=device_commands.Match(rule,value,rule.commands[0],user_input.text,shopping_origin="implicit")
                            plan=[(rule.id,value)]
                            answer,success,outcome=await self._scoped_device(user_input,options,key,token,match,language)
                    except ApprovalError:
                        outcome="policy_rejected"
                    finally:
                        timings["routing_seconds"]=time.monotonic()-started
                        add_model_timings(timings,self.provider)
            elif local.kind=="shopping_clarify":
                timings["source"]="clarification"
                answer=msg(language,"Welchen Artikel und welche Aktion meinst du? Bitte nenne eine freigegebene Aktion für diese Einkaufsliste.",
                           "Which item and operation do you mean? Please name an approved operation for this shopping list.")
            elif local.kind=="clarify_room":
                timings["source"]="clarification"
                if options["history"] and token is not None:
                    self.provider.followups.clarify_room(key,token,routing.room_missing,fingerprint)
                    answer=msg(language,"In welchem Raum?","Which room?")
                else:
                    answer=msg(language,"Bitte nenne die Messgröße und den Raum in einer vollständigen Frage.","Please name the measurement and room in one complete question.")
            elif local.kind=="clarify_aggregation":
                timings["source"]="clarification"
                turn.measurement(MeasurementContext(anchor.request,anchor.entity_id,period=routing.period_question.window,route=anchor.route))
                answer=msg(language,"Möchtest du den Mittelwert, das Minimum oder das Maximum?","Would you like the mean, minimum or maximum?")
            elif local.kind=="orphaned_followup":
                timings["source"]="followup_unresolved"
                answer=msg(language,"Bitte nenne die Messgröße, den Raum und gegebenenfalls den Zeitraum vollständig. Es gibt keinen eindeutigen passenden Gesprächskontext.","Please name the measurement, room and, if needed, time period explicitly. There is no matching unambiguous conversation context.")
            elif local.kind=="rule_history":
                historical=local.history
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
                                turn.measurement(MeasurementContext(historical_request,rule.entities[0],
                                    history=HistoricalMeasurement(historical_request,historical.aggregation,historical.window),
                                    route=rule.id))
                        success=True
                        outcome="success"
                    except (ApprovalError,Invalid,QualityError):
                        outcome="data_unavailable"
                        answer=msg(language,"Für diesen Zeitraum sind keine ausreichend belastbaren historischen Statistikwerte verfügbar.","No reliable historical statistics are available for this period.")
            elif local.kind=="denied":
                outcome="policy_rejected"
                unresolved=legacy_exact[0][1] if legacy_exact else None
                if isinstance(unresolved,ShoppingRead) and unresolved.kind=="context_count":
                    answer=msg(language,"Meinst du die Einkaufsliste? Frage nach der Zahl auf der Einkaufsliste.",
                               "Do you mean the shopping list? Ask how many items are on the shopping list.")
                else:
                    answer=msg(language,"Diese Abfrage ist nicht eindeutig freigegeben.","This request is not uniquely approved.")
            elif local.kind=="dynamic_history":
                query=local.history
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
                        turn.measurement(MeasurementContext(query.request,eid,history=query))
                    success=True
                    outcome="success"
                except (ApprovalError, Invalid, QualityError):
                    outcome="data_unavailable"
                    answer=msg(language,"Keine eindeutigen freigegebenen und belastbaren historischen Werte.","No unique approved reliable historical values.")
            elif local.kind=="measurement":
                request=local.measurement
                stage="execution"
                timings["source"]="followup_read" if continuation else "dynamic_read"
                timings["routing_seconds"]=0
                try:
                    expected_entity=None
                    if local.semantic_measurement:
                        stage="routing"
                        started=time.monotonic()
                        try:
                            expected_entity=await confirm_semantic_measurement(
                                self.hass,self.entry,self.provider,user_input.context,user_input.text,
                                request,options,configured)
                            if expected_entity is None:
                                raise ApprovalError("Unresolved measurement request")
                        finally:
                            timings["routing_seconds"]=time.monotonic()-started
                            timings["source"]="semantic_measurement"
                            add_model_timings(timings,self.provider)
                        stage="execution"
                    result=await read_dynamic(self.hass,self.entry,user_input.context,request,options,configured,language,
                                              expected_entity=expected_entity)
                    plan=[(result.route,None)]
                    value=f"{result.value:.1f}"
                    if language.startswith("de"):
                        value=value.replace(".",",")
                    answer=result.answer or f"{result.label}: {value} {result.unit}; "+msg(language,"HA-Datenstand ","HA report time ")+result.reported+"."
                    if options["history"] and request.device is None and request.measurement in ROOM_MEASUREMENTS:
                        turn.measurement(MeasurementContext(request,result.entity_id,
                            route=result.history_route))
                    success=True
                    outcome="success"
                except ApprovalError:
                    outcome="unresolved"
                    answer=msg(language,"Keine eindeutige freigegebene Messquelle. Bitte nenne den Raum und gegebenenfalls das Gerät genauer.","No unique approved measurement source. Please specify the room and, if necessary, the device.")
                except Invalid as err:
                    outcome=failure_outcome(err,"execution")
                    answer=msg(language,"Für diese Messung ist kein belastbarer oder freigegebener Wert verfügbar.","No reliable approved value is available for this measurement.")
            elif local.kind=="measurement_scope_review":
                stage="routing"
                started=time.monotonic()
                recognized=await self.provider.classify_measurement(user_input.text,review_focus(user_input.text))
                timings["routing_seconds"]=time.monotonic()-started
                timings["source"]="semantic_measurement"
                add_model_timings(timings,self.provider)
                timings["routing_reason"]="clarify_measurement_scope" if recognized else "no_match"
                if recognized:
                    answer=msg(language,"Welchen Raum oder Sensor meinst du für die Messung?",
                               "Which room or sensor do you mean for the measurement?")
                else:
                    answer=msg(language,"Ich konnte die Messfrage nicht sicher zuordnen.",
                               "I could not safely identify the measurement question.")
            elif local.kind=="hybrid":
                timings["source"]="hybrid_local"
                started=time.monotonic()
                try:
                    stage="routing"
                    hybrid=await intent_router.plan_hybrid(self.hass,self.provider,user_input.context,options,
                        configured,rules,user_input.text)
                    proposal,scoped=hybrid.proposal,hybrid.scoped
                    timings["routing_seconds"]=time.monotonic()-started
                    if proposal is None:
                        timings["routing_reason"]=hybrid.reason
                        if not scoped and options["allow_knowledge"] and knowledge_safe(user_input.text):
                            # Preserve general knowledge behind its independent policy.
                            plan=await self.provider.classify(user_input.text,{},configured_rules={})
                            if plan==[("knowledge",None)]:
                                answer=(await answer_knowledge(self.hass,self.provider,user_input,language,self.entity_id)
                                        if options["knowledge_agent"] else
                                        await self.provider.knowledge(user_input.text,language))
                                success,outcome=True,"success"
                        elif hybrid.reason=="clarify_measurement_scope":
                            answer=msg(language,"Welchen Raum oder Sensor meinst du für die Messung?",
                                       "Which room or sensor do you mean for the measurement?")
                        elif scoped and measurement_cues(user_input.text.casefold()):
                            answer=msg(language,"Welche Messgröße und welchen Raum oder Sensor meinst du?",
                                       "Which measurement and room or sensor do you mean?")
                        elif scoped:
                            answer=msg(language,"Bitte nenne das freigegebene Gerät und den gewünschten Zustand oder Vorgang genauer.",
                                       "Please specify the approved device and the requested state or action.")
                    else:
                        stage="execution"
                        if (not self.provider.followups.is_current(key,token)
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
                                    turn.measurement(MeasurementContext(fixed,rule.entities[0],
                                        route=rule.id if rule.history_phrases else None))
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
                history=legacy_history((c.content for c in chat_log.content[:-1]
                                        if c.role=="user" and shopping_telegram.request(c.content) is None),
                                       options["history"])
                stage="routing"
                route_start=time.monotonic()
                try:
                    if local.kind=="exact_read" and all(rules[rid].operation=="list" for rid,_ in legacy_exact):
                        plan=legacy_exact
                        self.provider.last_metrics={"source":"exact_read"}
                    else:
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
                    clauses=legacy_clauses(user_input.text,plan,rules,options)
                    if clauses is None:
                        rid,value=plan[0]
                        rule=rules[rid]
                        answer=question(self.hass,rule,value,language)
                        self.provider.pending.set(key,rule,value)
                        outcome="confirmation_required"
                    else:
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
                            if rule.operation=="list":
                                self._remember_shopping(key,token,rule,options)
                            elif fixed is not None:
                                turn.measurement(MeasurementContext(fixed,rule.entities[0],
                                    route=rule.id if rule.history_phrases else None))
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
        self.provider.record(elapsed,[rid for rid,_ in plan],success,
                             "" if private_export else user_input.text,"" if private_export else answer,
                             timings=timings,outcome=outcome,quality_details=quality_details)
        chat_log.async_add_assistant_content_without_tools(AssistantContent(agent_id=user_input.agent_id or self.entity_id,content=answer))
        return conversation.async_get_result_from_chat_log(user_input,chat_log)
