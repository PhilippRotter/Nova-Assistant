"""Exercise the conversation entity with synthetic Home Assistant boundaries."""
from datetime import datetime, timezone
from enum import IntFlag
from importlib import import_module
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, patch

package=ModuleType("nova_conversation_entry_test")
package.__path__=[str(Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_conversation_entry_test.approvals import DEVICE_COMMAND_GUARD, SCHEMA
from nova_conversation_entry_test.const import DEFAULTS
from nova_conversation_entry_test.provider import Ollama


class Feature(IntFlag):
    CONTROL=1


class ConversationEntryTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp="sensor.fixture_temperature"
        self.timer="timer.fixture"
        self.now=datetime(2026,1,15,12,tzinfo=timezone.utc)
        self.states={
            self.temp:NS(entity_id=self.temp,name="Beispielthermometer",state="21.4",
                         attributes={"device_class":"temperature","unit_of_measurement":"°C"},
                         last_updated=self.now,last_reported=self.now),
            self.timer:NS(entity_id=self.timer,name="Beispieltimer",state="idle",
                          attributes={},last_changed=self.now),
        }
        rows={
            self.temp:NS(entity_id=self.temp,name="Beispielthermometer",original_name="Beispielthermometer",
                         device_id=None,area_id="fixture",disabled_by=None,aliases=()),
            self.timer:NS(entity_id=self.timer,name="Beispieltimer",original_name="Beispieltimer",
                          device_id=None,area_id=None,platform="timer",disabled_by=None,aliases=()),
        }
        helpers=NS(
            entity_registry=NS(async_get=lambda hass:NS(entities=rows,async_get=rows.get)),
            device_registry=NS(async_get=lambda hass:NS()),
            area_registry=NS(async_get=lambda hass:NS(async_get_area=lambda eid:NS(name="Beispielraum"))),
            floor_registry=NS(async_get=lambda hass:NS()),
        )
        self.hass=NS(states=NS(get=self.states.get,async_all=lambda:self.states.values()))
        self.options={**DEFAULTS,"exposure":"nova","semantic_lighting":"off","device_commands_enabled":True,
            "approval_catalog":{"schema":SCHEMA,"status":"active","default_permission":"none","entity_permissions":{
                self.temp:{"permission":"read","area":"fixture"},
                self.timer:{"permission":"control","area":"module:daily","implementation_guard":DEVICE_COMMAND_GUARD},
            }},
            "rules":[
                {"id":"fixed","label":"Raumtemperatur","entities":[self.temp],
                 "fast_aliases":["Wie warm ist es im Beispielraum?"]},
                {"id":"timer","label":"Timer","operation":"timer_start","entities":[self.timer],
                 "factor":60,"commands":["Starte Beispieltimer für {value} Minuten"]},
            ]}
        self.provider=Ollama(None,self.options)
        self.provider._chat=AsyncMock(side_effect=AssertionError("Model should not be called"))
        self.entry=NS(entry_id="fixture",state=NS(value="loaded"),data={},options=self.options,runtime_data=self.provider)
        ha_conversation=NS(ConversationEntity=object,ConversationEntityFeature=Feature,ChatLog=NS,
                           ConversationInput=NS,ConversationResult=NS,
                           async_get_result_from_chat_log=lambda _,log:log.response[-1])
        fake_executor=ModuleType(package.__name__+".executor")
        fake_executor.msg=lambda language,de,en:de if language=="de" else en
        fake_executor.execute=AsyncMock(return_value="Raumtemperatur: 21,4 °C.")
        self.native=AsyncMock(return_value="Timer: Zielzustand bestätigt.")
        fake_executor.execute_native_device=self.native
        fake_executor.allowed=AsyncMock(return_value=True)
        fake_executor.quality_failure=lambda *args:None
        async def eligible(hass,context,rules,options):
            return {r.id:r for r in rules if r.operation=="read"}
        fake_executor.eligible=eligible
        stubs={"homeassistant.components":NS(conversation=ha_conversation),
               "homeassistant.components.conversation":ha_conversation,
               "homeassistant.components.conversation.chat_log":NS(AssistantContent=NS),
               "homeassistant.components.media_player":NS(MediaPlayerEntityFeature=NS()),
               "homeassistant.helpers":helpers,
               "homeassistant.util":NS(dt=NS(now=lambda:self.now,utcnow=lambda:self.now,as_local=lambda value:value)),
               package.__name__+".executor":fake_executor}
        scope=patch.dict(sys.modules,stubs)
        scope.start()
        self.addCleanup(scope.stop)
        handler=import_module(package.__name__+".conversation")
        self.agent=handler.NovaConversation(self.entry)
        self.agent.hass=self.hass
        self.agent.entity_id="conversation.fixture"
        history_access=import_module(package.__name__+".history_access")
        recorder=patch.object(history_access,"read_history",AsyncMock(return_value={
            "route":"synthetic_history","value":19.2,"status":"complete","unit":"°C"}))
        self.recorder=recorder.start()
        self.addCleanup(recorder.stop)

    async def say(self,text,session="dialog"):
        user=NS(text=text,context=NS(user_id="fixture-user"),language="de",device_id="fixture-device",
                agent_id="conversation.fixture")
        response=[]
        log=NS(conversation_id=session,content=[],response=response,
               async_add_assistant_content_without_tools=lambda entry:response.append(entry.content))
        return await self.agent._async_handle_message(user,log)

    async def test_fixed_temperature_anchors_yesterday_average(self):
        self.assertIn("21,4 °C",await self.say("Wie warm ist es im Beispielraum?"))
        self.assertIn("keinen eindeutigen",await self.say("Und gestern im Durchschnitt?","other"))
        self.assertIn("19,2 °C",await self.say("Und gestern im Durchschnitt?"))
        args=self.recorder.await_args.args
        self.assertEqual(args[3].entities,(self.temp,))
        self.assertEqual(args[5],"mean")
        self.assertEqual(args[4].start.date().isoformat(),"2026-01-14")
        self.native.assert_not_called()
        self.provider._chat.assert_not_called()

    async def test_timer_confirmation_is_bound_and_consumed(self):
        self.assertTrue((await self.say("Starte Beispieltimer für fünf Minuten")).endswith("?"))
        self.native.assert_not_called()
        self.assertIn("keine offene",await self.say("Ja","other"))
        self.assertIn("bestätigt",await self.say("Ja"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_awaited_once()
        self.assertEqual(self.native.await_args.args[2].entities,(self.timer,))
        self.assertEqual(self.native.await_args.args[3],5)
        self.provider._chat.assert_not_called()
