"""Explicitly trusted HA knowledge-only agent, never a fallback for house commands."""
from homeassistant.components import conversation
from .core import Invalid

def trusted_agent(hass,agent_id):
    if not agent_id.startswith("conversation.") or agent_id=="conversation.home_assistant" or agent_id.startswith("conversation.nova_assistant"):
        raise Invalid("Choose a separate knowledge-only agent")
    agent=conversation.async_get_agent(hass,agent_id)
    if not isinstance(agent,conversation.ConversationEntity) or agent.__class__.__module__.startswith("custom_components.nova_assistant") or agent.supported_features:
        raise Invalid("Agent does not advertise knowledge-only capabilities")
    return agent

async def answer_knowledge(hass,provider,user_input,language,own_id):
    aid=provider.options["knowledge_agent"]
    if not aid:
        return await provider.knowledge(user_input.text,language)
    if "approval_catalog" in provider.options:
        # External agents may have independent read tools even if they do not
        # advertise control. Do not let them bypass Nova's catalog.
        raise Invalid("External knowledge agent unavailable with approval catalog")
    if not user_input.context.user_id or aid==own_id:
        raise Invalid("Knowledge delegation requires an authenticated user and another agent")
    trusted_agent(hass,aid)
    result=await conversation.async_converse(hass,text=user_input.text,conversation_id=None,context=user_input.context,language=language,agent_id=aid)
    response=result.as_dict().get("response",{})
    if response.get("response_type")=="error":
        raise Invalid("Knowledge agent returned an error")
    speech=response.get("speech",{}).get("plain",{}).get("speech")
    if not isinstance(speech,str) or not speech:
        raise Invalid("Knowledge agent returned no speech")
    return speech[:1800]
