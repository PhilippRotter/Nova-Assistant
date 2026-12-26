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
        self.outlet="switch.fixture"
        self.player="media_player.fixture"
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
        self.rows=rows
        for eid,name,platform,status,attrs in (
                (self.outlet,"Beispielsteckdose","shelly","off",{"device_class":"outlet"}),
                (self.player,"Beispielradio","sonos","paused",{"group_members":[self.player],"supported_features":7}),
                ("light.fixture","Indirektes Licht im Beispielraum","shelly","off",
                 {"supported_color_modes":["brightness"]})):
            rows[eid]=NS(entity_id=eid,name=name,original_name=name,device_id="fixture-device",
                         area_id="fixture",platform=platform,disabled_by=None,aliases=())
            self.states[eid]=NS(entity_id=eid,name=name,state=status,attributes=attrs,last_changed=self.now)
        rows[self.temp].platform="template"
        for eid,row in rows.items():
            row.id=row.unique_id=eid
            row.config_entry_id=None
        helpers=NS(
            entity_registry=NS(async_get=lambda hass:NS(entities=rows,async_get=rows.get)),
            device_registry=NS(async_get=lambda hass:NS(async_get=lambda _:NS(area_id="fixture"))),
            area_registry=NS(async_get=lambda hass:NS(async_get_area=lambda eid:NS(name="Beispielraum"))),
            floor_registry=NS(async_get=lambda hass:NS()),
        )
        self.denied=set()
        self.user=NS(id="fixture-user",is_active=True,is_admin=True,system_generated=False,
                     permissions=NS(check_entity=lambda eid,policy:(eid,policy) not in self.denied))
        self.native=AsyncMock(side_effect=self.service)
        self.hass=NS(states=NS(get=self.states.get,async_all=lambda domain=None: [
            state for eid,state in self.states.items() if domain is None or eid.startswith(domain+".")]),
            auth=NS(async_get_user=AsyncMock(side_effect=lambda uid:self.user if uid==self.user.id else None)),
            services=NS(async_call=self.native))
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
        stubs={"homeassistant.components":NS(conversation=ha_conversation),
               "homeassistant.components.conversation":ha_conversation,
               "homeassistant.components.conversation.chat_log":NS(AssistantContent=NS),
               "homeassistant.components.media_player":NS(MediaPlayerEntityFeature=NS(PLAY=1,PAUSE=2,VOLUME_SET=4)),
               "homeassistant.helpers":helpers,
               "homeassistant.util":NS(dt=NS(now=lambda:self.now,utcnow=lambda:self.now,as_local=lambda value:value)),
               "homeassistant.auth.permissions.const":NS(POLICY_READ="read",POLICY_CONTROL="control"),
               "homeassistant.components.homeassistant.exposed_entities":NS(async_should_expose=lambda *a:True),
               package.__name__+".frigate":NS(query_events=AsyncMock())}
        scope=patch.dict(sys.modules,stubs)
        scope.start()
        self.addCleanup(scope.stop)
        self.hass.config_entries=NS(async_entries=lambda _: [self.entry])
        binding=import_module(package.__name__+".approval_activation").binding
        catalog=self.options["approval_catalog"]["entity_permissions"]
        for eid in (self.outlet,self.player):
            catalog[eid]={"permission":"control","area":"fixture","implementation_guard":DEVICE_COMMAND_GUARD}
        catalog["light.fixture"]={"permission":"control","area":"fixture"}
        self.options["approval_registry_bindings"]={eid:binding(self.hass,eid) for eid in catalog}
        for route,eid,op,phrase in (
                ("outlet_on",self.outlet,"switch_on","Schalte Beispielsteckdose ein"),
                ("outlet_off",self.outlet,"switch_off","Schalte Beispielsteckdose aus"),
                ("media_play",self.player,"media_play","Starte Beispielradio"),
                ("media_pause",self.player,"media_pause","Pausiere Beispielradio"),
                ("volume",self.player,"volume","Stelle Beispielradio auf {value} Prozent"),
                ("timer_cancel",self.timer,"timer_cancel","Stoppe Beispieltimer")):
            self.options["rules"].append({"id":route,"label":self.states[eid].name,"operation":op,
                                          "entities":[eid],"commands":[phrase]})
        handler=import_module(package.__name__+".conversation")
        self.agent=handler.NovaConversation(self.entry)
        self.agent.hass=self.hass
        self.agent.entity_id="conversation.fixture"
        history_access=import_module(package.__name__+".history_access")
        recorder=patch.object(history_access,"read_history",AsyncMock(return_value={
            "route":"synthetic_history","value":19.2,"status":"complete","unit":"°C"}))
        self.recorder=recorder.start()
        self.addCleanup(recorder.stop)

    async def service(self,domain,action,data,*,blocking,context):
        eid=data["entity_id"]
        state=self.states[eid]
        outcomes={"turn_on":"on","turn_off":"off","media_play":"playing","media_pause":"paused",
                  "start":"active","cancel":"idle"}
        if action in outcomes:
            state.state=outcomes[action]
        if action=="start":
            state.attributes["duration"]=data["duration"]
        if action=="volume_set":
            state.attributes["volume_level"]=data["volume_level"]

    async def say(self,text,session="dialog",*,device="fixture-device"):
        user=NS(text=text,context=NS(user_id="fixture-user"),language="de",device_id=device,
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
        self.assertIn("keine offene",await self.say("Ja",device="other-device"))
        self.assertIn("bestätigt",await self.say("Ja"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_awaited_once()
        self.assertEqual(self.native.await_args.args[:2],("timer","start"))
        self.assertEqual(self.native.await_args.args[2],{"entity_id":self.timer,"duration":"0:05:00"})
        self.provider._chat.assert_not_called()

    async def preview(self,text):
        commands=import_module(package.__name__+".device_commands")
        core=import_module(package.__name__+".core")
        return await commands.preview(self.hass,self.entry,NS(user_id=self.user.id),
                                      self.options,core.parse_rules(self.options["rules"]),text)

    async def test_all_native_services_preview_confirm_and_verify(self):
        cases=(
            ("Schalte Beispielsteckdose ein","switch","turn_on",self.outlet,{}),
            ("Schalte Beispielsteckdose aus","switch","turn_off",self.outlet,{}),
            ("Starte Beispielradio","media_player","media_play",self.player,{}),
            ("Stelle Beispielradio auf vierzig Prozent","media_player","volume_set",self.player,{"volume_level":0.4}),
            ("Pausiere Beispielradio","media_player","media_pause",self.player,{}),
            ("Starte Beispieltimer für fünf Minuten","timer","start",self.timer,{"duration":"0:05:00"}),
            ("Stoppe Beispieltimer","timer","cancel",self.timer,{}),
        )
        for text,domain,action,eid,params in cases:
            with self.subTest(text=text):
                self.native.reset_mock()
                self.assertEqual((await self.preview(text))["status"],"confirmation_required")
                self.assertIn("keine offene",await self.say("Ja"))
                self.assertTrue((await self.say(text)).endswith("?"))
                self.native.assert_not_called()
                self.assertIn("bestätigt",await self.say("Ja"))
                self.native.assert_awaited_once()
                self.assertEqual(self.native.await_args.args,(domain,action,{"entity_id":eid,**params}))
                self.assertEqual(self.native.await_args.kwargs["context"].user_id,self.user.id)
                self.assertIn("keine offene",await self.say("Ja"))
        self.provider._chat.assert_not_called()

    async def test_declines_and_permission_changes_do_not_dispatch(self):
        command="Schalte Beispielsteckdose ein"
        for text in ("Schalte sie ein","Schalte Beispielsteckdose nicht ein",
                     "Schalte Beispielsteckdose vielleicht ein","Schalte alle Steckdosen ein",
                     "Stelle Beispielradio auf ungefähr 40 Prozent","Starte Beispieltimer für etwa fünf Minuten"):
            self.assertEqual((await self.preview(text))["status"],"unresolved")
            self.assertFalse((await self.say(text)).endswith("?"))
            self.assertIn("keine offene",await self.say("Ja"))
        self.assertTrue((await self.say(command)).endswith("?"))
        self.assertIn("Abgebrochen",await self.say("Nein"))
        self.assertTrue((await self.say(command)).endswith("?"))
        self.denied.add((self.outlet,"control"))
        self.assertEqual((await self.preview(command))["status"],"rejected")
        self.assertIn("nicht sicher",await self.say("Ja"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()
        self.provider._chat.assert_not_called()

    async def test_duplicate_names_and_sonos_group_changes_do_not_dispatch(self):
        self.rows[self.outlet].aliases=("Beispielradio",)
        self.assertEqual((await self.preview("Starte Beispielradio"))["status"],"rejected")
        self.assertFalse((await self.say("Starte Beispielradio")).endswith("?"))
        self.rows[self.outlet].aliases=()
        self.assertTrue((await self.say("Starte Beispielradio")).endswith("?"))
        self.states[self.player].attributes["group_members"]=[self.player,"media_player.other"]
        self.assertEqual((await self.preview("Starte Beispielradio"))["status"],"rejected")
        self.assertIn("nicht sicher",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_timer_cancellation_cannot_cancel_a_different_run(self):
        timer=self.states[self.timer]
        timer.state="active"
        timer.attributes["finishes_at"]="synthetic-first-run"
        self.assertTrue((await self.say("Stoppe Beispieltimer")).endswith("?"))
        timer.attributes["finishes_at"]="synthetic-second-run"
        self.assertIn("nicht sicher",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_brightness_wish_runs_through_conversation_in_shadow_mode(self):
        regular=import_module(package.__name__+".light_regular")
        self.options["semantic_lighting"]="shadow"
        self.options[regular.KEY]=regular.build(self.hass,self.options,self.user,
                                               {"light.fixture":["on","brightness"]})
        self.provider.classify_light=AsyncMock(return_value='{"operation":"brightness","value":50,"transition":null}')
        for text in ("Ich hätte gerne das indirekte Licht im Beispielraum auf 50 Prozent.",
                     "Ich hätte gerne das indirekte Licht im Beispielraum auf 50% Helligkeit."):
            result=await self.say(text)
            self.assertIn("Simulation",result)
            self.assertIn("50 Prozent",result)
        self.assertEqual(self.provider.classify_light.await_count,2)
        self.assertNotIn("beispielraum",self.provider.classify_light.await_args.args[0])
        self.native.assert_not_called()

    async def test_absolute_zero_volume_dispatches_even_if_already_quiet(self):
        self.states[self.player].attributes["volume_level"]=0.01
        self.assertTrue((await self.say("Stelle Beispielradio auf 0 Prozent")).endswith("?"))
        self.assertIn("bestätigt",await self.say("Ja"))
        self.native.assert_awaited_once()
        self.assertEqual(self.native.await_args.args,("media_player","volume_set",
                            {"entity_id":self.player,"volume_level":0.0}))

    async def test_conflicting_templates_and_grouped_outlet_are_blocked(self):
        text="Schalte Beispielsteckdose ein"
        self.states[self.outlet].attributes["group_members"]=[self.outlet,"switch.other"]
        self.assertEqual((await self.preview(text))["status"],"rejected")
        self.assertFalse((await self.say(text)).endswith("?"))
        del self.states[self.outlet].attributes["group_members"]
        self.options["rules"].append({"id":"disabled_collision","label":"Andere Vorlage",
            "operation":"switch_on","entities":["switch.other"],"commands":[text],"enabled":False})
        self.assertEqual((await self.preview(text))["status"],"ambiguous")
        self.assertFalse((await self.say(text)).endswith("?"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()
