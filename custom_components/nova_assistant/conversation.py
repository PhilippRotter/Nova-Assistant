"""Native conversation entity. The original HA pipeline remains independent."""
import logging
import time
from homeassistant.components import conversation
from homeassistant.components.conversation import ChatLog, ConversationEntity, ConversationInput, ConversationResult
from homeassistant.components.conversation.chat_log import AssistantContent
from .const import DEFAULTS
from .core import CONTROL_OPS, Invalid, parse_rules, approved_clauses
from .executor import eligible, execute, msg
from .knowledge import answer_knowledge
_LOGGER=logging.getLogger(__name__)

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
    async def _async_handle_message(self,user_input:ConversationInput,chat_log:ChatLog)->ConversationResult:
        language=user_input.language or "de"
        start=time.monotonic()
        answer=msg(language,"Ich konnte die Anfrage nicht sicher zuordnen. Was genau möchtest du wissen?","I could not identify the request safely. What do you mean?")
        plan=[]
        success=False
        try:
            rules=await eligible(self.hass,user_input.context,parse_rules(self.options["rules"]),self.options)
            history=[]
            # Reuse only prior user text within this HA chat session, not previous sensor values.
            if self.options["history"]:
                history=[{"role":"user","content":c.content[:400]} for c in chat_log.content[:-1] if c.role=="user" and isinstance(c.content,str)][-self.options["history"]:]
            plan=await self.provider.classify(user_input.text,rules,history)
            if plan[0][0]=="knowledge" and self.options["allow_knowledge"]:
                answer=await answer_knowledge(self.hass,self.provider,user_input,language,self.entity_id)
            elif plan[0][0] not in {"unknown","knowledge"}:
                writing=any(rules[rid].operation in CONTROL_OPS for rid,_ in plan)
                clauses=approved_clauses(user_input.text,plan,rules) if writing else [user_input.text]*len(plan)
                answers=[]
                success=True
                for clause,(rid,value) in zip(clauses,plan):
                    try:
                        result=await execute(self.hass,user_input.context,rules[rid],value,self.options,clause,language)
                    except Exception:
                        success=False
                        answers.append(msg(language,"Diese Abfrage oder Aktion war nicht verfügbar.","This request or action was unavailable."))
                        if writing:
                            break
                        continue
                    answers.append(result)
                    if writing and ("nicht bestätigt" in result or "not verified" in result):
                        success=False
                        break
                answer=" ".join(answers)
            if plan and plan[0][0]=="knowledge" and self.options["allow_knowledge"]:
                success=True
            _LOGGER.debug("Nova routing finished in %.2fs; routes=%d",time.monotonic()-start,len(plan))
        except Exception as err:
            # Do not log utterances, prompts, addresses or returned data.
            _LOGGER.warning("Nova request failed: %s",type(err).__name__)
            answer=msg(language,"Die Anfrage konnte nicht sicher ausgeführt oder ausgelesen werden.","The request could not be safely executed or read.")
        self.provider.record(time.monotonic()-start,[rid for rid,_ in plan],success,user_input.text,answer)
        chat_log.async_add_assistant_content_without_tools(AssistantContent(agent_id=user_input.agent_id or self.entity_id,content=answer))
        return conversation.async_get_result_from_chat_log(user_input,chat_log)
