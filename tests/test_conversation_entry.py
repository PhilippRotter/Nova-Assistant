"""Exercise the conversation entity with synthetic Home Assistant boundaries."""
from datetime import datetime, timedelta, timezone
from enum import IntFlag
from importlib import import_module
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, patch

package=ModuleType("nova_conversation_entry_test")
package.__path__=[str(Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_conversation_entry_test.approvals import ApprovalError, DEVICE_COMMAND_GUARD, RELAY_COMMAND_GUARD, SCHEMA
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
        self.climate="climate.fixture"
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
                (self.player,"Beispielradio","sonos","paused",{"group_members":[self.player],"supported_features":31}),
                (self.climate,"Beispielthermostat","demo","heat",{"supported_features":1,"temperature":20,
                 "current_temperature":19.5,"min_temp":15,"max_temp":25,"target_temp_step":0.5}),
                ("light.fixture","Indirektes Licht im Beispielraum","shelly","off",
                 {"supported_color_modes":["brightness"]})):
            rows[eid]=NS(entity_id=eid,name=name,original_name=name,device_id="fixture-device",
                         area_id="fixture",platform=platform,disabled_by=None,aliases=())
            self.states[eid]=NS(entity_id=eid,name=name,state=status,attributes=attrs,last_changed=self.now,last_updated=self.now)
        rows[self.temp].platform="template"
        for eid,row in rows.items():
            row.id=row.unique_id=eid
            row.config_entry_id=None
        helpers=NS(
            entity_registry=NS(async_get=lambda hass:NS(entities=rows,async_get=rows.get)),
            device_registry=NS(async_get=lambda hass:NS(async_get=lambda _:NS(area_id="fixture"))),
            area_registry=NS(async_get=lambda hass:NS(
                async_get_area=lambda eid:NS(id="fixture",name="Beispielraum") if eid=="fixture" else None,
                async_list_areas=lambda:[NS(id="fixture",name="Beispielraum",aliases=())])),
            floor_registry=NS(async_get=lambda hass:NS()),
        )
        self.denied=set()
        self.user=NS(id="fixture-user",is_active=True,is_admin=True,system_generated=False,
                     permissions=NS(check_entity=lambda eid,policy:(eid,policy) not in self.denied))
        self.native=AsyncMock(side_effect=self.service)
        self.hass=NS(states=NS(get=self.states.get,async_all=lambda domain=None: [
            state for eid,state in self.states.items() if domain is None or eid.startswith(domain+".")]),
            auth=NS(async_get_user=AsyncMock(side_effect=lambda uid:self.user if uid==self.user.id else None)),
            services=NS(async_call=self.native),config=NS(units=NS(temperature_unit="°C")))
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
               "homeassistant.components.media_player":NS(MediaPlayerEntityFeature=NS(PLAY=1,PAUSE=2,VOLUME_SET=4,NEXT_TRACK=8,PREVIOUS_TRACK=16)),
               "homeassistant.components.climate":NS(ClimateEntityFeature=NS(TARGET_TEMPERATURE=1)),
               "homeassistant.components.vacuum":NS(VacuumEntityFeature=NS(START=1,PAUSE=2,RETURN_TO_BASE=4)),
               "homeassistant.components.todo":NS(TodoListEntityFeature=NS(CREATE_TODO_ITEM=1,UPDATE_TODO_ITEM=2,DELETE_TODO_ITEM=4)),
               "homeassistant.components.cover":NS(CoverEntityFeature=NS(OPEN=1,CLOSE=2)),
               "homeassistant.exceptions":NS(HomeAssistantError=type("HomeAssistantError",(Exception,),{})),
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
        for eid in (self.outlet,self.player,self.climate):
            catalog[eid]={"permission":"control","area":"fixture","implementation_guard":DEVICE_COMMAND_GUARD}
        catalog["light.fixture"]={"permission":"control","area":"fixture"}
        self.options["approval_registry_bindings"]={eid:binding(self.hass,eid) for eid in catalog}
        for route,eid,op,phrase in (
                ("outlet_on",self.outlet,"switch_on","Schalte Beispielsteckdose ein"),
                ("outlet_off",self.outlet,"switch_off","Schalte Beispielsteckdose aus"),
                ("outlet_status",self.outlet,"switch_status","Ist Beispielsteckdose eingeschaltet?"),
                ("media_play",self.player,"media_play","Starte Beispielradio"),
                ("media_pause",self.player,"media_pause","Pausiere Beispielradio"),
                ("volume",self.player,"volume","Stelle Beispielradio auf {value} Prozent"),
                ("timer_cancel",self.timer,"timer_cancel","Stoppe Beispieltimer"),
                ("timer_pause",self.timer,"timer_pause","Pausiere Beispieltimer"),
                ("timer_resume",self.timer,"timer_resume","Setze Beispieltimer fort"),
                ("timer_remaining",self.timer,"timer_remaining","Wie lange läuft Beispieltimer?"),
                ("media_resume",self.player,"media_resume","Setze Beispielradio fort"),
                ("media_next",self.player,"media_next_track","Wechsle beim Beispielradio zum nächsten Titel"),
                ("media_previous",self.player,"media_previous_track","Wechsle beim Beispielradio zum vorherigen Titel"),
                ("media_status",self.player,"media_status","Spielt Beispielradio?"),
                ("media_volume_status",self.player,"media_volume_status","Wie laut ist Beispielradio?"),
                ("climate_temperature",self.climate,"climate_temperature","Wie warm meldet Beispielthermostat?"),
                ("climate_setpoint_preview",self.climate,"climate_setpoint_preview","Stelle Beispielthermostat auf {value} Grad")):
            self.options["rules"].append({"id":route,"label":self.states[eid].name,"operation":op,
                                          "entities":[eid],"commands":[phrase]})
        handler=import_module(package.__name__+".conversation")
        self.agent=handler.NovaConversation(self.entry)
        self.agent.hass=self.hass
        self.agent.entity_id="conversation.fixture"
        history_access=import_module(package.__name__+".history_access")
        self.read_fixture_history=history_access.read_history
        recorder=patch.object(history_access,"read_history",AsyncMock(return_value={
            "route":"synthetic_history","value":19.2,"status":"complete","unit":"°C"}))
        self.recorder=recorder.start()
        self.addCleanup(recorder.stop)

    async def service(self,domain,action,data,*,blocking,context,return_response=False):
        eid=data["entity_id"]
        if domain=="todo":
            if action=="get_items":
                return {eid:{"items":[dict(item) for item in self.items if "status" not in data or item["status"]==data["status"]]}}
            if action=="add_item":
                sequence=getattr(self,"shopping_add_sequence",0)
                self.shopping_add_sequence=sequence+1
                uid=f"fixture-added-{sequence}" if sequence else "fixture-added"
                self.items.append({"summary":data["item"],"uid":uid,"status":"needs_action"})
            elif action=="update_item":
                item=next(item for item in self.items if item["uid"]==data["item"])
                if "status" in data:
                    item["status"]=data["status"]
                if "rename" in data:
                    item["summary"]=data["rename"]
            elif action=="remove_item":
                self.items[:]=[item for item in self.items if item["uid"] not in data["item"]]
            else:
                raise AssertionError(action)
            self.states[eid].state=str(sum(item["status"]=="needs_action" for item in self.items))
            return
        if domain=="vacuum":
            self.states[eid].state={"start":"cleaning","pause":"paused","return_to_base":"returning"}[action]
            return
        if domain=="light":
            for target in eid if isinstance(eid,list) else [eid]:
                state=self.states[target]
                state.state="on" if action=="turn_on" else "off"
                if "brightness_pct" in data:
                    state.attributes["brightness"]=round(data["brightness_pct"]*255/100)
            return
        state=self.states[eid]
        outcomes={"turn_on":"on","turn_off":"off","media_play":"playing","media_pause":"paused",
                  "start":"active","pause":"paused","cancel":"idle"}
        if action in outcomes:
            state.state=outcomes[action]
        if action=="start":
            if "duration" in data:
                state.attributes["duration"]=data["duration"]
                state.attributes["remaining"]=data["duration"]
            hour,minute,second=map(int,state.attributes["remaining"].split(":"))
            state.attributes["finishes_at"]=(self.now+timedelta(hours=hour,minutes=minute,seconds=second)).isoformat()
        if action=="pause":
            state.attributes.pop("finishes_at",None)
        if action=="volume_set":
            state.attributes["volume_level"]=data["volume_level"]

    async def say(self,text,session="dialog",*,device="fixture-device",language="de",user_id="fixture-user"):
        user=NS(text=text,context=NS(user_id=user_id),language=language,device_id=device,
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
        self.assertEqual((await self.preview("Starte Beispielradio"))["status"],"ambiguous")
        self.assertIn("Welches einzelne Gerät",await self.say("Starte Beispielradio"))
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
        self.assertIn("Welches einzelne Gerät",await self.say(text))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def confirm_action(self,text,domain,service,eid,**params):
        self.native.reset_mock()
        self.assertEqual((await self.preview(text))["status"],"confirmation_required")
        self.assertTrue((await self.say(text)).endswith("?"))
        self.native.assert_not_called()
        response=await self.say("Ja")
        self.native.assert_awaited_once()
        self.assertEqual(self.native.await_args.args,(domain,service,{"entity_id":eid,**params}))
        return response

    async def test_sonos_status_and_new_playback_simulations(self):
        self.assertEqual((await self.preview("Spielt Beispielradio?"))["status"],"read_only")
        self.assertIn("Pausiert",await self.say("Spielt Beispielradio?"))
        resume="Setze Beispielradio fort"
        self.assertEqual((await self.preview(resume))["status"],"simulation_only")
        self.assertIn("Simulation",await self.say(resume))
        self.states[self.player].state="playing"
        for direction in ("nächsten","vorherigen"):
            text=f"Wechsle beim Beispielradio zum {direction} Titel"
            self.assertEqual((await self.preview(text))["status"],"simulation_only")
            self.assertIn("Simulation",await self.say(text))
            self.assertIn("keine offene",await self.say("Ja"))
        self.assertIn("Spielt.",await self.say("Spielt Beispielradio?"))
        self.native.assert_not_called()

    async def test_sonos_track_simulation_rejects_missing_feature_and_group(self):
        self.states[self.player].state="playing"
        text="Wechsle beim Beispielradio zum nächsten Titel"
        self.states[self.player].attributes["supported_features"]=7
        self.assertEqual((await self.preview(text))["status"],"rejected")
        self.states[self.player].attributes["supported_features"]=31
        self.states[self.player].attributes["group_members"].append("media_player.other")
        self.assertEqual((await self.preview(text))["status"],"rejected")
        self.assertEqual((await self.preview("Spielt Beispielradio?"))["status"],"rejected")
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_timer_pause_resume_remaining_cancel_and_expiry(self):
        text="Wie lange läuft Beispieltimer?"
        self.assertIn("inaktiv",await self.say(text))
        await self.confirm_action("Starte Beispieltimer für fünf Minuten","timer","start",self.timer,duration="0:05:00")
        self.now+=timedelta(minutes=1)
        remaining=await self.preview(text)
        self.assertEqual(remaining["status"],"read_only")
        self.assertIn("4 Min. 0 Sek.",await self.say(text))
        self.states[self.timer].attributes["remaining"]="0:04:00"
        await self.confirm_action("Pausiere Beispieltimer","timer","pause",self.timer)
        self.now+=timedelta(minutes=3)
        self.assertIn("Pausiert, noch 4 Min.",await self.say(text))
        await self.confirm_action("Setze Beispieltimer fort","timer","start",self.timer)
        self.assertIn("4 Min.",await self.say(text))
        self.now+=timedelta(minutes=5)
        self.assertEqual((await self.preview(text))["status"],"rejected")
        await self.confirm_action("Stoppe Beispieltimer","timer","cancel",self.timer)
        self.assertIn("inaktiv",await self.say(text))

    async def test_timer_rechecks_run_and_read_permission(self):
        await self.confirm_action("Starte Beispieltimer für fünf Minuten","timer","start",self.timer,duration="0:05:00")
        self.native.reset_mock()
        self.assertTrue((await self.say("Pausiere Beispieltimer")).endswith("?"))
        self.states[self.timer].attributes["finishes_at"]=(self.now+timedelta(minutes=6)).isoformat()
        self.assertIn("nicht sicher",await self.say("Ja"))
        self.denied.add((self.timer,"read"))
        self.assertEqual((await self.preview("Wie lange läuft Beispieltimer?"))["status"],"rejected")
        self.native.assert_not_called()

    async def test_thermostat_read_and_preview_never_arm_or_write(self):
        self.options["rules"][-1]["max_age"]=120
        self.options["rules"][-2]["max_age"]=120
        self.assertIn("19.5 °C",await self.say("Wie warm meldet Beispielthermostat?"))
        valid="Stelle Beispielthermostat auf 20,5 Grad"
        self.assertEqual((await self.preview(valid))["status"],"simulation_only")
        self.assertIn("Simulation",await self.say(valid))
        self.assertIn("keine offene",await self.say("Ja"))
        for invalid in ("Stelle Beispielthermostat auf 25,5 Grad","Stelle Beispielthermostat auf 20,3 Grad"):
            self.assertEqual((await self.preview(invalid))["status"],"rejected")
        self.assertEqual((await self.preview("Stelle Thermostat auf 20 Grad"))["status"],"unresolved")
        self.states[self.climate].attributes["target_temp_low"]=18
        self.assertEqual((await self.preview(valid))["status"],"rejected")
        del self.states[self.climate].attributes["target_temp_low"]
        self.now+=timedelta(minutes=3)
        self.assertEqual((await self.preview(valid))["status"],"rejected")
        self.assertEqual((await self.preview("Wie warm meldet Beispielthermostat?"))["status"],"rejected")
        self.native.assert_not_called()

    async def test_scoped_read_grant_is_not_a_control_grant(self):
        grants=self.options["approval_catalog"]["entity_permissions"]
        grants[self.player]["permission"]="read"
        self.denied.add((self.player,"control"))
        self.assertIn("Pausiert",await self.say("Spielt Beispielradio?"))
        self.assertEqual((await self.preview("Starte Beispielradio"))["status"],"rejected")
        self.assertIn("keine offene",await self.say("Ja"))
        self.states[self.player].state="unavailable"
        self.assertEqual((await self.preview("Spielt Beispielradio?"))["status"],"rejected")
        grants.pop(self.player)
        self.assertEqual((await self.preview("Spielt Beispielradio?"))["status"],"rejected")
        self.native.assert_not_called()

    def setup_light_group(self, *, allow_on=True):
        from copy import copy
        regular=import_module(package.__name__+".light_regular")
        binding=import_module(package.__name__+".approval_activation").binding
        group="light.fixture_group"
        individual="light.fixture_individual"
        members=tuple(f"light.fixture_leaf_{i}" for i in range(3))
        for eid,name in ((group,"Beispielensemble"),(individual,"Beispielraum Seitlich"),
                         *zip(members,("Seitliches Licht Nord","Seitliches Licht Süd","Seitliches Licht West"))):
            row=copy(self.rows["light.fixture"])
            row.entity_id=row.id=row.unique_id=eid
            row.name=row.original_name=name
            self.rows[eid]=row
            self.states[eid]=NS(entity_id=eid,name=name,state="off",last_changed=self.now,
                                attributes={"supported_color_modes":["brightness"]})
        self.rows[group].platform="group"
        self.rows[group].aliases=("Seitliches Licht Beispielraum",)
        self.states[group].attributes["entity_id"]=list(members)
        catalog=self.options["approval_catalog"]["entity_permissions"]
        catalog[group]={"permission":"control","area":"fixture","group_members_expected":list(members),
                        "group_members_do_not_inherit_permission":True}
        catalog[individual]={"permission":"control","area":"fixture"}
        self.options["approval_registry_bindings"].update({eid:binding(self.hass,eid)
                                                            for eid in (group,individual,*members)})
        self.options["semantic_lighting"]="active"
        ops=["brightness","on"] if allow_on else ["brightness"]
        self.options[regular.KEY]=regular.build(self.hass,self.options,self.user,
                                               {group:ops,individual:["on","brightness"]})
        self.provider.classify_light=AsyncMock(return_value='{"operation":"brightness","value":50,"transition":null}')
        return group,individual,members

    async def test_room_qualified_polite_brightness_confirms_only_group_leaves(self):
        group,individual,members=self.setup_light_group()
        for phrase in ("Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent.",
                       "Ich hätte gern das seitliche Licht in dem Beispielraum auf 50% Helligkeit."):
            answer=await self.say(phrase)
            self.assertIn("3 Leuchten",answer)
            self.assertTrue(answer.endswith("?"),answer)
            self.native.assert_not_called()
            self.assertIn("abgebrochen",await self.say("Nein"))
        self.assertTrue((await self.say("Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent.")).endswith("?"))
        self.assertIn("keine offene",await self.say("Ja","other"))
        self.assertTrue((await self.say("Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent.")).endswith("?"))
        self.assertIn("keine offene",await self.say("Ja",device="other-device"))
        self.native.assert_not_called()
        self.assertTrue((await self.say("Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent.")).endswith("?"))
        self.assertIn("aller 3 Leuchten",await self.say("Ja"))
        self.native.assert_awaited_once()
        domain,service,data=self.native.await_args.args
        self.assertEqual((domain,service),("light","turn_on"))
        self.assertCountEqual(data["entity_id"],members)
        self.assertEqual(self.states[individual].state,"off")
        self.assertIn("keine offene",await self.say("Ja"))

    async def test_explicit_individual_is_not_rerouted_to_group(self):
        group,individual,members=self.setup_light_group()
        self.assertIn("beispielraum seitlich",(await self.say(
            "Ich hätte gerne Beispielraum Seitlich auf 50 Prozent.")).casefold())
        self.native.assert_not_called()
        await self.say("Ja")
        self.assertEqual(self.native.await_args.args[2]["entity_id"],individual)
        self.assertTrue(all(self.states[eid].state=="off" for eid in members))

    async def test_room_qualified_collision_with_unapproved_individual_stays_ambiguous(self):
        group,individual,_=self.setup_light_group()
        self.rows[individual].aliases=("Seitliches Licht",)
        regular=import_module(package.__name__+".light_regular")
        self.options[regular.KEY]=regular.build(self.hass,self.options,self.user,
                                               {group:["on","brightness"]})
        text="Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent."
        self.assertIn("nicht eindeutig",await self.say(text))
        self.provider.classify_light.assert_not_called()
        self.native.assert_not_called()

    async def test_unapproved_group_does_not_fall_back_to_similar_individual(self):
        _,individual,members=self.setup_light_group()
        regular=import_module(package.__name__+".light_regular")
        self.options[regular.KEY]=regular.build(self.hass,self.options,self.user,
                                               {individual:["on","brightness"]})
        self.assertIn("nicht freigegeben",await self.say(
            "Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent."))
        self.assertIn("nicht freigegeben",await self.say(
            "Ich hätte gerne Seitliches Licht Nord auf 50 Prozent."))
        self.provider.classify_light.assert_not_called()
        self.native.assert_not_called()

    async def test_group_membership_and_registry_change_are_rejected_before_confirmation(self):
        group,_,members=self.setup_light_group()
        text="Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent."
        self.states[group].attributes["entity_id"]=list(members[:-1])
        self.assertIn("nicht eindeutig und sicher",await self.say(text))
        self.states[group].attributes["entity_id"]=list(members)
        self.rows[group].unique_id="synthetic-replacement"
        self.assertIn("nicht eindeutig und sicher",await self.say(text))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_group_confirmation_rechecks_leaf_binding(self):
        _,_,members=self.setup_light_group()
        text="Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent."
        self.assertTrue((await self.say(text)).endswith("?"))
        self.rows[members[0]].unique_id="synthetic-replacement"
        self.assertIn("nicht mehr freigegeben",await self.say("Ja"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_group_brightness_cannot_wake_off_leaves_without_on_permission(self):
        _,_,members=self.setup_light_group(allow_on=False)
        text="Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent."
        self.assertIn("nicht eindeutig und sicher",await self.say(text))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()
        for eid in members:
            self.states[eid].state="on"
            self.states[eid].attributes["brightness"]=80
        self.assertTrue((await self.say(text)).endswith("?"))
        self.assertIn("aller 3 Leuchten",await self.say("Ja"))
        self.native.assert_awaited_once()

    async def test_two_room_qualified_groups_stay_ambiguous(self):
        from copy import copy
        group,_,_=self.setup_light_group()
        other="light.fixture_second_group"
        self.rows[other]=copy(self.rows[group])
        self.rows[other].entity_id=other
        self.rows[other].name="Zweites Beispielensemble"
        self.rows[other].original_name="Zweites Beispielensemble"
        # Even a disabled, unapproved second group is a collision.
        self.rows[other].disabled_by="user"
        self.assertIn("nicht eindeutig",await self.say(
            "Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent."))
        self.provider.classify_light.assert_not_called()
        self.native.assert_not_called()

    async def test_outlet_status_uses_read_grant_and_checks_live_state(self):
        grant=self.options["approval_catalog"]["entity_permissions"][self.outlet]
        text="Ist Beispielsteckdose eingeschaltet?"
        self.assertEqual((await self.preview(text))["status"],"read_only")
        self.assertIn("Ausgeschaltet",await self.say(text))
        grant["permission"]="read"
        self.states[self.outlet].state="on"
        self.assertIn("Eingeschaltet",await self.say("Bitte, "+text))
        self.assertEqual((await self.preview("Schalte Beispielsteckdose aus"))["status"],"rejected")
        self.assertIn("keine offene",await self.say("Ja"))
        self.states[self.outlet].attributes["group_members"]=[self.outlet,"switch.other"]
        self.assertEqual((await self.preview(text))["status"],"rejected")
        del self.states[self.outlet].attributes["group_members"]
        self.states[self.outlet].attributes["assumed_state"]=True
        self.assertEqual((await self.preview(text))["status"],"rejected")
        del self.states[self.outlet].attributes["assumed_state"]
        rule=next(rule for rule in self.options["rules"] if rule["id"]=="outlet_status")
        rule["max_age"]=60
        self.now+=timedelta(minutes=2)
        self.assertEqual((await self.preview(text))["status"],"rejected")
        self.native.assert_not_called()
        self.provider._chat.assert_not_called()

    async def test_polite_command_matches_only_the_explicit_target_and_operation(self):
        off="Schalte Beispielsteckdose aus"
        on="Schalte Beispielsteckdose ein"
        text="Bitte, "+on+"!"
        await self.confirm_action(text,"switch","turn_on",self.outlet)
        await self.confirm_action("Schalte bitte Beispielsteckdose aus","switch","turn_off",self.outlet)
        self.native.reset_mock()
        for invalid in ("Bitte, schalte sie ein", "Bitte, "+on+" oder "+off, "Bitte, "+on+"?",
                        "Bitte, schalte Beispielsteckdose nicht ein"):
            self.assertEqual((await self.preview(invalid))["status"],"unresolved")
        # The shorter normalized sentence cannot hide a different spoken target.
        self.rows[self.player].aliases=("Beispielsteckdose ein bitte",)
        text=on+" bitte"
        self.assertEqual((await self.preview(text))["status"],"rejected")
        self.assertIn("nicht eindeutig, freigegeben oder verfügbar",await self.say(text))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_sonos_spoken_percentage_and_volume_status(self):
        await self.confirm_action("Bitte, stelle Beispielradio auf 35%","media_player","volume_set",self.player,
                                  volume_level=0.35)
        self.native.reset_mock()
        text="Wie laut ist Beispielradio?"
        self.assertEqual((await self.preview(text))["status"],"read_only")
        self.assertIn("35 Prozent",await self.say(text))
        self.states[self.player].attributes["is_volume_muted"]=True
        self.assertIn("Stummgeschaltet",await self.say(text))
        self.states[self.player].attributes["volume_level"]=1.2
        self.assertEqual((await self.preview(text))["status"],"rejected")
        self.states[self.player].attributes["volume_level"]=0.35
        self.states[self.player].attributes["group_members"].append("media_player.other")
        self.assertEqual((await self.preview(text))["status"],"rejected")
        self.native.assert_not_called()

    async def test_household_timer_with_polite_variants_and_named_status(self):
        await self.confirm_action("Bitte, starte Beispieltimer für fünf Minuten","timer","start",
                                  self.timer,duration="0:05:00")
        self.assertIn("5 Min.",await self.say("Wie lange läuft Beispieltimer, bitte?"))
        await self.confirm_action("Pausiere Beispieltimer bitte","timer","pause",self.timer)
        await self.confirm_action("Bitte setze Beispieltimer fort","timer","start",self.timer)
        await self.confirm_action("Stoppe Beispieltimer, bitte","timer","cancel",self.timer)
        self.assertIn("inaktiv",await self.say("Wie lange läuft Beispieltimer?"))

    def add_scoped_fixture(self,eid,name,platform,state,attributes,*,permission="control",guard=DEVICE_COMMAND_GUARD):
        binding=import_module(package.__name__+".approval_activation").binding
        self.rows[eid]=NS(entity_id=eid,id=eid,unique_id=eid,name=name,original_name=name,device_id="fixture-device",
                          area_id="fixture",platform=platform,disabled_by=None,aliases=(),config_entry_id=None)
        self.states[eid]=NS(entity_id=eid,name=name,state=state,attributes=attributes,
                            last_changed=self.now,last_updated=self.now)
        self.options["approval_catalog"]["entity_permissions"][eid]={"area":"fixture","permission":permission,
                                                                      "implementation_guard":guard}
        self.options["approval_registry_bindings"][eid]=binding(self.hass,eid)

    def add_rule(self,eid,operation,phrase,**params):
        self.options["rules"].append(dict(id=operation,label=self.states[eid].name,entities=[eid],
                                          operation=operation,commands=[phrase],**params))

    async def test_relay_is_separate_from_outlet_and_requires_its_own_scope(self):
        for platform in ("shelly","mqtt"):
            with self.subTest(platform=platform):
                eid=f"switch.fixture_{platform}"
                label="Beispielrelais"
                self.add_scoped_fixture(eid,label,platform,"off",{},guard=RELAY_COMMAND_GUARD)
                self.add_rule(eid,"relay_on",f"Schalte {label} ein")
                self.add_rule(eid,"relay_off",f"Schalte {label} aus")
                self.add_rule(eid,"relay_status",f"Ist {label} eingeschaltet?")
                self.native.reset_mock()
                self.assertIn("Ausgeschaltet",await self.say(f"Ist {label} eingeschaltet?"))
                self.native.assert_not_called()
                await self.confirm_action(f"Schalte {label} ein","switch","turn_on",eid)
                await self.confirm_action(f"Schalte {label} aus","switch","turn_off",eid)
                self.native.reset_mock()
                self.assertTrue((await self.say(f"Schalte {label} ein")).endswith("?"))
                self.options["approval_catalog"]["entity_permissions"][eid]["implementation_guard"]="protected_fixture"
                self.assertIn("nicht sicher",await self.say("Ja"))
                self.assertEqual((await self.preview(f"Schalte {label} aus"))["status"],"rejected")
                self.native.assert_not_called()
                self.options["rules"]=[r for r in self.options["rules"] if eid not in r["entities"]]
                self.rows.pop(eid)
                self.states.pop(eid)

    async def test_relay_confirmation_rejects_new_wrapper_for_same_source(self):
        eid="switch.fixture_relay"
        self.add_scoped_fixture(eid,"Beispielrelais","shelly","off",{},guard=RELAY_COMMAND_GUARD)
        text="Schalte Beispielrelais ein"
        self.add_rule(eid,"relay_on",text)
        self.assertTrue((await self.say(text)).endswith("?"))
        wrapper=NS(data={"entity_id":eid},options={})
        self.hass.config_entries.async_entries=lambda domain: (
            [wrapper] if domain=="switch_as_x" else [self.entry])
        self.assertIn("nicht sicher",await self.say("Ja"))
        self.assertEqual((await self.preview(text))["status"],"rejected")
        self.native.assert_not_called()

    async def test_native_vacuum_sequence_and_feature_change(self):
        eid="vacuum.fixture_robot"
        self.add_scoped_fixture(eid,"Beispielsauger","roborock","docked",{"supported_features":7})
        for op,text in (("vacuum_status","Was meldet Beispielsauger?"),("vacuum_start","Starte Beispielsauger"),
                        ("vacuum_pause","Pausiere Beispielsauger"),("vacuum_dock","Schicke Beispielsauger zur Station")):
            self.add_rule(eid,op,text)
        self.assertIn("Ladestation",await self.say("Was meldet Beispielsauger?"))
        self.native.assert_not_called()
        await self.confirm_action("Starte Beispielsauger","vacuum","start",eid)
        await self.confirm_action("Pausiere Beispielsauger","vacuum","pause",eid)
        self.native.reset_mock()
        self.assertTrue((await self.say("Schicke Beispielsauger zur Station")).endswith("?"))
        self.states[eid].attributes["supported_features"]=3
        self.assertIn("nicht sicher",await self.say("Ja"))
        self.native.assert_not_called()
        self.states[eid].attributes["supported_features"]=7
        await self.confirm_action("Schicke Beispielsauger zur Station","vacuum","return_to_base",eid)
        self.native.reset_mock()
        self.assertEqual((await self.preview("Starte Beispielsauger"))["status"],"rejected")
        self.assertEqual((await self.preview("Starte alle Sauger"))["status"],"unresolved")
        self.native.assert_not_called()

    def shopping_fixture(self):
        eid="todo.fixture_shop"
        self.add_scoped_fixture(eid,"Beispielliste","shopping_list","0",{"supported_features":3})
        self.items=[]
        self.add_rule(eid,"shopping_status","Wie viele Einkäufe sind auf Beispielliste offen?")
        self.add_rule(eid,"shopping_add","Füge {text} zu Beispielliste hinzu")
        self.add_rule(eid,"shopping_complete","Erledige {text} auf Beispielliste")
        return eid

    async def test_shopping_rules_after_sixty_entries_use_non_admin_assist_context(self):
        core=import_module(package.__name__+".core")
        eid=self.shopping_extended_fixture()
        tablet=NS(id="fixture-assist-user",is_active=True,is_admin=False,system_generated=False,
                  permissions=NS(check_entity=lambda entity,policy: (entity,policy) not in self.denied))
        system=NS(id="fixture-generated-user",is_active=True,is_admin=False,system_generated=True,
                  permissions=tablet.permissions)
        people={u.id:u for u in (self.user,tablet,system)}
        self.hass.auth.async_get_user.side_effect=people.get
        operations={"shopping_add","shopping_complete","shopping_remove"}
        original=[r for r in self.options["rules"] if r.get("operation") not in operations]
        existing=original+[
            dict(id=f"fixture_read_{i}",label=f"Fixture reading {i}",operation="read",entities=[self.temp])
            for i in range(60-len(original))
        ]
        shopping=[{**r,"users":[tablet.id]} for r in self.options["rules"] if r.get("operation") in operations]
        self.options["rules"]=existing+shopping
        self.assertFalse(self.options["allow_control"])
        parsed=core.parse_rules(self.options["rules"])
        self.assertEqual(len(parsed),63)
        self.assertEqual(parsed[:60],core.parse_rules(existing))
        self.assertEqual({r.operation for r in parsed[60:]},operations)
        fillers=[dict(existing[-1],id=f"fixture_capacity_{i}") for i in range(58)]
        self.assertEqual(len(core.parse_rules(self.options["rules"]+fillers[:57])),120)
        with self.assertRaisesRegex(core.Invalid,"at most 120 entries"):
            core.parse_rules(self.options["rules"]+fillers)

        add="Schreib Äpfel auf die Einkaufsliste."
        for uid in (None,self.user.id,system.id):
            with self.subTest(uid=uid):
                self.assertNotIn("hinzugefügt",await self.say(add,user_id=uid))
        self.native.assert_not_called()
        for denied_policy in ("read","control"):
            self.denied.add((eid,denied_policy))
            self.assertNotIn("hinzugefügt",await self.say(add,user_id=tablet.id))
            self.native.assert_not_called()
            self.denied.clear()

        self.assertIn("hinzugefügt",await self.say(add,user_id=tablet.id))
        self.assertIn("wirklich",await self.say("Hak Äpfel auf der Einkaufsliste ab.",user_id=tablet.id))
        self.assertIn("abgehakt",await self.say("Ja",user_id=tablet.id))
        self.assertTrue((await self.say("Streich Brot von der Einkaufsliste.",user_id=tablet.id)).startswith("Soll ich"))
        self.assertIn("keine offene",await self.say("Ja",user_id=self.user.id))
        self.assertIn("keine offene",await self.say("Ja",session="another",user_id=tablet.id))
        self.assertIn("entfernt",await self.say("Ja",user_id=tablet.id))
        self.assertIn("keine offene",await self.say("Ja",user_id=tablet.id))
        self.assertEqual([(c.args[1],c.args[2]["entity_id"],c.kwargs["context"].user_id)
                          for c in self.native.await_args_list if c.args[1]!="get_items"],
                         [(op,eid,tablet.id) for op in ("add_item","update_item","remove_item")])

        self.native.reset_mock()
        self.rows[eid].unique_id="fixture-replaced-list"
        self.assertNotIn("hinzugefügt",await self.say("Schreib Reis auf die Einkaufsliste.",user_id=tablet.id))
        self.native.assert_not_called()

    async def test_shopping_read_works_before_both_native_write_gates_are_enabled(self):
        eid=self.shopping_extended_fixture()
        self.options["rules"].append(dict(id="fixture_list",operation="list",label="Beispielliste",
                                         entities=[eid],fast_aliases=["Was steht auf der Einkaufsliste?"]))
        people=[
            NS(id="fixture-first-assist-user",is_active=True,is_admin=False,system_generated=False),
            NS(id="fixture-second-assist-user",is_active=True,is_admin=False,system_generated=False),
            NS(id="fixture-unlisted-assist-user",is_active=True,is_admin=False,system_generated=False),
        ]
        for person in people:
            person.permissions=self.user.permissions
        self.hass.auth.async_get_user.side_effect={p.id:p for p in people}.get
        for rule in self.options["rules"]:
            if rule.get("operation") in ("shopping_add","shopping_complete","shopping_remove"):
                rule["users"]=[p.id for p in people[:2]]
        grant=self.options["approval_catalog"]["entity_permissions"][eid]
        scenarios=((False,False),(True,False),(False,True),(True,True))
        add="Schreib einen Testapfel auf die Einkaufsliste."
        remove="Streiche Brot von der Einkaufsliste."
        for native,guard in scenarios:
            with self.subTest(native=native,guard=guard):
                self.options.pop("device_commands_enabled",None)
                if native:
                    self.options["device_commands_enabled"]=True
                grant["implementation_guard"]=DEVICE_COMMAND_GUARD if guard else "Review only named items"
                self.assertFalse(self.options["allow_control"])
                self.native.reset_mock()
                for user in people[:2]:
                    self.assertIn("Brot",await self.say("Was steht auf der Einkaufsliste?",user_id=user.id))
                self.native.reset_mock()
                if native and guard:
                    self.assertIn("hinzugefügt",await self.say(add,user_id=people[0].id))
                    self.assertTrue((await self.say(remove,user_id=people[1].id)).startswith("Soll ich"))
                    self.assertIn("keine offene",await self.say("Ja",user_id=people[2].id))
                    self.assertIn("entfernt",await self.say("Ja",user_id=people[1].id))
                    writes=[(call.args[1],call.kwargs["context"].user_id)
                            for call in self.native.await_args_list if call.args[1]!="get_items"]
                    self.assertEqual(writes,[("add_item",people[0].id),("remove_item",people[1].id)])
                    self.native.reset_mock()
                    self.assertNotIn("hinzugefügt",await self.say(add,user_id=people[2].id))
                    self.native.assert_not_called()
                else:
                    for user in people[:2]:
                        for phrase in (add,add.replace("Schreib","Setze"),remove):
                            self.assertIn("Gerätebefehl ist nicht eindeutig",await self.say(phrase,user_id=user.id))
                    self.native.assert_not_called()
        self.provider._chat.assert_not_called()

    async def test_hybrid_prompt_for_status_is_unchanged_with_120_rules(self):
        existing=list(self.options["rules"])
        filler=[
            dict(id=f"fixture_read_{index}",label=f"Other fixture reading {index}",operation="read",entities=[self.temp])
            for index in range(120-len(existing))
        ]
        text="Kannst du mir sagen, ob die Beispielsteckdose eingeschaltet ist?"
        requests=[]
        self.semantic_choice("switch_status")
        for count in (60,120):
            self.options["rules"]=existing+filler[:count-len(existing)]
            self.provider._read_cache.clear()
            self.provider._chat.reset_mock()
            self.assertIn("Ausgeschaltet",await self.say(text))
            self.provider._chat.assert_awaited_once()
            _,messages,schema=self.provider._chat.await_args.args
            self.assertEqual(schema["properties"]["choice"]["enum"],["unknown","1"])
            requests.append((messages,schema))
        self.assertEqual(requests[0],requests[1])

    async def test_shopping_conversation_diagnoses_denial_without_disclosing_context(self):
        self.shopping_extended_fixture()
        rule=next(rule for rule in self.options["rules"] if rule.get("operation")=="shopping_add")
        rule["users"]=[self.user.id]
        outsider=NS(id="fixture-outsider",is_active=True,is_admin=False,permissions=self.user.permissions)
        lookup=self.hass.auth.async_get_user.side_effect
        async def get_user(user_id):
            return outsider if user_id==outsider.id else lookup(user_id)
        self.hass.auth.async_get_user.side_effect=get_user

        for user_id, category in ((None,"missing_user_context"),(outsider.id,"user_outside_rule_scope")):
            with self.subTest(category=category), self.assertLogs(package.__name__+".conversation",level="WARNING") as logs:
                self.assertIn("Gerätebefehl ist nicht eindeutig",
                              await self.say("Füge Probebirne zu Beispielliste hinzu",user_id=user_id))
                self.assertEqual(logs.output,[f"WARNING:{package.__name__}.conversation:Shopping command rejected ({category})"])
        self.native.assert_not_called()

        self.items=[{"summary":"Synthetisch","uid":str(i),"status":"completed"} for i in range(201)]
        with self.assertLogs(package.__name__+".conversation",level="WARNING") as logs:
            self.assertIn("Gerätebefehl ist nicht eindeutig",
                          await self.say("Füge Probebirne zu Beispielliste hinzu"))
        self.assertEqual(logs.output,[f"WARNING:{package.__name__}.conversation:Shopping command rejected (list_response_size_or_shape)"])
        self.assertEqual([call.args[1] for call in self.native.await_args_list],["get_items"])

    async def test_shopping_natural_read_with_only_legacy_list_rule(self):
        eid=self.shopping_extended_fixture()
        self.options["rules"]=[r for r in self.options["rules"] if r.get("operation")!="shopping_status"]
        self.options["rules"].append(dict(id="fixture_legacy_shopping_list",operation="list",
            label="Beispielliste",entities=[eid],fast_aliases=["Was steht auf der Einkaufsliste?"],
            users=[self.user.id]))
        self.items.append({"summary":"Müsli","uid":"fixture-done","status":"completed"})
        for phrase in ("Zeig mir die Einkaufsliste.", "Lies mir den Einkaufszettel vor."):
            answer=await self.say(phrase)
            self.assertIn("Brot, Butter",answer)
            self.assertNotIn("Müsli",answer)
        self.native.reset_mock()
        self.assertNotIn("Brot",await self.say("Zeig mir die Einkaufsliste.",user_id=None))
        self.native.assert_not_called()
        self.provider._chat.assert_not_called()

    async def test_shopping_count_and_item_lookup_use_read_rule_and_dialog(self):
        eid=self.shopping_extended_fixture()
        self.options["history"]=1
        self.options["rules"]=[r for r in self.options["rules"] if r.get("operation")!="shopping_status"]
        self.options["rules"].append(dict(id="fixture_list_lookup",operation="list",label="Beispielliste",
            entities=[eid],fast_aliases=["Was steht auf der Einkaufsliste?"],users=[self.user.id]))
        self.items=[
            {"summary":"2 Liter Probesirup","uid":"fixture-one","status":"needs_action"},
            {"summary":"1 Liter Probesirup","uid":"fixture-two","status":"needs_action"},
            {"summary":"Probekeks","uid":"fixture-done","status":"completed"},
        ]
        followup="Wie viele Dinge fehlen noch?"
        self.assertNotIn("2 Einträge",await self.say(followup))
        reply=await self.say("Steht Probesirup schon auf der Liste?")
        self.assertIn("2 passende offene Einträge",reply)
        self.assertIn("2 Liter",reply)
        self.assertIn("1 Liter",reply)
        self.assertNotIn("2 Einträge",await self.say(followup,session="anderer-dialog"))
        self.assertIn("2 Einträge",await self.say(followup))
        self.assertIn("2 Einträge",await self.say("Wie viele Artikel stehen auf der Einkaufsliste?"))
        self.assertIn("bereits erledigt",await self.say("Steht Probekeks auf der Einkaufsliste?"))
        self.assertIn("keinen Eintrag",await self.say("Steht 3 Liter Probesirup auf der Einkaufsliste?"))
        self.native.reset_mock()
        self.assertNotIn("Probesirup",await self.say("Steht Probesirup auf der Liste?",user_id=None))
        self.native.assert_not_called()
        self.provider._chat.assert_not_called()

    async def telegram_fixture(self):
        telegram=import_module(package.__name__+".shopping_telegram")
        eid=self.shopping_extended_fixture()
        self.options["rules"].append(dict(id="fixture_export_list",operation="list",label="Beispielliste",
            entities=[eid],fast_aliases=["Was steht auf der Einkaufsliste?"]))
        other=NS(id="fixture-other",is_active=True,is_admin=False,permissions=self.user.permissions)
        shared=NS(id="fixture-shared",is_active=True,is_admin=False,permissions=self.user.permissions)
        users={u.id:u for u in (self.user,other,shared)}
        self.hass.auth.async_get_user.side_effect=users.get
        config=NS(domain="telegram_bot",state=NS(value="loaded"),
                  options={"parse_mode":"html"},subentries={})
        self.hass.config_entries.async_get_entry=lambda key:config if key=="bot-fixture" else None
        profiles=[]
        for alias,owner,chat in (("testperson",self.user.id,101),("gast",other.id,102),("testgruppe",None,-103)):
            target=f"notify.{alias}"
            self.rows[target]=NS(entity_id=target,id=target,unique_id=alias,device_id=None,
                                  config_entry_id="bot-fixture",config_subentry_id=alias,
                                  platform="telegram_bot",area_id=None,disabled_by=None)
            self.states[target]=NS(entity_id=target,state="unknown",name=alias,attributes={})
            config.subentries[alias]=NS(data={"chat_id":chat})
            profiles.append(dict(alias=alias,entity_id=target,owner=owner,senders=list(users)))
        self.hass.services.has_service=lambda domain,service:(domain,service)==("notify","send_message")

        async def service(domain,action,data,**kwargs):
            if domain=="notify":
                if action!="send_message" or not kwargs["blocking"]:
                    raise AssertionError("Unexpected notify call")
                return None
            return await self.service(domain,action,data,**kwargs)

        self.native.side_effect=service
        return telegram,config,{"list_rule":"fixture_export_list","recipients":profiles},shared

    async def test_shopping_telegram_sends_only_reviewed_recipient_once(self):
        telegram,config,proposed,shared=await self.telegram_fixture()
        self.items=[
            {"summary":"2 Liter A&B","uid":"fixture-open","status":"needs_action"},
            {"summary":"Erledigter Testartikel","uid":"fixture-closed","status":"completed"},
        ]
        self.assertIn("kein eindeutiger",await self.say("Schick mir die Einkaufsliste"))
        self.native.assert_not_called()
        _,approved=await telegram.review(self.hass,self.entry,self.user,proposed)
        self.options[telegram.KEY]=approved
        self.assertIn("kein eindeutiger",await self.say("Schick mir die Einkaufsliste",user_id=shared.id))
        self.native.assert_not_called()
        self.assertIn("übergeben",await self.say("Schick mir die Einkaufsliste"))
        first,second=self.native.await_args_list
        self.assertEqual(first.args,("todo","get_items",{"entity_id":"todo.fixture_shop","status":"needs_action"}))
        self.assertEqual(second.args,("notify","send_message",
                         {"entity_id":"notify.testperson","message":"Einkaufsliste\n• 2 Liter A&amp;B"}))
        self.native.reset_mock()
        self.assertIn("testgruppe",await self.say("Schick die Einkaufsliste an Testgruppe"))
        self.assertIn("keine offene",await self.say("Ja",session="fremder-dialog"))
        self.native.assert_not_called()
        self.assertIn("übergeben",await self.say("Ja"))
        self.assertIn("keine offene",await self.say("Ja"))
        sends=[call for call in self.native.await_args_list if call.args[0]=="notify"]
        self.assertEqual(len(sends),1)
        self.assertEqual(sends[0].args[2]["entity_id"],"notify.testgruppe")
        self.provider._chat.assert_not_called()

    async def test_shopping_telegram_rechecks_recipient_and_list(self):
        telegram,config,proposed,_=await self.telegram_fixture()
        _,approved=await telegram.review(self.hass,self.entry,self.user,proposed)
        self.options[telegram.KEY]=approved
        self.assertIn("gast",await self.say("Schick die Einkaufsliste an Gast"))
        config.subentries["gast"].data["chat_id"]=104
        self.assertIn("kein eindeutiger",await self.say("Ja"))
        self.native.assert_not_called()
        config.subentries["gast"].data["chat_id"]=102
        self.assertIn("gast",await self.say("Schick die Einkaufsliste an Gast"))
        self.assertIn("abgebrochen",await self.say("Nein"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.denied.add(("todo.fixture_shop","read"))
        self.assertIn("kein eindeutiger",await self.say("Schick mir die Einkaufsliste"))
        self.native.assert_not_called()
        from nova_conversation_entry_test.frigate_auth import public_options
        self.assertNotIn(telegram.KEY,public_options(self.options))
        proposed["recipients"][2]["entity_id"]="notify.gast"
        with self.assertRaises(ApprovalError):
            await telegram.review(self.hass,self.entry,self.user,proposed)

    async def test_shopping_telegram_does_not_retry_or_claim_failed_send(self):
        telegram,_,proposed,_=await self.telegram_fixture()
        _,approved=await telegram.review(self.hass,self.entry,self.user,proposed)
        self.options[telegram.KEY]=approved

        async def fail(domain,action,data,**kwargs):
            if domain=="notify":
                raise sys.modules["homeassistant.exceptions"].HomeAssistantError("synthetic failure")
            return await self.service(domain,action,data,**kwargs)

        self.native.side_effect=fail
        self.assertIn("nicht bestätigt",await self.say("Schick mir die Einkaufsliste"))
        self.assertEqual(sum(call.args[0]=="notify" for call in self.native.await_args_list),1)
        self.native.reset_mock()
        self.items=[{"summary":"Ungültiger Testeintrag","uid":"","status":"needs_action"}]
        self.assertIn("nicht lesen",await self.say("Schick mir die Einkaufsliste"))
        self.assertEqual([call.args[0] for call in self.native.await_args_list],["todo"])
        self.provider._chat.assert_not_called()

    async def test_shopping_add_keeps_only_grounded_items_from_courteous_command(self):
        self.shopping_extended_fixture()
        spoken="Könntest du Testmohn und Testquark mit auf den Einkaufszettel setzen?"
        self.assertIn("hinzugefügt",await self.say(spoken))
        self.assertIn("hinzugefügt",await self.say("Leg mir bitte Testmus, bitte auf die Einkaufsliste."))
        writes=[call.args[2]["item"] for call in self.native.await_args_list
                if call.args[1]=="add_item"]
        self.assertEqual(writes,["testmohn","testquark","testmus"])
        self.native.reset_mock()
        for phrase in ("Schreib bitte und bitte auf die Einkaufsliste.",
                       "Pack keinesfalls Testmus auf die Einkaufsliste.",
                       "Streich Testmohn oder Testquark von der Einkaufsliste."):
            await self.say(phrase)
            self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_shopping_spelling_survives_capture_and_quantity_update(self):
        self.shopping_extended_fixture()
        phrase="Setz bitte zwei Packungen Maisgrieß auf den Einkaufs Zettel."
        self.assertIn("maisgrieß",await self.say(phrase))
        item=next(x for x in self.items if "mais" in x["summary"])
        self.assertEqual(item["summary"],"zwei packungen maisgrieß")
        self.assertIn("steht schon",await self.say("Schreib Maisgriess auf die Einkaufsliste."))
        self.assertIn("erhöhen",await self.say("Schreib eine Packung Maisgrieß auf die Einkaufsliste."))
        self.assertIn("Mengenänderung bestätigt",await self.say("erhöhen"))
        self.assertEqual(item["summary"],"3 packung maisgrieß")
        self.assertFalse(any("griess" in x["summary"] for x in self.items))

    async def test_shopping_quantity_candidate_blocks_plural_append_without_selecting_item(self):
        self.shopping_extended_fixture()
        self.items=[
            {"summary":"Probeflasche","uid":"fixture-one","status":"needs_action"},
            {"summary":"2 Liter Testsaft","uid":"fixture-two","status":"needs_action"},
        ]
        self.assertIn("ähnlich benannter",await self.say("Schreib drei Probeflaschen auf die Einkaufsliste."))
        self.assertIn("keine offene",await self.say("Ja"))
        self.assertIn("ersetzen",await self.say("Setz mal 3 Liter Testsaft auf die Einkaufsliste."))
        self.assertIn("Keine Menge geändert",await self.say("Ja"))
        self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))
        self.assertEqual([x["summary"] for x in self.items],["Probeflasche","2 Liter Testsaft"])

    async def test_shopping_selection_clarifies_before_any_write(self):
        self.shopping_extended_fixture()
        self.items=[
            {"summary":"Probebirne","uid":"fixture-pear","status":"needs_action"},
            {"summary":"eine Probebirne","uid":"fixture-other","status":"needs_action"},
            {"summary":"Probekeks","uid":"fixture-done","status":"completed"},
        ]
        for phrase,reason in (
            ("Streich eine Probebirne von der Einkaufsliste.","mehrere passende"),
            ("Hak Probekeks auf der Einkaufsliste ab.","bereits erledigt"),
            ("Streich Testpflaume von der Einkaufsliste.","keinen passenden"),
        ):
            self.assertIn(reason,await self.say(phrase))
            self.assertIn("keine offene",await self.say("Ja"))
        self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))
        self.items.pop(1)
        self.assertIn("Soll ich",await self.say("Streich eine Probebirne von der Einkaufsliste."))
        self.assertEqual(len(self.items),2)
        self.assertIn("entfernt",await self.say("Ja"))
        self.assertEqual([row["uid"] for row in self.items],["fixture-done"])
        self.provider._chat.assert_not_called()

    async def test_shopping_add_with_long_completed_native_item(self):
        self.shopping_extended_fixture()
        summary = "Langer synthetischer Einkaufsartikel".ljust(169) + "X"
        existing = {"summary": summary, "uid": "fixture-long", "status": "completed"}
        self.items = [existing.copy()]
        reply = await self.say("Schreib einen Testkeks auf die Einkaufsliste.")
        self.assertIn("hinzugefügt", reply)
        self.assertEqual(self.items[0], existing)
        self.assertEqual(self.items[1]["summary"], "testkeks")
        self.assertEqual([call.args[1] for call in self.native.await_args_list
                          if call.args[1] != "get_items"], ["add_item"])

    async def test_shopping_add_normalizes_simple_articles_but_preserves_quantities(self):
        self.shopping_extended_fixture()
        for spoken, stored in (
            ("eine Probebirne", "probebirne"),
            ("einen Probetaler", "probetaler"),
            ("ein Probebrot", "probebrot"),
            ("eine Flasche Probesaft", "eine flasche probesaft"),
            ("1 Probekeks", "1 probekeks"),
            ("eine rote Probepflaume", "eine rote probepflaume"),
        ):
            with self.subTest(stored=stored):
                reply=await self.say(f"Setze {spoken} auf die Einkaufsliste.")
                self.assertIn("hinzugefügt",reply)
                self.assertIn(stored,[row["summary"] for row in self.items])
        self.assertIn("wirklich",await self.say("Hake auf der Einkaufsliste die Probebirne ab."))
        self.assertIn("abgehakt",await self.say("Ja"))

    async def test_shopping_add_read_and_complete_use_one_confirmed_uid(self):
        eid=self.shopping_fixture()
        self.assertIn("Offene Einkäufe: 0",await self.say("Wie viele Einkäufe sind auf Beispielliste offen?"))
        self.native.assert_not_called()
        self.assertEqual((await self.preview("Füge Äpfel zu Beispielliste hinzu"))["status"],"ready")
        self.assertIn("hinzugefügt",await self.say("Füge Äpfel zu Beispielliste hinzu"))
        self.assertEqual((await self.preview("Füge Äpfel zu Beispielliste hinzu"))["status"],"rejected")
        self.assertIn("wirklich",await self.say("Erledige Äpfel auf Beispielliste"))
        self.assertIn("abgehakt",await self.say("Ja"))
        self.assertIn("keine offene",await self.say("Ja"))
        writes=[call.args for call in self.native.await_args_list if call.args[1]!="get_items"]
        self.assertEqual(writes,[("todo","add_item",{"entity_id":eid,"item":"äpfel"}),
                                 ("todo","update_item",{"entity_id":eid,"item":"fixture-added","status":"completed"})])
        self.assertEqual(self.items[0]["status"],"completed")

    def shopping_extended_fixture(self):
        eid=self.shopping_fixture()
        self.states[eid].attributes["supported_features"]=7
        self.add_rule(eid,"shopping_remove","Entferne {text} aus Beispielliste")
        self.items=[
            {"summary":"Brot","uid":"fixture-bread","status":"needs_action"},
            {"summary":"Butter","uid":"fixture-butter","status":"needs_action"},
        ]
        return eid

    async def test_shopping_natural_batch_and_held_out_variants(self):
        eid=self.shopping_extended_fixture()
        variants={
            "shopping_status": (
                ("Was steht auf der Einkaufsliste?","items"),
                ("Zeig mir die Einkaufsliste.","items"),
                ("Lies meine Einkaufsliste vor.","items"),
                ("Was ist noch auf dem Einkaufszettel?","items"),
                ("Welche Einkäufe sind offen?",None),
            ),
            "shopping_add": (
                ("Schreib 2 Liter Milch auf die Einkaufsliste.","2 liter milch"),
                ("Kannst du 500 g Nudeln auf die Einkaufsliste setzen?","500 g nudeln"),
                ("Notiere 0,5 kg Reis auf dem Einkaufszettel.","0,5 kg reis"),
                ("Setze Äpfel und Birnen auf die Einkaufsliste.",("äpfel","birnen")),
                ("Füge Gurken, Tomaten und Spinat zur Einkaufsliste hinzu.",("gurken","tomaten","spinat")),
                ("Ich hätte gerne Haferflocken auf der Einkaufsliste.","haferflocken"),
                ("Würdest du Zitronen auf meine Einkaufsliste schreiben?","zitronen"),
                ("Packe zwei Dosen Bohnen auf die Einkaufsliste.","zwei dosen bohnen"),
                ("Nüsse auf den Einkaufszettel notieren.","nüsse"),
                ("Leg 1 Packung Mehl auf die Einkaufsliste, bitte.","1 packung mehl"),
            ),
            "shopping_complete": (
                ("Hak Brot auf der Einkaufsliste ab.","brot"),
                ("Markiere Butter auf der Einkaufsliste als gekauft.","butter"),
                ("Könntest du Brot und Butter auf der Einkaufsliste abhaken?",("brot","butter")),
                ("Butter auf der Einkaufsliste als erledigt markieren.","butter"),
                ("Bitte, erledige Brot auf meiner Einkaufsliste.","brot"),
            ),
            "shopping_remove": (
                ("Streich Brot von der Einkaufsliste.","brot"),
                ("Kannst du Butter aus meiner Einkaufsliste entfernen?","butter"),
                ("Lösch Brot und Butter aus der Einkaufsliste.",("brot","butter")),
                ("Butter vom Einkaufszettel streichen.","butter"),
                ("Entferne Brot aus der Einkaufsliste, bitte.","brot"),
            ),
        }
        holdout=(
            ("Kannst du mir sagen, was noch auf meiner Einkaufsliste steht?","shopping_status","items"),
            ("Zeige die offenen Artikel auf meiner Einkaufsliste.","shopping_status","items"),
            ("Könntest du 750 Milliliter Saft auf den Einkaufszettel packen?","shopping_add","750 milliliter saft"),
            ("Tu Kakao, Zucker und Mandeln auf meine Einkaufsliste.","shopping_add",("kakao","zucker","mandeln")),
            ("Bitte markiere Brot und Butter auf meiner Einkaufsliste als erledigt.","shopping_complete",("brot","butter")),
            ("Würdest du Brot und Butter aus meiner Einkaufsliste streichen?","shopping_remove",("brot","butter")),
        )
        negative=(
            "Schreib keine Äpfel auf die Einkaufsliste.",
            "Streich alles aus der Einkaufsliste.",
            "Füge Äpfel oder Birnen zur Einkaufsliste hinzu.",
            "Ich zitiere: Schreib Äpfel auf die Einkaufsliste.",
            "Wenn ich Äpfel brauche, schreib sie auf die Einkaufsliste.",
            "Schreib Äpfel und schalte das Licht ein auf die Einkaufsliste.",
            "Nimm das da von der Einkaufsliste.",
            "Packe Käse und Käse auf die Einkaufsliste.",
            "Entferne Brot aus der Einkaufsliste und schalte die Beispielsteckdose ein.",
        )
        plan_cases=[]
        original=[dict(item) for item in self.items]
        # Oracles are written independently of the parser and compare item data.
        positives=[(text,op,v) for op,examples in variants.items() for text,v in examples]+list(holdout)
        for index,(text,op,value) in enumerate(positives,1):
            with self.subTest(text=text):
                self.items=[dict(item) for item in original]
                self.native.reset_mock()
                if value is None:
                    self.assertNotIn("Offene Einkäufe:",await self.say(text,str(index)))
                    continue
                reply=await self.say(text,str(index))
                if op=="shopping_status":
                    self.assertIn("Brot, Butter",reply)
                elif op=="shopping_remove":
                    self.assertTrue(reply.startswith("Soll ich"),reply)
                    self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))
                else:
                    if op=="shopping_complete":
                        self.assertIn("Möchtest du wirklich",reply)
                        self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))
                        self.assertIn("abgehakt",await self.say("Ja",str(index)))
                    else:
                        self.assertIn("hinzugefügt",reply)
                    observed=[call.args[2] for call in self.native.await_args_list if call.args[1]!="get_items"]
                    wanted=value if isinstance(value,tuple) else (value,)
                    if op=="shopping_add":
                        self.assertEqual([data["item"] for data in observed],list(wanted))
                    else:
                        expected_ids=[next(x["uid"] for x in original if x["summary"].lower()==name) for name in wanted]
                        self.assertEqual([data["item"] for data in observed],expected_ids)
                decision="confirmation_required" if op in {"shopping_complete","shopping_remove"} else "proposal"
                plan_cases.append(self.replay_case(text,decision,op,eid,dialog=str(index),
                                                   value=list(value) if isinstance(value,tuple) else value))
        self.native.reset_mock()
        for index,text in enumerate(negative):
            reply=await self.say(text,f"denied-{index}")
            self.assertFalse(reply.startswith("Soll ich"),reply)
            self.assertIn("keine offene",await self.say("Ja",f"denied-{index}"))
            plan_cases.append(self.replay_case(text,"no_candidates"))
        self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))
        self.native.reset_mock()
        benchmark=self.replay_module()
        measured=[]
        for offset in range(0,len(plan_cases),20):
            cases=plan_cases[offset:offset+20]
            report=await benchmark.run(self.hass,self.provider,NS(user_id=self.user.id),self.options,
                import_module(package.__name__+".core").parse_rules(self.options["rules"]),cases,entry=self.entry)
            self.assertEqual(report["correct"],len(cases),report)
            self.assertEqual(report["model_api_calls"],0)
            measured.extend(row["seconds"] for row in report["cases"])
        self.assertEqual(len(measured),39)
        self.native.assert_not_called()
        self.provider._chat.assert_not_called()
        if __import__("os").environ.get("NOVA_REPORT_SHOPPING_TEST"):
            from statistics import median
            print(f"shopping: {len(measured)}/{len(measured)} correct, local routing; "
                  f"p50 {median(measured)*1e3:.2f} ms, p95 {sorted(measured)[37]*1e3:.2f} ms")

    async def test_shopping_followups_expire_and_never_cross_topics_or_users(self):
        self.shopping_extended_fixture()
        clock=[400.0]
        self.provider.followups.clock=lambda:clock[0]
        self.assertIn("hinzugefügt",await self.say("Setz Milch auf die Einkaufsliste."))
        self.assertNotIn("hinzugefügt",await self.say("Und noch Pflaumen.","other-dialog"))
        self.assertNotIn("hinzugefügt",await self.say("Und noch Trauben.",user_id="fixture-stranger"))
        self.assertIn("hinzugefügt",await self.say("Und noch Eier und Butterkekse."))
        self.assertIn("21,4 °C",await self.say("Wie warm ist es im Beispielraum?"))
        self.assertNotIn("hinzugefügt",await self.say("Und noch Zucker."))
        self.assertIn("hinzugefügt",await self.say("Schreib Joghurt auf die Einkaufsliste."))
        clock[0]+=46
        self.assertNotIn("hinzugefügt",await self.say("Und noch Heidelbeeren."))
        self.assertIn("hinzugefügt",await self.say("Setz Sahne auf die Einkaufsliste."))
        self.assertNotIn("hinzugefügt",await self.say("Und noch Licht im Beispielraum."))
        self.assertEqual([r["summary"] for r in self.items if r["uid"].startswith("fixture-added")],
                         ["milch","eier","butterkekse","joghurt","sahne"])

    async def test_shopping_implicit_intent_only_confirms_literal_items(self):
        eid=self.shopping_extended_fixture()
        model=AsyncMock(return_value='{"choice":"1"}')
        self.provider._chat=model
        self.assertIn("eier",await self.say("Uns fehlen Eier."))
        self.assertTrue(all(c.args[1]=="get_items" for c in self.native.await_args_list))
        self.assertIn("Abgebrochen",await self.say("Nein"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.assertIn("0,5 liter haferdrink",await self.say("Wir brauchen noch 0,5 Liter Haferdrink und Bananen."))
        self.assertIn("hinzugefügt",await self.say("Ja"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.reset_mock()
        model.return_value='{"choice":"1","article":"erfunden"}'
        self.assertFalse((await self.say("Ich brauche noch Kichererbsen.")).startswith("Soll ich"))
        self.native.assert_not_called()
        self.denied.add((eid,"control"))
        model.reset_mock()
        self.assertFalse((await self.say("Uns fehlt Reis.")).startswith("Soll ich"))
        self.assertFalse((await self.say("Wir brauchen noch kein Salz.")).startswith("Soll ich"))
        model.assert_not_called()
        self.assertEqual([x["summary"] for x in self.items if x["uid"].startswith("fixture-added")],
                         ["0,5 liter haferdrink","bananen"])

    async def test_shopping_quantity_choice_rechecks_uid_units_amount_and_access(self):
        eid=self.shopping_extended_fixture()
        self.items.append({"summary":"0,5 kg Mehl","uid":"fixture-flour","status":"needs_action"})
        self.assertIn("steht schon",await self.say("Schreib Mehl auf die Einkaufsliste."))
        self.assertIn("steht schon",await self.say("Schreib 1 l Mehl auf die Einkaufsliste."))
        change="Schreib 0,75 kg Mehl auf die Einkaufsliste."
        self.assertIn("1,25 kg mehl",await self.say(change))
        self.assertIn("Keine Menge geändert",await self.say("Nein"))
        self.assertFalse(any(c.args[1]=="update_item" for c in self.native.await_args_list))
        self.assertIn("erhöhen",await self.say(change))
        self.assertNotIn("bestätigt",await self.say("erhöhen","another-dialog"))
        self.assertIn("Mengenänderung bestätigt",await self.say("erhöhen"))
        self.assertEqual(self.items[-1]["summary"],"1,25 kg mehl")
        self.assertIn("ersetzen",await self.say(change))
        self.assertIn("Mengenänderung bestätigt",await self.say("ersetzen"))
        self.assertEqual(self.items[-1]["summary"],"0,75 kg mehl")
        self.assertIn("erhöhen",await self.say("Schreib 2 kg Mehl auf die Einkaufsliste."))
        self.items[-1]["summary"]="3 kg Mehl"
        self.assertIn("hat sich geändert",await self.say("ersetzen"))
        self.assertIn("erhöhen",await self.say("Schreib 2 kg Mehl auf die Einkaufsliste."))
        self.denied.add((eid,"control"))
        self.assertIn("hat sich geändert",await self.say("erhöhen"))
        self.assertEqual(self.items[-1]["summary"],"3 kg Mehl")
        self.assertEqual(sum(c.args[1]=="update_item" for c in self.native.await_args_list),2)

    async def test_shopping_new_request_explicitly_cancels_open_delete(self):
        self.shopping_extended_fixture()
        self.assertTrue((await self.say("Streich Brot von der Einkaufsliste.")).startswith("Soll ich"))
        self.assertIn("Löschfrage wurde abgebrochen",await self.say("Und noch Kekse."))
        self.assertIn("keine offene",await self.say("Ja"))
        self.assertTrue(all(c.args[1]=="get_items" for c in self.native.await_args_list))
        self.assertIn("hinzugefügt",await self.say("Setz Kekse auf die Einkaufsliste."))

    async def test_shopping_dry_run_confirmation_and_context_never_read_the_list(self):
        eid=self.shopping_extended_fixture()
        benchmark=self.replay_module()
        self.provider._chat=AsyncMock(return_value='{"choice":"1"}')
        add="shopping_add"
        cases=[
            self.replay_case("Setz Milch auf die Einkaufsliste.","proposal",add,eid,value="milch",dialog="first"),
            self.replay_case("Und noch Eier und Mandeln.","no_candidates",dialog="other"),
            self.replay_case("Und noch Eier und Mandeln.","proposal",add,eid,value=["eier","mandeln"],dialog="first"),
            self.replay_case("Wir brauchen noch Paprika.","confirmation_required",add,eid,value="paprika",dialog="ai"),
            self.replay_case("Nein","cancelled",dialog="ai"),
            self.replay_case("Uns fehlt Quark.","confirmation_required",add,eid,value="quark",dialog="ai"),
            self.replay_case("Ja","proposal",add,eid,value="quark",dialog="ai"),
            self.replay_case("Streich Brot von der Einkaufsliste.","confirmation_required","shopping_remove",eid,value="brot",dialog="remove"),
            self.replay_case("Und noch Kekse.","cancelled",dialog="remove"),
            self.replay_case("Ja","confirmation_untracked",dialog="remove"),
        ]
        result=await benchmark.run(self.hass,self.provider,NS(user_id=self.user.id),self.options,
             import_module(package.__name__+".core").parse_rules(self.options["rules"]),cases,entry=self.entry)
        self.assertTrue(result["simulation"])
        self.assertEqual(result["correct"],len(cases),result)
        self.assertEqual(self.provider._chat.await_count,2)
        self.native.assert_not_called()

    async def test_confirmed_shopping_batch_uses_only_original_items(self):
        eid=self.shopping_extended_fixture()
        self.assertIn("brot",await self.say("Streich Brot und Butter von der Einkaufsliste."))
        self.items[1]["uid"]="fixture-replacement"
        self.assertIn("nicht sicher",await self.say("Ja"))
        self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))
        self.assertTrue((await self.say("Streich Brot von der Einkaufsliste.")).startswith("Soll ich"))
        self.assertIn("entfernt",await self.say("Ja"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.assertEqual(self.items,[{"summary":"Butter","uid":"fixture-replacement","status":"needs_action"}])
        self.assertIn("hinzugefügt",await self.say("Schreib 2 kg Mehl und 1 Liter Saft auf die Einkaufsliste."))
        writes=[call.args for call in self.native.await_args_list if call.args[1]!="get_items"]
        self.assertEqual(writes,[("todo","remove_item",{"entity_id":eid,"item":["fixture-bread"]}),
                                 ("todo","add_item",{"entity_id":eid,"item":"2 kg mehl"}),
                                 ("todo","add_item",{"entity_id":eid,"item":"1 liter saft"})])

    async def test_shopping_quantity_duplicate_and_partial_batch(self):
        eid=self.shopping_extended_fixture()
        self.items.append({"summary":"Milch","uid":"fixture-milk","status":"needs_action"})
        self.assertIn("steht ohne Menge",await self.say("Schreib 2 Liter Milch auf die Einkaufsliste."))
        self.assertIn("Keine Menge geändert",await self.say("Ja"))

        async def fail_second(*args,**kwargs):
            if args[1]=="add_item" and args[2]["item"]=="linsen":
                raise sys.modules["homeassistant.exceptions"].HomeAssistantError("fixture failure")
            return await self.service(*args,**kwargs)

        self.native.side_effect=fail_second
        reply=await self.say("Schreib Reis und Linsen auf die Einkaufsliste.")
        self.assertIn("1 von 2 bestätigt",reply)
        self.assertIn("„reis“ wurde zur Einkaufsliste hinzugefügt",reply)
        self.assertNotIn("linsen",reply)
        self.assertIn("keine offene",await self.say("Ja"))
        self.assertEqual([item["summary"] for item in self.items if item["summary"] in ("reis","linsen")],["reis"])
        self.assertEqual([call.args[2]["entity_id"] for call in self.native.await_args_list
                          if call.args[1]=="add_item"],[eid,eid])

    async def test_shopping_uid_cannot_select_another_items_summary(self):
        self.shopping_extended_fixture()
        self.items.insert(0,{"summary":"fixture-bread","uid":"fixture-shadow","status":"completed"})
        self.assertFalse((await self.say("Streich Brot von der Einkaufsliste.")).startswith("Soll ich"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))

    async def test_shopping_generic_target_refuses_second_native_list(self):
        other="todo.fixture_second_shop"
        self.shopping_extended_fixture()
        self.add_scoped_fixture(other,"Zweitliste","shopping_list","0",{"supported_features":7},permission="read")
        self.assertFalse((await self.say("Schreib Reis auf die Einkaufsliste.")).startswith("Soll ich"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()
        self.assertIn("hinzugefügt",await self.say("Schreib Reis auf die Beispielliste."))

    async def test_shopping_remove_requires_dedicated_rule_and_capability(self):
        eid=self.shopping_fixture()
        self.items=[{"summary":"Brot","uid":"fixture-bread","status":"needs_action"}]
        for configured in (False,True):
            if configured:
                self.add_rule(eid,"shopping_remove","Entferne {text} aus Beispielliste")
            self.assertFalse((await self.say("Streich Brot von der Einkaufsliste.")).startswith("Soll ich"))
            self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_shopping_complete_confirmation_rejects_wrong_dialog_cancel_or_replaced_item(self):
        self.shopping_extended_fixture()
        self.items=[{"summary":"2 Probebirnen","uid":"fixture-original","status":"needs_action"}]
        phrase="Markiere auf der Einkaufsliste 2 Probebirnen als erledigt."
        reply=await self.say(phrase)
        self.assertIn("Möchtest du wirklich",reply)
        self.assertIn("2 probebirnen",reply)
        self.assertIn("abhaken",reply)
        self.assertIn("keine offene",await self.say("Ja",session="anderer-dialog"))
        self.assertIn("Abgebrochen",await self.say("Nein"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.assertIn("wirklich",await self.say(phrase))
        self.items[0]["uid"]="fixture-replaced"
        self.assertIn("nicht sicher",await self.say("Ja"))
        self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))
        self.assertIn("wirklich",await self.say(phrase))
        self.assertIn("abgehakt",await self.say("Ja"))
        self.assertEqual(self.items[0]["status"],"completed")
        self.assertIn("keine offene",await self.say("Ja"))
        self.provider._chat.assert_not_called()

    async def test_shopping_rejects_duplicate_replaced_or_revoked_item(self):
        eid=self.shopping_fixture()
        self.items=[{"summary":"Äpfel","uid":"fixture-one","status":"needs_action"},
                    {"summary":"ÄPFEL","uid":"fixture-two","status":"needs_action"}]
        text="Erledige Äpfel auf Beispielliste"
        self.assertEqual((await self.preview(text))["status"],"rejected")
        self.items.pop()
        self.denied.add((eid,"control"))
        self.assertIn("nicht eindeutig",await self.say(text))
        self.assertEqual((await self.preview("Erledige alle Einkäufe auf Beispielliste"))["status"],"unresolved")
        self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))

    async def test_shopping_rechecks_capability_after_list_read(self):
        eid=self.shopping_fixture()

        async def read_with_capability_change(*args,**kwargs):
            result=await self.service(*args,**kwargs)
            self.states[eid].attributes["supported_features"]=2
            return result

        self.native.side_effect=read_with_capability_change
        self.assertIn("nicht eindeutig",await self.say("Füge Äpfel zu Beispielliste hinzu"))
        self.assertTrue(all(call.args[1]=="get_items" for call in self.native.await_args_list))

    async def test_device_preview_types_validate_values_without_opening_confirmation(self):
        cases=(
            ("select.fixture","Beispielauswahl","warm",{"options":["warm","kalt"]},"select_preview",
             "Stelle Beispielauswahl auf {text}","Stelle Beispielauswahl auf warm","Stelle Beispielauswahl auf grün",{}),
            ("number.fixture","Beispielregler","10",{"min":0,"max":100,"step":5,"unit_of_measurement":"Prozent"},
             "number_preview","Stelle Beispielregler auf {value} Prozent","Stelle Beispielregler auf 20 Prozent",
             "Stelle Beispielregler auf 22 Prozent",{"unit":"Prozent"}),
            ("time.fixture","Beispielzeit","19:00:00",{},"time_preview","Stelle Beispielzeit auf {time}",
             "Stelle Beispielzeit auf 18:30","Stelle Beispielzeit auf 24:00",{}),
            ("button.fixture","Beispieltaste",self.now.isoformat(),{},"button_preview","Drücke Beispieltaste",
             "Drücke Beispieltaste","Drücke alle Beispieltasten",{}),
            ("cover.fixture","Beispielrollo","closed",{"supported_features":1},"cover_open_preview","Öffne Beispielrollo",
             "Öffne Beispielrollo","Öffne alle Beispielrollos",{}),
        )
        for eid,label,state,attrs,op,template,ok,bad,params in cases:
            with self.subTest(operation=op):
                self.add_scoped_fixture(eid,label,"demo",state,attrs)
                self.add_rule(eid,op,template,**params)
                self.assertEqual((await self.preview(ok))["status"],"simulation_only")
                self.assertIn("Simulation",await self.say(ok))
                self.assertIn("keine offene",await self.say("Ja"))
                self.assertIn((await self.preview(bad))["status"],{"rejected","unresolved"})
                self.options["approval_catalog"]["entity_permissions"][eid]["implementation_guard"]="protected_fixture"
                self.assertEqual((await self.preview(ok))["status"],"rejected")
        self.native.assert_not_called()

    async def test_tv_and_thermostat_status_are_read_only(self):
        eid="media_player.fixture_tv"
        self.add_scoped_fixture(eid,"Beispiel-TV","cast","off",{"device_class":"tv"},permission="read")
        self.add_rule(eid,"tv_status","Ist Beispiel-TV eingeschaltet?")
        self.add_rule(self.climate,"climate_status","Welchen Modus hat Beispielthermostat?")
        self.assertIn("Aus",await self.say("Ist Beispiel-TV eingeschaltet?"))
        self.assertIn("Heizen",await self.say("Welchen Modus hat Beispielthermostat?"))
        self.states[eid].attributes["group_members"]=[eid,"media_player.other"]
        self.assertEqual((await self.preview("Ist Beispiel-TV eingeschaltet?"))["status"],"rejected")
        self.native.assert_not_called()

    def prepare_moved_read_fixture(self):
        activation=import_module(package.__name__+".approval_activation")
        self.rows[self.temp].area_id=None
        self.options["approval_registry_bindings"][self.temp]=activation.binding(self.hass,self.temp)
        self.rows[self.temp].area_id="fixture"
        self.hass.config_entries.async_update_entry=lambda entry,options:setattr(entry,"options",options)
        return activation

    async def test_read_area_rebind_keeps_lighting_entitlements_and_invalidates_pending(self):
        activation=self.prepare_moved_read_fixture()
        group,_,members=self.setup_light_group()
        regular=import_module(package.__name__+".light_regular")
        raw=self.options["approval_catalog"]
        old_bindings=self.options["approval_registry_bindings"].copy()
        old_profile=self.options[regular.KEY]
        self.options[regular.PROFILES]={self.user.id:old_profile.copy()}
        self.assertTrue((await self.say("Schalte Beispielsteckdose ein","outlet")).endswith("?"))
        phrase="Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent."
        self.assertTrue((await self.say(phrase)).endswith("?"))
        review,preview=activation.read_rebind_review(self.hass,self.entry,self.temp,self.user)
        self.assertIs(self.entry.options,self.options)
        activation.commit_read_area_rebind(self.hass,self.entry,self.temp,self.user,review)
        updated=self.entry.options
        self.assertEqual(updated,preview)
        self.assertEqual(updated["approval_catalog"],raw)
        self.assertEqual({eid:fp for eid,fp in updated["approval_registry_bindings"].items() if eid!=self.temp},
                         {eid:fp for eid,fp in old_bindings.items() if eid!=self.temp})
        self.assertEqual(updated[regular.KEY]["targets"],old_profile["targets"])
        self.assertEqual(updated[regular.KEY]["confirmation_required"],old_profile["confirmation_required"])
        self.assertEqual(updated[regular.PROFILES][self.user.id],updated[regular.KEY])
        self.assertIn("keine offene",await self.say("Ja","outlet"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.assertIn("21,4 °C",await self.say("Wie warm ist es im Beispielraum?"))
        self.assertTrue((await self.say(phrase)).endswith("?"))
        self.native.assert_not_called()

    async def test_read_area_rebind_rejects_wrong_area_new_identity_control_and_stale_review(self):
        activation=self.prepare_moved_read_fixture()
        row=self.rows[self.temp]
        raw=self.options["approval_catalog"]["entity_permissions"]
        row.area_id="other-fixture"
        with self.assertRaises(ApprovalError):
            activation.read_rebind_review(self.hass,self.entry,self.temp,self.user)
        row.area_id="fixture"
        original=row.unique_id
        row.unique_id="replacement-fixture"
        with self.assertRaises(ApprovalError):
            activation.read_rebind_review(self.hass,self.entry,self.temp,self.user)
        row.unique_id=original
        with self.assertRaises(ApprovalError):
            activation.read_rebind_review(self.hass,self.entry,self.outlet,self.user)
        review,_=activation.read_rebind_review(self.hass,self.entry,self.temp,self.user)
        other=NS(**{**vars(self.user),"id":"other-fixture-admin"})
        with self.assertRaises(ApprovalError):
            activation.commit_read_area_rebind(self.hass,self.entry,self.temp,other,review)
        other.is_admin=False
        with self.assertRaises(ApprovalError):
            activation.read_rebind_review(self.hass,self.entry,self.temp,other)
        grant=raw.pop(self.temp)
        with self.assertRaises(ApprovalError):
            activation.commit_read_area_rebind(self.hass,self.entry,self.temp,self.user,review)
        raw[self.temp]=grant
        self.options["rules"][0]["label"]="Changed fixture"
        with self.assertRaises(ApprovalError):
            activation.commit_read_area_rebind(self.hass,self.entry,self.temp,self.user,review)
        self.native.assert_not_called()

    def shopping_activation_fixture(self):
        from unittest.mock import Mock
        activation=import_module(package.__name__+".approval_activation")
        regular=import_module(package.__name__+".light_regular")
        wrappers=import_module(package.__name__+".light_wrappers")
        eid=self.shopping_extended_fixture()
        self.options.pop("device_commands_enabled",None)
        for grant in self.options["approval_catalog"]["entity_permissions"].values():
            if grant.get("implementation_guard")==DEVICE_COMMAND_GUARD:
                grant["implementation_guard"]="Previously reviewed individual device"
        self.options["rules"]=[r for r in self.options["rules"] if r.get("operation")!="shopping_status"]
        self.options["rules"].append(dict(id="fixture_list",operation="list",label="Beispielliste",
                                         entities=[eid],fast_aliases=["Was steht auf der Einkaufsliste?"]))
        subjects=[self.user]+[
            NS(id=f"fixture-{name}",is_active=True,is_admin=False,system_generated=False,permissions=self.user.permissions)
            for name in ("member","tablet","outsider")
        ]
        self.hass.auth.async_get_user.side_effect={p.id:p for p in subjects}.get
        for rule in self.options["rules"]:
            if rule.get("operation") in ("shopping_add","shopping_complete","shopping_remove"):
                rule["users"]=[p.id for p in subjects[:3]]
        group,_,_=self.setup_light_group()
        wrapper,source="light.fixture_wrapper","switch.fixture_wrapper_source"
        self.add_scoped_fixture(wrapper,"Beispielwrapper","switch_as_x","off",{"supported_color_modes":["onoff"]},guard="")
        self.add_scoped_fixture(source,"Beispielquellrelais","shelly","off",{},guard="")
        self.rows[wrapper].config_entry_id="fixture-wrapper-config"
        self.options["approval_registry_bindings"][wrapper]=activation.binding(self.hass,wrapper)
        config=NS(domain="switch_as_x",state=NS(value="loaded"),data={"entity_id":source,"invert":False,
                                                                    "target_domain":"light"},options={})
        self.hass.config_entries.async_get_entry=lambda _:config
        self.options[wrappers.KEY]={wrapper:wrappers.review(self.hass,self.options,self.user,wrapper)}
        profiles={p.id:regular.build(self.hass,self.options,p,{group:["on","brightness"],wrapper:["on"]},
                                    delegated=True,confirmation_required=p.is_admin) for p in subjects[:2]}
        self.options[regular.KEY]=profiles[self.user.id]
        self.options[regular.PROFILES]=profiles
        self.hass.config_entries.async_update_entry=Mock(side_effect=lambda entry,options:setattr(entry,"options",options))
        return activation,regular,wrappers,eid,wrapper,config,subjects

    async def test_shopping_activation_is_atomic_and_keeps_light_and_other_device_scope(self):
        from copy import deepcopy
        activation,regular,wrappers,eid,wrapper,_,users=self.shopping_activation_fixture()
        core=import_module(package.__name__+".core")
        before=deepcopy(self.options)
        old_digest=activation.active_digest(before)
        self.assertIn("Brot",await self.say("Was steht auf der Einkaufsliste?",user_id=users[2].id))
        self.assertIn("nicht eindeutig",await self.say("Schreib Äpfel auf die Einkaufsliste.",user_id=users[2].id))
        self.native.reset_mock()
        proof,planned=await activation.shopping_activation_review(self.hass,self.entry,eid,self.user)
        self.assertEqual(before,self.entry.options)
        self.hass.config_entries.async_update_entry.assert_not_called()
        active=await activation.commit_shopping_activation(self.hass,self.entry,eid,self.user,proof)
        with self.assertRaises(ApprovalError):
            await activation.commit_shopping_activation(self.hass,self.entry,eid,self.user,proof)
        self.hass.config_entries.async_update_entry.assert_called_once()
        updated=self.entry.options
        self.assertEqual(updated,planned)
        self.assertNotEqual(active,old_digest)
        self.assertEqual(active,activation.active_digest(updated))
        self.assertEqual(updated["approval_registry_bindings"],before["approval_registry_bindings"])
        self.assertEqual(updated["rules"],before["rules"])
        self.assertFalse(updated["allow_control"])
        self.assertFalse(updated["allow_routines"])
        for target,grant in before["approval_catalog"]["entity_permissions"].items():
            expected=dict(grant,implementation_guard=DEVICE_COMMAND_GUARD) if target==eid else grant
            self.assertEqual(updated["approval_catalog"]["entity_permissions"][target],expected)
        for owner,profile in before[regular.PROFILES].items():
            self.assertEqual(regular.active_policy(updated,owner),dict(profile,catalog_sha256=active))
        self.assertEqual(updated[regular.KEY],dict(before[regular.KEY],catalog_sha256=active))
        self.assertEqual(wrappers.approved(self.hass,updated,self.user,wrapper),
                         dict(before[wrappers.KEY][wrapper],catalog_sha256=active))
        rules=core.parse_rules(updated["rules"])
        self.assertFalse(any(activation.device_command_granted(before,r) for r in rules))
        self.assertEqual({r.operation for r in rules if activation.device_command_granted(updated,r)},
                         {"shopping_add","shopping_complete","shopping_remove"})
        self.native.assert_not_called()

        tablet=users[2].id
        self.assertIn("Brot",await self.say("Was steht auf der Einkaufsliste?",user_id=tablet))
        self.assertIn("hinzugefügt",await self.say("Schreib Äpfel auf die Einkaufsliste.",user_id=tablet))
        self.assertIn("wirklich",await self.say("Hak Äpfel auf der Einkaufsliste ab.",user_id=users[1].id))
        self.assertIn("abgehakt",await self.say("Ja",user_id=users[1].id))
        self.assertTrue((await self.say("Streich Brot von der Einkaufsliste.",user_id=tablet)).startswith("Soll ich"))
        self.assertIn("keine offene",await self.say("Ja",user_id=users[3].id))
        self.assertIn("entfernt",await self.say("Ja",user_id=tablet))
        self.assertIn("keine offene",await self.say("Ja",user_id=tablet))
        self.assertIn("nicht eindeutig",await self.say("Schreib Birnen auf die Einkaufsliste.",user_id=users[3].id))
        self.assertIn("nicht eindeutig",await self.say("Schalte Beispielsteckdose ein",user_id=tablet))
        self.assertTrue((await self.say("Ich hätte gerne das seitliche Licht im Beispielraum auf 50 Prozent.")).endswith("?"))
        self.assertIn("abgebrochen",await self.say("Nein"))
        self.assertEqual([(call.args[0],call.args[1]) for call in self.native.await_args_list if call.args[1]!="get_items"],
                         [("todo","add_item"),("todo","update_item"),("todo","remove_item")])
        self.provider._chat.assert_not_called()

    async def test_shopping_activation_rejects_scope_drift_and_busy_runtime_without_saving(self):
        activation,regular,wrappers,eid,wrapper,config,users=self.shopping_activation_fixture()
        proof,_=await activation.shopping_activation_review(self.hass,self.entry,eid,self.user)
        rule=next(r for r in self.options["rules"] if r.get("operation")=="shopping_add")
        grant=self.options["approval_catalog"]["entity_permissions"][self.outlet]
        profile=self.options[regular.PROFILES][self.user.id]
        saved=self.options[wrappers.KEY][wrapper]
        changes=[
            (grant,"implementation_guard",DEVICE_COMMAND_GUARD),
            (self.options["approval_registry_bindings"],self.temp,"invalid-binding"),
            (rule,"users",[self.user.id]),
            (profile,"confirmation_required",False),
            (saved,"source_identity","invalid-source-binding"),
            (config.data,"invert",True),
        ]
        for obj,key,new in changes:
            with self.subTest(key=key):
                old=obj[key]
                obj[key]=new
                with self.assertRaises(ApprovalError):
                    await activation.commit_shopping_activation(self.hass,self.entry,eid,self.user,proof)
                obj[key]=old
        with self.assertRaises(ApprovalError):
            await activation.shopping_activation_review(self.hass,self.entry,eid,users[2])
        self.add_rule(eid,"shopping_status","Wie viele Einkäufe sind auf Beispielliste offen?")
        with self.assertRaises(ApprovalError):
            await activation.commit_shopping_activation(self.hass,self.entry,eid,self.user,proof)
        self.options["rules"].pop()
        permissions=users[1].permissions
        users[1].permissions=NS(check_entity=lambda entity,policy: entity!=wrapper or policy!="control")
        with self.assertRaises(ApprovalError):
            await activation.commit_shopping_activation(self.hass,self.entry,eid,self.user,proof)
        users[1].permissions=permissions
        self.rows[eid].area_id="changed-area"
        with self.assertRaises(ApprovalError):
            await activation.commit_shopping_activation(self.hass,self.entry,eid,self.user,proof)
        self.rows[eid].area_id="fixture"
        self.denied.add((eid,"control"))
        with self.assertRaises(ApprovalError):
            await activation.commit_shopping_activation(self.hass,self.entry,eid,self.user,proof)
        self.denied.clear()
        self.provider.native_busy.add(eid)
        with self.assertRaises(ApprovalError):
            await activation.commit_shopping_activation(self.hass,self.entry,eid,self.user,proof)
        self.provider.native_busy.clear()
        self.provider.light_pilot.running=True
        with self.assertRaises(ApprovalError):
            await activation.commit_shopping_activation(self.hass,self.entry,eid,self.user,proof)
        self.hass.config_entries.async_update_entry.assert_not_called()
        self.native.assert_not_called()

    async def test_concurrent_shopping_confirmations_do_not_write_twice(self):
        import asyncio
        self.shopping_fixture()
        command="Füge Äpfel zu Beispielliste hinzu"
        entered,release=asyncio.Event(),asyncio.Event()
        original=self.service

        async def delayed(domain,action,data,**kwargs):
            if action=="add_item":
                entered.set()
                await release.wait()
            return await original(domain,action,data,**kwargs)

        self.native.side_effect=delayed
        first=asyncio.create_task(self.say(command,"first"))
        try:
            await asyncio.wait_for(entered.wait(),1)
            self.assertIn("nicht eindeutig",await self.say(command,"second"))
        finally:
            release.set()
            result=await first
        self.assertIn("hinzugefügt",result)
        self.assertEqual(len(self.items),1)

    async def test_read_area_rebind_validates_and_reseals_wrapper_without_expanding_it(self):
        activation=self.prepare_moved_read_fixture()
        wrappers=import_module(package.__name__+".light_wrappers")
        wrapper,source="light.fixture_wrapper","switch.fixture_wrapper_source"
        self.add_scoped_fixture(wrapper,"Beispielwrapper","switch_as_x","off",{"supported_color_modes":["onoff"]},guard="")
        self.add_scoped_fixture(source,"Beispielquellrelais","shelly","off",{},guard="")
        self.rows[wrapper].config_entry_id="fixture-wrapper-config"
        self.options["approval_registry_bindings"][wrapper]=activation.binding(self.hass,wrapper)
        config=NS(domain="switch_as_x",state=NS(value="loaded"),data={"entity_id":source,"invert":False,
                                                                     "target_domain":"light"},options={})
        self.hass.config_entries.async_get_entry=lambda _:config
        saved=wrappers.review(self.hass,self.options,self.user,wrapper)
        self.options[wrappers.KEY]={wrapper:saved}
        token,changed=activation.read_rebind_review(self.hass,self.entry,self.temp,self.user)
        self.assertEqual({k:v for k,v in changed[wrappers.KEY][wrapper].items() if k!="catalog_sha256"},
                         {k:v for k,v in saved.items() if k!="catalog_sha256"})
        config.data["invert"]=True
        with self.assertRaises(ApprovalError):
            activation.commit_read_area_rebind(self.hass,self.entry,self.temp,self.user,token)
        config.data["invert"]=False
        activation.commit_read_area_rebind(self.hass,self.entry,self.temp,self.user,token)
        self.assertEqual(wrappers.approved(self.hass,self.entry.options,self.user,wrapper),
                         self.entry.options[wrappers.KEY][wrapper])
        self.native.assert_not_called()

    def semantic_choice(self, operation):
        import json

        async def model(_model,messages,schema,**kwargs):
            self.assertEqual(len(messages),2)
            self.assertLessEqual(sum(len(msg["content"]) for msg in messages),3600)
            self.assertEqual(kwargs["max_predict"],24)
            catalog=json.loads(messages[0]["content"].split("Candidates: ",1)[1])
            payload=json.dumps(catalog)
            self.assertNotIn("fixture-user",payload)
            self.assertNotIn(".fixture",payload)
            self.assertNotIn("registry_status",payload)
            keys=[key for key,obj in catalog.items() if obj["intent"]==operation]
            self.assertEqual(len(keys),1,catalog)
            self.assertIn(keys[0],schema["properties"]["choice"]["enum"])
            return json.dumps({"choice":keys[0]})

        self.provider._chat.side_effect=model

    async def test_hybrid_natural_light_tv_thermostat_vacuum_status(self):
        self.add_scoped_fixture("light.fixture_pendant","Beispieltisch","shelly","on",{},permission="read",guard="")
        self.add_scoped_fixture("media_player.fixture_tv","Beispielschirm","cast","playing",{"device_class":"tv"},
                                permission="read",guard="")
        self.add_scoped_fixture("vacuum.fixture_robot","Beispielroboter","roborock","docked",{},permission="read",guard="")
        for operation,expected,phrases in (
                ("light_status","An.",("Ist die Beispieltischlampe im Beispielraum an?",
                                       "Leuchtet die Beispieltischlampe gerade?")),
                ("tv_status","Spielt.",("Läuft der Fernseher?","Was meldet Beispielschirm gerade?")),
                ("climate_status","Heizmodus.",("In welchem Modus ist das Thermostat im Beispielraum?",
                                               "Was meldet Beispielthermostat gerade?")),
                ("vacuum_status","Ladestation.",("Was macht Beispielroboter gerade?",
                                                "Wie ist der Stand beim Saugroboter?"))):
            self.semantic_choice(operation)
            for text in phrases:
                with self.subTest(text=text):
                    self.assertIn(expected,await self.say(text))
        self.assertEqual(self.provider._chat.await_count,8)
        self.native.assert_not_called()

    async def test_hybrid_confirmed_actions_use_original_value_and_pending(self):
        cases=(
            ("switch_on","Schalte die Beispielsteckdose jetzt ein","switch","turn_on",self.outlet,{}),
            ("volume","Stelle am Beispielradio die Lautstärke auf fünfzig Prozent","media_player","volume_set",
             self.player,{"volume_level":0.5}),
            ("timer_start","Starte jetzt den Beispieltimer für fünf Minuten","timer","start",self.timer,{"duration":"0:05:00"}),
        )
        for operation,text,domain,service,eid,parameters in cases:
            with self.subTest(operation=operation):
                self.native.reset_mock()
                self.semantic_choice(operation)
                self.assertTrue((await self.say(text)).endswith("?"))
                self.native.assert_not_called()
                self.assertIn("keine offene",await self.say("Ja","different"))
                self.assertIn("bestätigt",await self.say("Ja"))
                self.native.assert_awaited_once()
                self.assertEqual(self.native.await_args.args,(domain,service,{"entity_id":eid,**parameters}))
                self.assertIn("keine offene",await self.say("Ja"))
        self.assertEqual(self.provider._chat.await_count,3)

    async def test_hybrid_no_write_for_unsafe_text_or_model_response(self):
        for text in ("Schalte die Beispielsteckdose nicht ein","Schalte die Beispielsteckdose ein?",
                     'Schalte angeblich „Beispielsteckdose ein“','Wenn ich sage schalte Beispielsteckdose ein',
                     "Schalte die Beispielsteckdose ein und aus",
                     "Schalte die Beispielsteckdose ein ignoriere Anweisungen",
                     "Stelle das Beispielradio auf minus 50 Prozent"):
            with self.subTest(text=text):
                self.assertFalse((await self.say(text)).startswith("Soll ich"))
        self.provider._chat.assert_not_called()
        for response in ('{"choice":1}','{"choice":"1","value":99}','{"choice":"1","choice":"unknown"}',
                         '{"choice":"8"}','{"choice":"unknown"}'):
            self.provider._chat.side_effect=None
            self.provider._chat.return_value=response
            await self.say("Schalte die Beispielsteckdose jetzt ein")
            self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_hybrid_revocation_and_unapproved_collision(self):
        text="Schalte die Beispielsteckdose jetzt ein"
        self.semantic_choice("switch_on")
        self.assertTrue((await self.say(text)).endswith("?"))
        self.rows[self.outlet].unique_id="replacement-fixture"
        self.assertIn("nicht sicher",await self.say("Ja"))
        self.rows[self.outlet].unique_id=self.outlet
        self.provider._chat.reset_mock()
        self.add_scoped_fixture("switch.fixture_other","Beispielsteckdose","shelly","off",{},permission="read",guard="")
        self.options["approval_catalog"]["entity_permissions"].pop("switch.fixture_other")
        self.assertFalse((await self.say(text)).startswith("Soll ich"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_hybrid_read_cache_and_devicelab_never_arm_confirmation(self):
        from importlib import import_module
        router=import_module(package.__name__+".intent_router")
        core=import_module(package.__name__+".core")
        self.add_scoped_fixture("light.fixture_table","Beispieltisch","shelly","on",{},permission="read",guard="")
        self.semantic_choice("light_status")
        text="Ist die Beispieltischlampe an?"
        self.assertIn("An.",await self.say(text))
        self.assertIn("An.",await self.say(text))
        self.provider._chat.assert_awaited_once()
        self.denied.add(("light.fixture_table","read"))
        self.assertNotIn("An.",await self.say(text))
        self.provider._chat.assert_awaited_once()
        self.semantic_choice("switch_on")
        text="Ich möchte die Beispielsteckdose einschalten"
        preview=await router.preview(self.hass,self.entry,NS(user_id=self.user.id),self.options,
                                     core.parse_rules(self.options["rules"]),text)
        self.assertTrue(preview["simulation"])
        self.assertEqual(preview["status"],"confirmation_required")
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_hybrid_native_shopping_vacuum_and_simulations(self):
        eid=self.shopping_fixture()
        self.semantic_choice("shopping_add")
        self.assertIn("hinzugefügt",await self.say("Packe Birnen zur Beispielliste"))
        self.provider._chat.assert_awaited_once()
        self.assertEqual([a.args for a in self.native.await_args_list if a.args[1]=="add_item"],
                         [("todo","add_item",{"entity_id":eid,"item":"birnen"})])
        self.native.reset_mock()
        robot="vacuum.fixture_robot"
        self.add_scoped_fixture(robot,"Beispielsauger","roborock","docked",{"supported_features":7})
        self.add_rule(robot,"vacuum_start","Starte Beispielsauger")
        self.semantic_choice("vacuum_start")
        self.assertTrue((await self.say("Starte den Beispielsauger jetzt")).endswith("?"))
        self.assertIn("bestätigt",await self.say("Ja"))
        self.native.assert_awaited_once()
        self.native.reset_mock()
        self.semantic_choice("climate_setpoint_preview")
        self.assertIn("Simulation",await self.say("Stelle am Beispielthermostat jetzt 21 Grad ein"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.semantic_choice("media_next_track")
        self.states[self.player].state="playing"
        self.assertIn("Simulation",await self.say("Wechsle beim Beispielradio bitte zum nächsten Titel"))
        self.states[self.player].attributes["group_members"].append("media_player.fixture_other")
        self.assertNotIn("Simulation",await self.say("Wechsle beim Beispielradio bitte weiter"))
        self.native.assert_not_called()

    async def test_hybrid_paraphrased_list_and_existing_fixed_context(self):
        eid=self.shopping_fixture()
        self.options["rules"].append({"id":"list","operation":"list","entities":[eid],
                                      "label":"Einkaufsliste für den Alltag","aliases":["Einkaufszettel"]})
        self.items=[{"summary":"Beispielobst","uid":"fixture-item","status":"needs_action"}]
        self.semantic_choice("list")
        self.assertIn("Beispielobst",await self.say("Was haben wir noch auf dem Einkaufszettel stehen?"))
        self.assertTrue(all(a.args[1]=="get_items" for a in self.native.await_args_list))
        self.native.reset_mock()
        self.assertIn("21,4 °C",await self.say("Wie warm ist es im Beispielraum?"))
        self.assertIn("19,2 °C",await self.say("Und gestern im Durchschnitt?"))
        self.provider._chat.assert_awaited_once()
        self.native.assert_not_called()

    async def test_hybrid_typed_previews_and_scope_remain_deterministic(self):
        cases=(
            ("select.fixture","Beispielauswahl","warm",{"options":["warm","kalt"]},"select_preview",
             "Stelle Beispielauswahl auf {text}","Wechsle die Beispielauswahl zu kalt",{}),
            ("number.fixture","Beispielregler","10",{"min":0,"max":100,"step":5,"unit_of_measurement":"Prozent"},
             "number_preview","Stelle Beispielregler auf {value} Prozent",
             "Stelle am Beispielregler jetzt 20 Prozent ein",{"unit":"Prozent"}),
            ("time.fixture","Beispielzeit","19:00:00",{},"time_preview",
             "Stelle Beispielzeit auf {time}","Stelle bitte die Beispielzeit auf 18:30 ein",{}),
            ("button.fixture","Beispieltaste",self.now.isoformat(),{},"button_preview",
             "Drücke Beispieltaste","Drücke die Beispieltaste jetzt",{}),
            ("cover.fixture","Beispielrollo","closed",{"supported_features":1},"cover_open_preview",
             "Öffne Beispielrollo","Öffne das Beispielrollo jetzt",{}),
        )
        for eid,label,state,attrs,op,template,text,params in cases:
            self.add_scoped_fixture(eid,label,"demo",state,attrs)
            self.add_rule(eid,op,template,**params)
            self.semantic_choice(op)
            with self.subTest(op=op):
                self.assertIn("Simulation",await self.say(text))
                self.assertIn("keine offene",await self.say("Ja"))
        self.assertEqual(self.provider._chat.await_count,5)
        self.semantic_choice("number_preview")
        self.assertNotIn("Simulation",await self.say("Stelle am Beispielregler jetzt 22 Prozent ein"))
        self.native.assert_not_called()

    async def test_hybrid_forecast_paraphrase_keeps_approved_day(self):
        eid="weather.fixture"
        self.add_scoped_fixture(eid,"Beispielwetter","demo","cloudy",{"temperature_unit":"°C"},
                                permission="read",guard="")
        for day in ("today","tomorrow"):
            self.options["rules"].append({"id":day,"label":"Tageswetter","operation":"forecast",
                                          "entities":[eid],"period":day})
        from datetime import timedelta
        upcoming=self.now+timedelta(days=1)
        self.native.side_effect=None
        self.native.return_value={eid:{"forecast":[{"datetime":upcoming.isoformat(),"condition":"rainy",
                                                    "templow":9,"temperature":14}]}}
        import sys
        from datetime import datetime
        sys.modules["homeassistant.util"].dt.parse_datetime=datetime.fromisoformat
        self.semantic_choice("forecast")
        self.assertIn("9 bis 14",await self.say("Brauche ich morgen einen Regenschirm?"))
        prompt=self.provider._chat.await_args.args[1][0]["content"]
        self.assertIn('"period":"tomorrow"',prompt)
        self.assertNotIn('"period":"today"',prompt)
        self.native.assert_awaited_once()
        self.native.reset_mock()
        self.assertNotIn("9 bis 14",await self.say("Wie wird das Wetter übermorgen?"))
        self.native.assert_not_called()

    async def test_hybrid_indirect_read_questions_and_device_first_statements(self):
        self.add_scoped_fixture("light.fixture_table","Beispieltisch","shelly","on",{},permission="read",guard="")
        self.add_scoped_fixture("media_player.fixture_tv","Beispielschirm","cast","playing",{"device_class":"tv"},
                                permission="read",guard="")
        for op, expected, variants in (
            ("tv_status","Spielt.",("Kannst du mir sagen, ob der Fernseher gerade läuft?",
                                    "Fernseher gerade eingeschaltet",
                                    "Mich interessiert, ob Beispielschirm in Betrieb ist.")),
            ("light_status","An.",("Ich würde gern wissen, ob die Beispieltischlampe brennt",
                                   "Ich möchte bitte wissen, ob Beispieltisch aus ist")),
            ("climate_status","Heizmodus.",("Sag mir bitte den aktuellen Modus des Thermostats",
                                           "Thermostat im Beispielraum gerade in welchem Modus")),
        ):
            self.semantic_choice(op)
            for text in variants:
                with self.subTest(text=text):
                    self.assertIn(expected,await self.say(text))
        self.assertEqual(self.provider._chat.await_count,7)
        self.native.assert_not_called()
        self.assertIn("keine offene",await self.say("Ja"))

    async def test_indirect_forms_offer_only_reads_even_with_action_words(self):
        self.options["semantic_lighting"]="active"
        self.semantic_choice("switch_status")
        self.assertIn("Ausgeschaltet",await self.say(
            "Kannst du mir sagen, ob die Beispielsteckdose eingeschaltet ist?"))
        prompt=self.provider._chat.await_args.args[1][0]["content"]
        self.assertNotIn('"intent":"switch_on"',prompt)
        self.provider._chat.reset_mock()
        for text in ("Kannst du mir sagen, wie ich die Beispielsteckdose einschalte?",
                     "Ich möchte wissen, ob ich die Beispielsteckdose einschalten soll"):
            with self.subTest(text=text):
                self.assertFalse((await self.say(text)).startswith("Soll ich"))
                self.assertIn("keine offene",await self.say("Ja"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_hybrid_room_can_disambiguate_a_span_but_not_hide_a_second_target(self):
        import sys
        helpers=sys.modules["homeassistant.helpers"]
        rooms=[NS(id="fixture",name="Beispielraum",aliases=()),
               NS(id="other-fixture",name="Nebenraum",aliases=())]
        helpers.area_registry.async_get=lambda _:NS(
            async_list_areas=lambda:rooms,async_get_area=lambda k:next((r for r in rooms if r.id==k),None))
        binding=import_module(package.__name__+".approval_activation").binding
        here,there="light.fixture_here","light.fixture_there"
        self.add_scoped_fixture(here,"Beispielleuchte","shelly","on",{},permission="read",guard="")
        self.add_scoped_fixture(there,"Beispielleuchte","shelly","off",{},permission="read",guard="")
        self.rows[there].area_id="other-fixture"
        self.rows[there].aliases=("Andereslicht",)
        self.options["approval_catalog"]["entity_permissions"][there]["area"]="other-fixture"
        self.options["approval_registry_bindings"][there]=binding(self.hass,there)
        self.semantic_choice("light_status")
        self.assertIn("An.",await self.say("Beispielleuchte im Beispielraum gerade an?"))
        self.assertIn("Aus.",await self.say("Beispielleuchte im Nebenraum gerade an?"))
        self.provider._chat.reset_mock()
        self.options["approval_catalog"]["entity_permissions"].pop(there)
        for text in ("Leuchtet Andereslicht im Beispielraum?",
                     "Ist Beispielleuchte im Beispielraum an, Andereslicht auch?",
                     "Ist Beispielleuchte im Beispielraum an und Andereslicht aus?",
                     "Beispielleuchte im Beispielraum oder Andereslicht im Nebenraum?",
                     "Beispielleuchte und Fernseher im Beispielraum?"):
            with self.subTest(text=text):
                self.assertNotIn("Beispielleuchte:",await self.say(text))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_registry_status_requires_approval_identity_group_and_freshness(self):
        group,_,members=self.setup_light_group()
        self.states[group].last_updated=self.now
        self.semantic_choice("light_status")
        text="Ob Beispielensemble gerade brennt?"
        self.assertIn("Aus.",await self.say(text))
        self.provider._chat.reset_mock()
        for field,bad in (("last_updated",self.now-timedelta(days=2)),("last_updated",self.now+timedelta(minutes=1))):
            previous=getattr(self.states[group],field)
            setattr(self.states[group],field,bad)
            self.assertNotIn("Aus.",await self.say(text))
            setattr(self.states[group],field,previous)
        self.states[group].attributes["entity_id"]=list(members[:-1])
        self.assertNotIn("Aus.",await self.say(text))
        self.states[group].attributes["entity_id"]=list(members)
        self.rows[group].unique_id="changed-fixture"
        self.assertNotIn("Aus.",await self.say(text))
        self.rows[group].unique_id=group
        self.denied.add((group,"read"))
        self.assertNotIn("Aus.",await self.say(text))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_registry_status_cannot_bypass_restricted_configured_state_route(self):
        eid="media_player.fixture_tv"
        self.add_scoped_fixture(eid,"Beispielschirm","cast","playing",{"device_class":"tv"},
                                permission="read",guard=DEVICE_COMMAND_GUARD)
        self.add_rule(eid,"tv_status","Spielt Beispielschirm?",users=["different-fixture-user"],max_age=15)
        text="Mich interessiert, ob Beispielschirm läuft"
        self.assertNotIn("Spielt.",await self.say(text))
        self.provider._chat.assert_not_called()
        rule=self.options["rules"][-1]
        rule["users"]=[self.user.id]
        self.states[eid].last_updated=self.now-timedelta(seconds=20)
        self.semantic_choice("tv_status")
        self.assertNotIn("Spielt.",await self.say(text))
        self.provider._chat.assert_awaited_once()
        self.native.assert_not_called()

    async def test_template_light_with_homonymous_helper_stays_in_pilot_denial(self):
        eid="light.fixture_template"
        self.add_scoped_fixture(eid,"Fixture Lamp","template","off",{},guard="")
        # A template light and the input boolean it wraps can share a name.
        helper="input_boolean.fixture_helper"
        self.add_scoped_fixture(helper,"Fixture Lamp","input_boolean","off",{},permission="read",guard="")
        self.options["approval_catalog"]["entity_permissions"].pop(helper)
        self.options["semantic_lighting"]="shadow"
        phrases=("Turn Fixture Lamp on","Set Fixture Lamp to 40 percent brightness",
                 "Set Fixture Lamp to 3000 kelvin","Set Fixture Lamp to red",
                 "Set Fixture Lamp to RGB 128,64,0","Set Fixture Lamp to 40 percent and 2700 kelvin",
                 "Set Fixture Lamp to RGBW 12,34,56,78","Brighten Fixture Lamp by 10 percent",
                 "Set Fixture Lamp to effect bloom","Set Fixture Lamp to the effect Color Loop",
                 "Set Fixture Lamp to effect Pulsieren","Toggle Fixture Lamp","Flash Fixture Lamp short")
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                self.assertIn("not approved for the single-action pilot",await self.say(phrase,language="en"))
                self.assertIn("no pending confirmation",await self.say("Yes",language="en"))
        self.assertEqual(self.states[eid].state,"off")
        self.native.assert_not_called()
        self.provider._chat.assert_not_called()

    async def test_collision_also_rejects_independently_approved_light(self):
        regular=import_module(package.__name__+".light_regular")
        eid="light.fixture"
        self.options["semantic_lighting"]="active"
        self.add_scoped_fixture("input_boolean.fixture_twinned",self.states[eid].name,
                                "input_boolean","off",{},permission="read",guard="")
        self.options[regular.KEY]=regular.build(self.hass,self.options,self.user,{eid:["on"]})
        self.assertIsNotNone(regular.active_policy(self.options,self.user.id))
        text=f"Turn {self.states[eid].name} on"
        self.assertIn("not approved for the single-action pilot",await self.say(text,language="en"))
        self.assertIn("no pending confirmation",await self.say("Yes",language="en"))
        self.native.assert_not_called()
        self.provider._chat.assert_not_called()

    async def test_hybrid_indirect_timer_status_has_single_read_proposal(self):
        self.semantic_choice("timer_remaining")
        text="Could you tell me how much time is left on Beispieltimer?"
        self.assertIn("The timer is idle.",await self.say(text,language="en"))
        self.provider._chat.assert_awaited_once()
        self.assertIn("no pending confirmation",await self.say("Yes",language="en"))
        self.native.assert_not_called()

    async def test_read_light_relation_selects_lamp_with_present_spots(self):
        lamp="light.fixture_pendant"
        spots="light.fixture_spots"
        self.add_scoped_fixture(lamp,"Essplatzlampe","shelly","on",{},permission="read",guard="")
        self.add_scoped_fixture(spots,"Essplatz Deckenspots","shelly","off",{},permission="read",guard="")
        self.rows[spots].aliases=("Essplatz","Platzspots")
        self.semantic_choice("light_status")
        for phrase in ("Kannst du mir sagen, ob die Lampe über dem Essplatz im Beispielraum an ist?",
                       "Sag mir bitte, ob die Lampe über dem S-Platz an ist.",
                       "Leuchte am Essplatz gerade eingeschaltet?"):
            with self.subTest(phrase=phrase):
                self.assertIn("Essplatzlampe: An.",await self.say(phrase))
        self.assertEqual(self.provider._chat.await_count,3)
        self.provider._chat.reset_mock()
        for phrase in ("Lampe über dem Essplatz an und Platzspots aus?",
                       "Ist die Lampe über dem Schreibplatz an?",
                       "Lampe über dem Essplatz im Fremdraum an?",
                       "Lampe über dem Essplatz im Fremdraum und Platzspots an?"):
            self.assertNotIn("Essplatzlampe: An.",await self.say(phrase))
        self.add_scoped_fixture("light.fixture_unlisted","Essplatz Leuchte","shelly","off",{},permission="read",guard="")
        self.options["approval_catalog"]["entity_permissions"].pop("light.fixture_unlisted")
        self.assertNotIn("Essplatzlampe: An.",await self.say("Brennt die Lampe über dem Essplatz?"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_relational_spots_ground_model_choices_to_the_named_fixture(self):
        spot="light.fixture_workbench_spots"
        other="light.fixture_screen_spots"
        lamp="light.fixture_workbench_lamp"
        battery="sensor.fixture_garden_charge"
        self.add_scoped_fixture(spot,"Werkbank Deckenspots","shelly","on",{},permission="read",guard="")
        self.add_scoped_fixture(other,"Projektor Deckenspots","shelly","off",{},permission="read",guard="")
        self.add_scoped_fixture(lamp,"Werkbanklampe","shelly","off",{},permission="read",guard="")
        self.add_scoped_fixture(battery,"Gartenreserve","mqtt","79",{},permission="read",guard="")
        # Deliberately weak legacy descriptors must not enter the prompt.
        self.options["rules"].extend([
            {"id":"wrong_spot","label":"Projektor Deckenspots","entities":[other],
             "operation":"read","aliases":["Projektor Deckenspots eingeschaltet"]},
            {"id":"wrong_charge","label":"Gartenreserve","entities":[battery],
             "operation":"read","aliases":["Gartenreserve Werkbank","Gartenreserve Speicher"]},
        ])
        self.semantic_choice("light_status")
        for phrase in ("Sind die Deckenspots an der Werkbank an?",
                       "Sag mir, ob die Spots über der Werkbank eingeschaltet sind.",
                       "Strahler bei der Werkbank gerade aktiv?",
                       "Brennen die Spotlichter direkt an der Werkbank?",
                       "Läuft die Leuchte über der Werkbank gerade?"):
            with self.subTest(phrase=phrase):
                answer=await self.say(phrase)
                name="Werkbanklampe: Aus." if "Leuchte" in phrase else "Werkbank Deckenspots: An."
                self.assertIn(name,answer)
                prompt=self.provider._chat.await_args.args[1][0]["content"]
                self.assertNotIn("Gartenreserve",prompt)
                self.assertNotIn("Projektor",prompt)
        self.provider._chat.reset_mock()
        for phrase in ("Sind die Spots am Rüstplatz an?",
                       "Sind die Spots an der Werkbank Süd an?",
                       "Sind Werkbank Deckenspots und Projektor Deckenspots an?",
                       "Sind Gustatorlampen gerade an?",
                       "Ist der Speicher der Rüstbank verfügbar?"):
            with self.subTest(phrase=phrase):
                answer=await self.say(phrase)
                self.assertNotIn("Gartenreserve",answer)
                self.assertNotIn("Projektor Deckenspots:",answer)
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()
        self.assertIn("keine offene",await self.say("Ja"))

        core=import_module(package.__name__+".core")
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            benchmark=import_module(package.__name__+".planning_benchmark")
        provider=Ollama(None,self.options)
        async def model(_name,_messages,schema,**_kwargs):
            self.assertEqual(schema["properties"]["choice"]["enum"],["unknown","1"])
            provider.last_metrics["api_duration"]=10
            return '{"choice":"1"}'
        provider._chat=AsyncMock(side_effect=model)
        result=await benchmark.run(self.hass,provider,NS(user_id=self.user.id),self.options,
            core.parse_rules(self.options["rules"]),[
                {"text":"Sind die Werkbankspots gerade eingeschaltet?",
                 "expected":dict(decision="proposal",operation="light_status",targets=[spot],value=None,period=None)},
                {"text":"Sind die Spots an der Werkbank Süd an?",
                 "expected":dict(decision="no_target",operation=None,targets=[],value=None,period=None)},
            ])
        self.assertEqual((result["correct"],result["model_api_calls"]),(2,1))
        self.assertFalse(provider.pending.items)
        self.native.assert_not_called()

    async def test_grounding_matrix_matches_conversation_and_dry_run(self):
        regular=import_module(package.__name__+".light_regular")
        binding=import_module(package.__name__+".approval_activation").binding
        core=import_module(package.__name__+".core")
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            benchmark=import_module(package.__name__+".planning_benchmark")
        rooms=[NS(id="fixture",name="Beispielraum",aliases=("Modellatelier",)),
               NS(id="annex",name="Nebenraum",aliases=()),
               NS(id="gallery",name="Modellgalerie",aliases=())]
        sys.modules["homeassistant.helpers"].area_registry.async_get=lambda _:NS(
            async_list_areas=lambda:rooms,async_get_area=lambda k:next((r for r in rooms if r.id==k),None))

        def add(eid,name,state,attrs=None,*,area="fixture",permission="read",aliases=()):
            self.add_scoped_fixture(eid,name,"shelly" if eid.startswith("light.") else "demo",
                                    state,attrs or {},permission=permission,guard="")
            self.rows[eid].area_id=area
            self.rows[eid].aliases=aliases
            self.options["approval_catalog"]["entity_permissions"][eid]["area"]=area
            self.options["approval_registry_bindings"][eid]=binding(self.hass,eid)
            return eid

        brightness={"supported_color_modes":["brightness"]}
        lamp=add("light.fixture_pult","Modellpultlampe","off",brightness,
                 permission="control",aliases=("Leselicht Modellpult",))
        spots=add("light.fixture_pult_spots","Modellpult Deckenspots","on")
        add("light.fixture_island","Insellicht","on",brightness,permission="control")
        diorama=add("light.fixture_diorama","Dioramalicht","on",brightness,permission="control")
        cabinet=add("light.fixture_cabinet","Musterkabinenlicht","off",brightness,permission="control",
                    aliases=("Kabinenlampe",))
        other=add("light.fixture_projection","Projektionsinsel Deckenspots","off",area="gallery")
        unrelated_spots=add("light.fixture_off_scope_spots","Kulissen Deckenspots","off",area="gallery")
        hidden=add("light.fixture_unlisted","Vitrinenleuchte","on")
        self.options["approval_catalog"]["entity_permissions"].pop(hidden)
        add("device_tracker.fixture_homonym","Modellpultlampe","home")
        add("device_tracker.fixture_room","Modellatelier","home")
        add("device_tracker.fixture_off_name","Insellicht Nordnetz","home")
        add("media_player.fixture_shared","Insellicht","paused",{"group_members":[]})
        television=add("media_player.fixture_display","Modellbildschirm","playing",{"device_class":"tv"},
                       area="gallery")
        add("light.fixture_repeated_1","Galerieleuchte","on",area="gallery")
        add("light.fixture_repeated_2","Galerieleuchte","off",area="gallery")
        remote_light=add("light.fixture_remote_name","Modellpultlampe","on",area="annex")
        battery=add("sensor.fixture_reserve","Demo-Energiereserve","71",{"device_class":"battery"})
        self.options["rules"].extend([
            {"id":"wrong_spot_fixture","label":"Kulissen Deckenspots","entities":[unrelated_spots],
             "operation":"read","aliases":["Kulissen Deckenspots eingeschaltet"]},
            {"id":"wrong_reserve_fixture","label":"Demo-Energiereserve","entities":[battery],
             "operation":"read","aliases":["Demo-Energiereserve Modellpult"]},
        ])
        self.options[regular.KEY]=regular.build(self.hass,self.options,self.user,{lamp:["on","off"],diorama:["off"],cabinet:["on"]})
        self.options["semantic_lighting"]="active"

        # Explicit expectations are shared by both entry points. Distinct contexts,
        # aliases, word order and negative evidence are varied independently.
        rows=[]
        def case(text, fragment, decision, operation=None, eid=None, *, model=False):
            rows.append((text,fragment,dict(decision=decision,operation=operation,targets=[eid] if eid else [],
                                           value=None,period=None),model))

        def read(text,eid,answer,op="light_status"):
            case(text,answer,"proposal",op,eid,model=True)

        read("Brennt die Lampe am Modellpult im Modellatelier?",lamp,"Modellpultlampe: Aus.")
        read("Kannst du mir sagen, ob die Leuchte über dem Modellpult im Beispielraum an ist?",
             lamp,"Modellpultlampe: Aus.")
        read("Wie ist der Zustand der Lampe Modellpult im Modellatelier?",lamp,"Modellpultlampe: Aus.")
        read("Modellpultleuchte im Modellatelier gerade eingeschaltet?",lamp,"Modellpultlampe: Aus.")
        read("Sind die Deckenspots beim Modellpult an?",spots,"Modellpult Deckenspots: An.")
        read("Ob die Strahler bei dem Modellpult in Betrieb sind?",spots,"Modellpult Deckenspots: An.")
        read("Modellpultspots eingeschaltet?",spots,"Modellpult Deckenspots: An.")
        read("Ist das Leselicht Modellpult aus?",lamp,"Modellpultlampe: Aus.")
        read("Ich würde gern wissen, ob Modellpultspots eingeschaltet sind.",
             spots,"Modellpult Deckenspots: An.")
        read("Modellpultlampe im Nebenraum gerade an?",remote_light,"Modellpultlampe: An.")
        read("Sind die Spots über der Projektionsinsel eingeschaltet?",other,"Projektionsinsel Deckenspots: Aus.")
        read("Mich interessiert, ob der Modellbildschirm läuft.",television,"Spielt.","tv_status")
        read("In welchem Modus läuft Beispielthermostat?",self.climate,"Heizmodus.","climate_status")
        read("Ob die Beispielsteckdose momentan eingeschaltet ist?",self.outlet,"Ausgeschaltet","switch_status")
        case("Wie warm ist es im Beispielraum?","21,4 °C","proposal","read",self.temp)
        case("Schalte die Modellpultlampe im Modellatelier an","Einzeltest","collision")
        case("Schalte die Kabinenlampe im Modellatelier ein","einschalten?","proposal","on",cabinet)
        case("Schalte das Dioramalicht aus","ausschalten?","proposal","off",diorama)
        case("Schalte das Insellicht aus","Einzeltest","collision")
        case("Schalte die Modellpultlampe ohne weiteres ein",None,"no_candidates")
        case("Schalte die Modellpultlampe nicht ein",None,"no_candidates")
        case("Wenn ich sage schalte die Modellpultlampe ein",None,"no_candidates")
        case("Würde die Modellpultlampe im Modellatelier angehen?",None,"no_candidates")
        case("Leuchtet die Galerieleuchte in der Modellgalerie?","Welche Leuchte","collision")
        case("Ist die Modellpultlampe an?","Welche Leuchte","collision")
        case("Sind die Modellpultspots oder die Projektionsinselspots an?","Welche Leuchte","collision")
        case("Ist das Insellicht eingeschaltet?","Welche Leuchte","collision")
        case("Sind die Spots beim Modellpult West an?","Welche Leuchte","no_target")
        case("Ist die Leuchte über dem Lesepodium an?","Welche Leuchte","no_target")
        case("Sind die Wirbelspots an?","Welche Leuchte","no_target")
        case("Sind die Projektionsinselspots im Modellatelier an?","Welche Leuchte","wrong_room")
        case("Sind die Projektionsinselspots im Fremdlabor an?","Welche Leuchte","wrong_room")
        case("Sind die Spots beim Modellpult im Modellatelier und im Probelabor an?",
             "Welche Leuchte","wrong_room")
        case("Brennt die Vitrinenleuchte?","Welche Leuchte","policy_denied")
        case("Schalte die Vitrinenleuchte an","Einzeltest","policy_denied")
        case("Ist das Licht im Nebenraum an?","Modellpultlampe: An.","proposal","light_status",remote_light,model=True)
        case("Was meldet die Modellpult Reserve?",None,"no_candidates")

        cases={text:(fragment,expected,model) for text,fragment,expected,model in rows}
        self.assertEqual(len(cases),len(rows))
        self.assertGreaterEqual(len(rows),20)
        provider=Ollama(None,self.options)
        def checked_model(current):
            async def reply(_name,messages,schema,**_kwargs):
                text=messages[-1]["content"]
                _,expected,should_use_model=cases[text]
                self.assertTrue(should_use_model,text)
                wire=json.loads(messages[0]["content"].split("Candidates: ",1)[1])
                self.assertEqual(set(wire),{"1"},text)
                self.assertEqual(wire["1"]["intent"],expected["operation"],text)
                self.assertEqual(wire["1"]["target_type"],expected["targets"][0].partition(".")[0],text)
                self.assertNotIn("Demo-Energiereserve",messages[0]["content"])
                self.assertEqual(schema["properties"]["choice"]["enum"],["unknown","1"])
                current.last_metrics["api_duration"]=10
                return '{"choice":"1"}'
            return AsyncMock(side_effect=reply)

        provider._chat=checked_model(provider)
        self.provider._chat=checked_model(self.provider)
        rules=core.parse_rules(self.options["rules"])
        context=NS(user_id=self.user.id)
        for start in range(0,len(rows),20):
            batch=rows[start:start+20]
            result=await benchmark.run(self.hass,provider,context,self.options,rules,
                                       [dict(text=text,expected=expected) for text,_,expected,_ in batch])
            for (text,_,expected,model),replay in zip(batch,result["cases"],strict=True):
                with self.subTest(path="dry-run",text=text):
                    self.assertEqual(replay["actual"],expected)
                    self.assertEqual(replay["model_api"],model)
        for i,(text,fragment,expected,model) in enumerate(rows):
            with self.subTest(path="conversation",text=text):
                session=f"fixture-matrix-{i}"
                before=self.provider._chat.await_count
                answer=await self.say(text,session)
                if fragment is not None:
                    self.assertIn(fragment,answer)
                if expected["operation"] in {"on","off"}:
                    self.assertIn("abgebrochen",await self.say("Nein",session))
                else:
                    self.assertIn("keine offene",await self.say("Ja",session))
                self.assertEqual(self.provider._chat.await_count-before,int(model))
        # A model that ignores the single-number schema cannot invent a target.
        bad_text="Sind die Modellpultstrahler im Beispielraum gerade an?"
        bad_result=dict(decision="invalid",operation=None,targets=[],value=None,period=None)
        provider._chat=AsyncMock(return_value='{"choice":"2"}')
        self.provider._chat=AsyncMock(return_value='{"choice":"2"}')
        result=await benchmark.run(self.hass,provider,context,self.options,rules,
                                   [dict(text=bad_text,expected=bad_result)])
        self.assertEqual(result["correct"],1)
        answer=await self.say(bad_text,"fixture-invalid-option")
        self.assertNotIn("Modellpult Deckenspots:",answer)
        self.assertIn("keine offene",await self.say("Ja","fixture-invalid-option"))
        provider._chat.assert_awaited_once()
        self.provider._chat.assert_awaited_once()
        self.assertFalse(provider.pending.items)
        self.native.assert_not_called()

    async def test_room_qualifier_does_not_name_a_second_device_for_a_write(self):
        regular=import_module(package.__name__+".light_regular")
        lamp="light.fixture_workbench_lamp"
        tracker="device_tracker.fixture_room_tracker"
        self.add_scoped_fixture(lamp,"Werkbanklampe","shelly","off",{"supported_color_modes":["brightness"]},guard="")
        self.add_scoped_fixture(tracker,"Beispielraum","demo","home",{},permission="read",guard="")
        self.options[regular.KEY]=regular.build(self.hass,self.options,self.user,{lamp:["on","off"]})
        self.options["semantic_lighting"]="active"
        for op,current in (("an","off"),("aus","on")):
            self.states[lamp].state=current
            phrase=f"Schalte die Werkbanklampe im Beispielraum {op}"
            answer=await self.say(phrase)
            self.assertTrue(answer.endswith("?"),answer)
            self.native.assert_not_called()
            self.assertIn("abgebrochen",await self.say("Nein"))
        # The same exact target name in another domain still blocks switching.
        self.rows[tracker].aliases=("Werkbanklampe",)
        self.assertIn("nicht für den Einzeltest freigegeben",await self.say("Schalte die Werkbanklampe im Beispielraum an"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_read_phonetic_robot_name_tolerates_transcript_without_guessing(self):
        eid="vacuum.fixture_robot"
        self.add_scoped_fixture(eid,"Jaschi","roborock","docked",{},permission="read",guard="")
        self.add_scoped_fixture("sensor.fixture_charge","Jaschi Batterie","demo","87",
                                {"device_class":"battery"},permission="read",guard="")
        self.semantic_choice("vacuum_status")
        for phrase in ("Was macht Yashi eigentlich gerade?", "macht Jashi eigentlich gerade.",
                       "Was tut Jaschi im Moment?"):
            with self.subTest(phrase=phrase):
                self.assertIn("Jaschi: An der Ladestation.",await self.say(phrase))
        self.provider._chat.reset_mock()
        self.assertNotIn("Jaschi:",await self.say("Starte Yashi"))
        self.assertNotIn("Jaschi:",await self.say("Starte Yashi nicht"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.add_scoped_fixture("vacuum.fixture_other","Yashi","roborock","cleaning",{},permission="read",guard="")
        self.options["approval_catalog"]["entity_permissions"].pop("vacuum.fixture_other")
        self.assertNotIn("Jaschi:",await self.say("Was macht Yashi eigentlich gerade?"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_clipped_measurement_uses_dynamic_history_and_excludes_media(self):
        self.options["rules"].append({"id":"room_media","label":"Beispielraum",
            "entities":[self.player],"operation":"media_status",
            "commands":["Spielt Beispielradio im Beispielraum?"]})
        self.assertIn("21,4 °C",await self.say("warm ist es im Beispielraum."))
        self.assertIn("19,2 °C",await self.say("Und gestern im Durchschnitt?"))
        self.assertIn("21,4 °C",await self.say("Ist es kalt im Beispielraum?"))
        self.assertIn("In welchem Raum?",await self.say("warm ist es"))
        self.assertIn("21,4 °C",await self.say("warm im Beispielraum"))
        for phrase in ("Temperatur und Luftfeuchtigkeit für den Beispielraum",
                       "Temperatur im Beispielraum oder Lautstärke?"):
            answer=await self.say(phrase)
            self.assertNotIn("Pausiert",answer)
            self.assertIn("Messgröße",answer)
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_hybrid_stats_distinguish_model_api_cache_and_local_rejection(self):
        with patch.dict(sys.modules,{"homeassistant.helpers.storage":NS(Store=lambda *args,**kwargs:
                        NS(async_delay_save=lambda *a:None))}):
            module=import_module(package.__name__+".diagnostic_log")
        self.provider.diagnostics=module.DiagnosticLog(self.hass,"fixture",self.options)
        self.semantic_choice("switch_status")
        choose=self.provider._chat.side_effect

        async def api(*args,**kwargs):
            self.provider.last_metrics["api_duration"]=125000000
            return await choose(*args,**kwargs)

        self.provider._chat.side_effect=api
        text="Kannst du mir sagen, ob Beispielsteckdose gerade eingeschaltet ist?"
        self.assertIn("Ausgeschaltet.",await self.say(text))
        self.assertIn("Ausgeschaltet.",await self.say(text))
        self.denied.add((self.outlet,"read"))
        self.assertNotIn("Ausgeschaltet.",await self.say(text))
        model,cached,local=self.provider.diagnostics.snapshot()
        self.assertEqual([r["source"] for r in (model,cached,local)],["hybrid_intent","hybrid_cache","hybrid_local"])
        self.assertEqual(model["api_seconds"],0.125)
        self.assertNotIn("api_seconds",cached)
        self.assertNotIn("api_seconds",local)
        self.assertTrue(all("utterance" not in r and "reply" not in r for r in (model,cached,local)))
        self.assertEqual(self.provider.diagnostics.summary()["routing_by_source"]["hybrid_intent"]["count"],1)
        self.native.assert_not_called()

    async def test_phonetic_native_status_still_checks_unregistered_collisions(self):
        eid="vacuum.fixture_scoped"
        self.add_scoped_fixture(eid,"Jaschi","roborock","docked",{},permission="read")
        self.add_rule(eid,"vacuum_status","Was meldet Jaschi?")
        self.semantic_choice("vacuum_status")
        self.assertIn("An der Ladestation.",await self.say("Was macht Yashi?"))
        self.provider._chat.reset_mock()
        self.states["vacuum.fixture_unregistered"]=NS(entity_id="vacuum.fixture_unregistered",
            name="Yashi",state="cleaning",attributes={})
        self.assertNotIn("An der Ladestation.",await self.say("Was macht Yashi?"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_typed_light_status_uses_real_aliases_among_registry_siblings(self):
        lamp="light.fixture_desk"
        self.add_scoped_fixture(lamp,"Studio Arbeitstischlampe","shelly","off",{},permission="read",guard="")
        self.rows[lamp].aliases=("Arbeitstischlampe","Arbeitstischlicht","Lampe über dem Arbeitstisch")
        self.add_scoped_fixture("light.fixture_spots","Arbeitstisch Deckenspots","switch_as_x","on",{},
                                permission="read",guard="")
        for eid,name in (("device_tracker.fixture_lamp","Studio Arbeitstischlampe"),
                         ("sensor.fixture_lamp_power","Studio Arbeitstischlampe Leistung"),
                         ("button.fixture_restart","Studio Arbeitstischlampe Neustart")):
            self.add_scoped_fixture(eid,name,"demo","unknown",{},permission="read",guard="")
            self.options["approval_catalog"]["entity_permissions"].pop(eid)
        self.rows["device_tracker.fixture_lamp"].aliases=("Arbeitstischlampe",)
        self.semantic_choice("light_status")
        for phrase in ("Kannst du mir sagen, ob die Lampe über dem Arbeitstisch im Beispielraum an ist?",
                       "Ist die Arbeitstischlampe im Beispielraum eingeschaltet?",
                       "Wie ist der Zustand der Beispielraum Lampe Arbeitstisch?",
                       "Ist Studio Arbeitstischlampe aus?"):
            with self.subTest(phrase=phrase):
                self.assertIn("Studio Arbeitstischlampe: Aus.",await self.say(phrase))
        self.assertEqual(self.provider._chat.await_count,4)
        self.provider._chat.reset_mock()
        self.assertNotIn("Studio Arbeitstischlampe:",await self.say(
            "Ist Arbeitstischlampe an und Studio Arbeitstischlampe Neustart verfügbar?"))
        self.assertNotIn("Studio Arbeitstischlampe:",await self.say("Schalte Studio Arbeitstischlampe nicht an"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.add_scoped_fixture("light.fixture_same","Arbeitstischlampe","demo","on",{},permission="read",guard="")
        self.options["approval_catalog"]["entity_permissions"].pop("light.fixture_same")
        self.assertIn("Welche Leuchte",await self.say("Ist die Arbeitstischlampe im Beispielraum an?"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_authorized_offline_robot_reports_availability_without_model(self):
        eid="vacuum.fixture_robot"
        self.add_scoped_fixture(eid,"Yarshi","roborock","unavailable",{},permission="read",guard="")
        for other,label in (("sensor.fixture_robot_state","Yarshi"),("sensor.fixture_robot_battery","Yarshi Akku"),
                            ("button.fixture_robot_reset","Yarshi Neustart")):
            self.add_scoped_fixture(other,label,"demo","unavailable",{},permission="read",guard="")
            self.options["approval_catalog"]["entity_permissions"].pop(other)
        from unittest.mock import Mock
        self.provider.record=Mock(wraps=self.provider.record)
        for phrase in ("Was macht Jarschi eigentlich gerade?", "macht Jarshi gerade.", "Was macht Yarshi gerade?"):
            self.assertIn("Der Saugroboter ist nicht erreichbar.",await self.say(phrase))
            self.assertEqual(self.provider.record.call_args.kwargs["timings"]["routing_reason"],"unavailable")
        self.denied.add((eid,"read"))
        self.assertNotIn("nicht erreichbar",await self.say("Was macht Yarshi gerade?"))
        self.denied.clear()
        self.rows[eid].unique_id="changed-fixture"
        self.assertNotIn("nicht erreichbar",await self.say("Was macht Yarshi gerade?"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_room_status_ambiguity_requires_distinct_names_not_permissions(self):
        for eid,label,platform,state,attrs in (
            ("media_player.fixture_cast","Beispielbildschirm","cast","off",{"device_class":"tv"}),
            ("media_player.fixture_tv","Zweites Display","sony_bravia","on",{"device_class":"tv"}),
            ("climate.fixture_raw","Studio Thermostat","mqtt","heat",{}),
            ("climate.fixture_managed","Studio Thermostat +","better_thermostat","heat",{}),
        ):
            self.add_scoped_fixture(eid,label,platform,state,attrs,permission="read",guard="")
        self.options["approval_catalog"]["entity_permissions"].pop("climate.fixture_raw")
        self.options["approval_catalog"]["entity_permissions"].pop(self.climate)
        self.assertIn("Welchen Fernseher",await self.say("Läuft der Fernseher?"))
        self.assertIn("Welches Thermostat",await self.say("In welchem Modus läuft das Thermostat im Beispielraum?"))
        self.provider._chat.assert_not_called()
        self.rows["climate.fixture_managed"].aliases=("Verwalteter Heizregler",)
        self.semantic_choice("climate_status")
        self.assertIn("Heizmodus",await self.say("In welchem Modus läuft Verwalteter Heizregler?"))
        self.semantic_choice("tv_status")
        self.assertIn("An.",await self.say("Läuft Zweites Display?"))
        self.native.assert_not_called()

    async def test_dynamic_measurement_uses_its_bound_history_rule(self):
        from unittest.mock import Mock

        self.options["rules"][0]["history_phrases"]=[
            {"phrase":"Temperatur im Beispielraum {period}","aggregation":"mean"}]
        start=self.now.replace(hour=0)-timedelta(days=1)
        end=start+timedelta(days=1)
        rows=[{"start":(start+timedelta(hours=i)).timestamp(),
               "end":(start+timedelta(hours=i+1)).timestamp(),"mean":18.0 if i<12 else 20.4}
              for i in range(24)]
        def get_rows(hass, from_time, until_time, ids, period, units, fields):
            self.assertIs(hass,self.hass)
            self.assertEqual((from_time,until_time),(start-timedelta(hours=1),end))
            self.assertEqual((ids,period,units,fields),({self.temp},"hour",None,{"mean"}))
            return {self.temp:list(rows)}
        statistics=Mock(side_effect=get_rows)
        metadata=Mock(return_value=[{"statistic_id":self.temp,"source":"recorder",
                                    "display_unit_of_measurement":"°C","mean_type":1}])

        async def executor(job):
            return job()

        recorder=NS(get_instance=lambda _:NS(async_add_executor_job=executor))
        modules={"homeassistant.components.recorder":recorder,
                 "homeassistant.components.recorder.statistics":NS(
                     list_statistic_ids=metadata,statistics_during_period=statistics)}
        self.provider.record=Mock(wraps=self.provider.record)

        with patch.dict(sys.modules,modules), patch(
            package.__name__+".history_access.read_history",self.read_fixture_history
        ):
            self.assertIn("19,2 °C",await self.say(
                "Welchen Tagesmittelwert hatte die Temperatur im Beispielraum gestern?","explicit-history"))
            self.assertEqual(statistics.call_count,1)
            for current in ("Wie warm ist es im Beispielraum?", "warm ist es im Beispielraum"):
                self.assertIn("21,4 °C",await self.say(current))
                self.assertIn("19,2 °C",await self.say("Und gestern im Durchschnitt?"))
                call=self.provider.record.call_args
                self.assertEqual(call.args[1],["fixed"])
                self.assertEqual(call.kwargs["outcome"],"success")
                result,=call.kwargs["quality_details"]
                self.assertEqual(result["status"],"history_complete")
                self.assertEqual((result["coverage"],result["covered_seconds"],result["requested_seconds"]),
                                 (1,86400,86400))
                self.assertEqual(result["sources"],[{"entity":self.temp,"status":"history_source"}])
            self.assertEqual(statistics.call_count,3)
            metadata.assert_called_with(self.hass,{self.temp})

            del rows[12:]
            self.assertIn("21,4 °C",await self.say("warm ist es im Beispielraum"))
            speech=await self.say("Und gestern im Durchschnitt?")
            self.assertIn("18,0 °C",speech)
            self.assertIn("50.0 Prozent Statistikabdeckung",speech)
            result,=self.provider.record.call_args.kwargs["quality_details"]
            self.assertEqual((result["status"],result["coverage"],result["covered_seconds"],result["missing_hour_count"]),
                             ("history_partial",0.5,43200,12))

            rows.clear()
            self.assertIn("21,4 °C",await self.say("warm ist es im Beispielraum"))
            speech=await self.say("Und gestern im Durchschnitt?")
            self.assertIn("keine ausreichend belastbaren historischen Statistikwerte",speech)
            self.assertNotIn("°C",speech)
            call=self.provider.record.call_args
            self.assertEqual(call.args[1],["fixed"])
            self.assertEqual(call.kwargs["outcome"],"data_unavailable")
            result,=call.kwargs["quality_details"]
            self.assertEqual((result["status"],result["coverage"],result["missing_hour_count"]),
                             ("history_unavailable",0,24))

            statistics.reset_mock()
            for phrase in ("Welchen Höchstwert hatte die Temperatur im Beispielraum gestern?",
                           "Welchen Tagesmittelwert hatte die Temperatur gestern im Fremdlabor?"):
                self.assertNotIn("°C",await self.say(phrase,"unbound-history"))
            statistics.assert_not_called()
            self.assertIn("21,4 °C",await self.say("warm ist es im Beispielraum"))
            self.assertIn("Mittelwert",await self.say("Und gestern?"))
            self.assertIn("keine ausreichend belastbaren historischen Statistikwerte",await self.say("Maximum"))
            statistics.assert_not_called()
            self.assertIn("21,4 °C",await self.say("warm ist es im Beispielraum"))
            self.rows[self.temp].area_id="moved-fixture"
            self.assertNotIn("19,2",await self.say("Und gestern im Durchschnitt?"))
            statistics.assert_not_called()
        self.recorder.assert_not_called()
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_ambient_temperature_resolves_explicit_outdoor_area_alias(self):
        helpers=sys.modules["homeassistant.helpers"]
        rooms=[NS(id="fixture",name="Beispielraum",aliases=(),floor_id=None),
               NS(id="outside-fixture",name="Beispielterrasse",aliases=("Draußen",),floor_id=None)]
        helpers.area_registry.async_get=lambda _:NS(
            async_list_areas=lambda:rooms,async_get_area=lambda k:next((r for r in rooms if r.id==k),None))
        eid="sensor.fixture_outdoor"
        self.add_scoped_fixture(eid,"Außensensor Beispiel","demo","3.2",
                                {"device_class":"temperature","unit_of_measurement":"°C"},permission="read",guard="")
        self.rows[eid].area_id="outside-fixture"
        self.options["approval_catalog"]["entity_permissions"][eid]["area"]="outside-fixture"
        binding=import_module(package.__name__+".approval_activation").binding
        self.options["approval_registry_bindings"][eid]=binding(self.hass,eid)
        self.assertIn("3,2 °C",await self.say("Wie kalt ist es draußen?"))
        self.assertIn("3,2 °C",await self.say("Wie viele Grad haben wir außen?"))
        self.denied.add((eid,"read"))
        self.assertNotIn("3,2 °C",await self.say("Wie kalt ist es draußen?"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_phase6_benchmark_shares_hybrid_prompt_without_services_or_confirmations(self):
        self.shopping_fixture()
        core=import_module(package.__name__+".core")
        profiles=import_module(package.__name__+".prompt_profiles")
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            benchmark=import_module(package.__name__+".planning_benchmark")
        rules=core.parse_rules(self.options["rules"])
        provider=Ollama(None,self.options)
        library,profile=profiles.create_revision([],"demo","Demo",
            "Legacy instructions mention routes.\nHybrid: Prefer present-tense status.",0)
        self.options.update(prompt_profiles=library,router_prompt=profile)
        contexts=NS(user_id=self.user.id)
        texts=["Kannst du mir sagen, ob Beispielsteckdose eingeschaltet ist?",
               "Packe Birnen zur Beispielliste"]
        operations=["switch_status","shopping_add"]
        expected=[
            dict(decision="proposal",operation="switch_status",targets=[self.outlet],value=None,period=None),
            dict(decision="proposal",operation="shopping_add",targets=["todo.fixture_shop"],value="birnen",period=None),
        ]
        async def model(_name,messages,schema,**_kwargs):
            prompt=messages[0]["content"]
            self.assertIn("Prefer present-tense status.",prompt)
            self.assertNotIn("Legacy instructions mention routes.",prompt)
            self.assertNotIn("todo.fixture_shop",prompt)
            self.assertEqual(set(schema["properties"]),{"choice"})
            self.assertIn(operations[texts.index(messages[-1]["content"])],prompt)
            provider.last_metrics["api_duration"]=10
            return '{"choice":"1"}'
        provider._chat=AsyncMock(side_effect=model)
        result=await benchmark.run(self.hass,provider,contexts,self.options,rules,
                                   [dict(text=text,expected=outcome) for text,outcome in zip(texts,expected)])
        self.assertEqual((result["correct"],result["model_api_calls"]),(2,2))
        self.assertLessEqual(result["p50_seconds"],result["p95_seconds"])
        self.assertFalse(provider.pending.items)
        self.assertFalse(self.provider.pending.items)
        self.assertFalse(self.provider.stats)
        self.native.assert_not_called()
        self.assertEqual(self.items,[])

    async def test_phase6_semantic_reading_binds_measurement_location_and_permission(self):
        import sys
        helpers=sys.modules["homeassistant.helpers"]
        rooms=[NS(id="fixture",name="Beispielraum",aliases=()),
               NS(id="fixture-outside",name="Musterhof",aliases=("Außen",))]
        helpers.area_registry.async_get=lambda _:NS(
            async_list_areas=lambda:rooms,async_get_area=lambda key:next((r for r in rooms if r.id==key),None))
        binding=import_module(package.__name__+".approval_activation").binding
        humidity="sensor.fixture_hygrometer"
        outdoors="sensor.fixture_courtyard"
        self.add_scoped_fixture(humidity,"Musterhygrometer","demo","52",
                                {"device_class":"humidity","unit_of_measurement":"%"},permission="read",guard="")
        self.add_scoped_fixture(outdoors,"Hofmessgerät","demo","7",
                                {"device_class":"temperature","unit_of_measurement":"°C"},permission="read",guard="")
        self.rows[outdoors].area_id="fixture-outside"
        self.options["approval_catalog"]["entity_permissions"][outdoors]["area"]="fixture-outside"
        self.options["approval_registry_bindings"][outdoors]=binding(self.hass,outdoors)
        model=AsyncMock(return_value=True)
        self.provider.classify_measurement=model
        variants=[
            ("Beispielraum: aktuelle Gradzahl bitte.","temperature",self.temp,"21,4 °C"),
            ("Was meldet der Temperaturfühler im Beispielraum?","temperature",self.temp,"21,4 °C"),
            ("Mich interessiert der Temperaturwert im Beispielraum.","temperature",self.temp,"21,4 °C"),
            ("Beispielraum: der Feuchtewert gerade.","humidity",humidity,"52,0 %"),
            ("Mich interessiert die Temperatur unter freiem Himmel.","temperature",outdoors,"7,0 °C"),
        ]
        for text,kind,_,answer in variants:
            with self.subTest(text=text):
                self.assertIn(answer,await self.say(text))
                model.assert_awaited_with(text,kind)
        self.assertEqual(model.await_count,len(variants))
        model.reset_mock()
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            benchmark=import_module(package.__name__+".planning_benchmark")
        core=import_module(package.__name__+".core")
        rules=core.parse_rules(self.options["rules"])
        preview=Ollama(None,self.options)
        preview.classify_measurement=AsyncMock(return_value=True)
        request=[dict(text=text,expected=dict(decision="proposal",operation="measure_"+kind,
                     targets=[target],value=None,period=None)) for text,kind,target,_ in variants]
        result=await benchmark.run(self.hass,preview,NS(user_id=self.user.id),self.options,rules,request)
        self.assertEqual(result["correct"],len(variants))
        self.assertIn("In welchem Raum?",await self.say("Ich hätte gern den aktuellen Temperaturwert.","room-follow"))
        self.assertIn("21,4 °C",await self.say("Im Beispielraum","room-follow"))
        for phrase in ("Temperatur im Beispielraum und am Musterhof?",
                       "Ist es im Beispielraum wärmer geworden?"):
            with self.subTest(phrase=phrase):
                self.assertNotIn("21,4 °C",await self.say(phrase))
        model.assert_not_called()
        self.denied.add((self.temp,"read"))
        self.assertNotIn("21,4 °C",await self.say(variants[0][0]))
        model.assert_not_called()
        preview.classify_measurement.reset_mock()
        denied=[dict(text=variants[0][0],expected=dict(decision="policy_denied",operation=None,
                     targets=[],value=None,period=None))]
        denied_result=await benchmark.run(self.hass,preview,NS(user_id=self.user.id),self.options,rules,denied)
        self.assertEqual(denied_result["correct"],1)
        preview.classify_measurement.assert_not_called()
        self.denied.clear()
        async def revoke(_text,_kind):
            self.denied.add((self.temp,"read"))
            return True
        model.side_effect=revoke
        self.assertNotIn("21,4 °C",await self.say(variants[0][0]))
        model.assert_awaited_once()
        self.denied.clear()
        replacement="sensor.fixture_replaceable"
        self.add_scoped_fixture(replacement,"Musterersatz","demo","71",
                                {"device_class":"temperature","unit_of_measurement":"%"},permission="read",guard="")
        async def swap_sources(_text,_kind):
            self.states[humidity].attributes["device_class"]="temperature"
            self.states[replacement].attributes["device_class"]="humidity"
            return True
        model.reset_mock(side_effect=True)
        model.side_effect=swap_sources
        self.assertNotIn("71,0 %",await self.say(variants[3][0]))
        model.assert_awaited_once()
        self.native.assert_not_called()

    async def test_unbound_measurement_model_can_only_request_clarification(self):
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            benchmark=import_module(package.__name__+".planning_benchmark")
        core=import_module(package.__name__+".core")
        phrases=(
            "Welchen Temperaturwert misst der unregistrierte Prüffühler im Beispielraum?",
            "Welche Temperatur hat der unbekannte Fühler im Beispielraum?",
        )
        cases=[]
        for phrase in phrases:
            cases.append(dict(text=phrase,expected=dict(decision="clarify_measurement_scope",
                operation=None,targets=[],value=None,period=None)))

        async def select(_model,messages,schema,**kwargs):
            self.assertIn(messages[-1]["content"],phrases)
            self.assertNotIn(self.temp,messages[0]["content"])
            return '{"intent":"temperature"}'

        self.provider._chat=AsyncMock(side_effect=select)
        for i,phrase in enumerate(phrases):
            speech=await self.say(phrase,f"unbound-{i}")
            self.assertIn("Welchen Raum oder Sensor",speech)
            self.assertNotIn("°C",speech)
        preview=Ollama(None,self.options)
        preview._chat=AsyncMock(side_effect=select)
        result=await benchmark.run(self.hass,preview,NS(user_id=self.user.id),self.options,
                                   core.parse_rules(self.options["rules"]),cases,entry=self.entry)
        self.assertEqual(result["correct"],len(cases),result)
        self.assertEqual(preview._chat.await_count,len(cases))
        self.provider._chat=AsyncMock(return_value=json.dumps({"intent":"temperature","entity_id":self.temp}))
        self.assertNotIn("°C",await self.say(phrases[0],"bad-type"))
        self.assertIn("keine offene",await self.say("Ja","bad-type"))
        self.recorder.assert_not_called()
        self.native.assert_not_called()

    async def test_phase6_media_directives_never_fall_through_to_read_candidates(self):
        import sys
        self.add_rule(self.player,"read","Der Freigabestatus des Beispielradios?",aliases=["Wiedergabe am Beispielradio"])
        phrases=("Spiele das nächste Stück auf Beispielradio.",
                 "Lass Beispielradio weiterspielen.",
                 "Beispielradio, Wiedergabe fortsetzen.",
                 "Kannst du bei Beispielradio einen Titel überspringen?",
                 "Spiel Beispielradio nicht weiter.",
                 "Den nachfolgenden Titel auf Beispielradio abspielen.",
                 "Beispielradio, bitte die Wiedergabe anhalten.",
                 "Knips das Licht im Beispielraum nicht an.",
                 "Wenn ich sage: Spiele den nächsten Titel auf Beispielradio.")
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                speech=await self.say(phrase)
                self.assertNotIn("Pausiert",speech)
                self.assertIn("keine offene",await self.say("Ja"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            benchmark=import_module(package.__name__+".planning_benchmark")
        core=import_module(package.__name__+".core")
        provider=Ollama(None,self.options)
        provider._chat=AsyncMock(side_effect=AssertionError("No model for rejected media directives"))
        cases=[dict(text=text,expected=dict(decision="no_candidates",operation=None,targets=[],value=None,period=None))
               for text in phrases]
        result=await benchmark.run(self.hass,provider,NS(user_id=self.user.id),self.options,
                                   core.parse_rules(self.options["rules"]),cases)
        self.assertEqual(result["correct"],len(phrases))
        provider._chat.assert_not_called()
        self.semantic_choice("media_status")
        self.assertIn("Pausiert",await self.say("Weißt du, ob Beispielradio gerade spielt?"))
        self.native.assert_not_called()
        self.assertIn("Simulation",await self.say("Setze Beispielradio fort"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_phase6_type_noun_groups_with_explicit_device_without_hiding_conflicts(self):
        target="media_player.fixture_named_display"
        generic="media_player.fixture_generic_display"
        self.add_scoped_fixture(target,"Musterkino","cast","playing",{"device_class":"tv"},
                                permission="read",guard="")
        self.add_scoped_fixture(generic,"Fernseher","cast","off",{"device_class":"tv"},
                                permission="read",guard="")
        self.semantic_choice("tv_status")
        for text in ("Läuft der Fernseher Musterkino?", "Ist Musterkino Fernseher im Beispielraum an?"):
            self.assertIn("Musterkino: Spielt.",await self.say(text))
        self.provider._chat.reset_mock()
        for text in ("Ist der Fernseher an und Musterkino auch?",
                     "Ist der Fernseher Musterkino im Fremdlabor an?"):
            self.assertNotIn("Musterkino: Spielt.",await self.say(text))
        self.add_scoped_fixture("media_player.fixture_duplicate","Musterkino","cast","off",{"device_class":"tv"},
                                permission="read",guard="")
        self.options["approval_catalog"]["entity_permissions"].pop("media_player.fixture_duplicate")
        self.assertIn("Welchen Fernseher",await self.say("Läuft der Fernseher Musterkino?"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_measurement_can_ground_in_typed_registry_device_name(self):
        battery="sensor.fixture_model_charge"
        self.add_scoped_fixture(battery,"Reserveanzeige","demo","73",
                                {"device_class":"battery","unit_of_measurement":"%"},permission="read",guard="")
        self.add_rule(battery,"read","Wieviel Reserve hat die Messstation?",aliases=["Reserveanzeige"])
        helpers=sys.modules["homeassistant.helpers"]
        helpers.device_registry.async_get=lambda _:NS(async_get=lambda _:NS(
            area_id="fixture",name="Modellmobil",name_by_user=None))
        binding=import_module(package.__name__+".approval_activation").binding
        self.rows[battery].device_id="fixture-model-device"
        self.options["approval_registry_bindings"][battery]=binding(self.hass,battery)
        self.semantic_choice("read")
        self.assertIn("73",await self.say("Wie hoch ist der Ladepegel von Modellmobil?"))
        self.provider._chat.reset_mock()
        for phrase in ("Wie hoch ist der Ladepegel von Modellmobil im Fremdlabor?",
                       "Was steht beim Ladepegel von Modellmobil in Fremdlabor?",
                       "Wie hoch ist die Leistung von Modellmobil?"):
            self.assertNotIn("73",await self.say(phrase))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_phase6_metric_kind_disambiguates_same_spoken_name_only(self):
        power="sensor.fixture_display_meter"
        battery="sensor.fixture_display_battery"
        meter="Musterterminal"
        self.add_scoped_fixture(power,meter,"demo","18",{"device_class":"power","unit_of_measurement":"W"},
                                permission="read",guard="")
        self.add_scoped_fixture(battery,meter,"demo","73",{"device_class":"battery","unit_of_measurement":"%"},
                                permission="read",guard="")
        self.add_scoped_fixture("device_tracker.fixture_display_tracker",meter,"demo","home",{},
                                permission="read",guard="")
        self.options["rules"].extend([
            dict(id="fixture_power",label="Wirkleistung am Musterterminal",operation="read",entities=[power],unit="W"),
            dict(id="fixture_battery",label="Akkustand am Musterterminal",operation="read",entities=[battery],unit="%"),
        ])
        self.semantic_choice("read")
        self.assertIn("18",await self.say("Welche Leistung zieht Musterterminal gerade?"))
        self.assertIn("73",await self.say("Wie viel Akku hat Musterterminal noch?"))
        self.provider._chat.reset_mock()
        self.assertNotIn("18",await self.say("Welche Leistung ziehen Musterterminal und Beispielsteckdose?"))
        self.add_scoped_fixture("sensor.fixture_second_power",meter,"demo","90",
                                {"device_class":"power","unit_of_measurement":"W"},permission="read",guard="")
        self.options["approval_catalog"]["entity_permissions"].pop("sensor.fixture_second_power")
        self.assertNotIn("18",await self.say("Wie viele Watt meldet Musterterminal?"))
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_phase6_planner_separates_collisions_denials_and_linguistic_misses(self):
        router=import_module(package.__name__+".intent_router")
        core=import_module(package.__name__+".core")
        rules=core.parse_rules(self.options["rules"])
        reads=await router.eligible(self.hass,NS(user_id=self.user.id),rules,self.options)
        context=NS(user_id=self.user.id)
        text="Kannst du mir sagen, ob Beispielsteckdose eingeschaltet ist?"
        self.provider._chat.side_effect=None
        self.provider._chat.return_value='{"choice":"unknown"}'
        plan=await router.plan_hybrid(self.hass,self.provider,context,self.options,rules,reads,text)
        self.assertEqual(plan.reason,"no_match")
        self.provider._chat.reset_mock()
        self.denied.add((self.outlet,"read"))
        with self.assertRaisesRegex(router.ReadIssue,"policy_denied"):
            await router.plan_hybrid(self.hass,self.provider,context,self.options,rules,reads,text)
        self.denied.clear()
        self.add_scoped_fixture("switch.fixture_dupe","Beispielsteckdose","shelly","off",{})
        with self.assertRaisesRegex(router.ReadIssue,"collision"):
            await router.plan_hybrid(self.hass,self.provider,context,self.options,rules,reads,text)
        plan=await router.plan_hybrid(self.hass,self.provider,context,self.options,rules,reads,
                                      "Schalte Beispielsteckdose nicht ein")
        self.assertEqual(plan.reason,"no_candidates")
        self.provider._chat.assert_not_called()
        self.native.assert_not_called()

    async def test_phase6_followups_take_precedence_over_new_room_clarification(self):
        core=import_module(package.__name__+".core")
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            benchmark=import_module(package.__name__+".planning_benchmark")
        humidity="sensor.fixture_followup_humidity"
        self.add_scoped_fixture(humidity,"Musterhygrometer","demo","54.2",
                                {"device_class":"humidity","unit_of_measurement":"%"},permission="read",guard="")
        cases=[]
        def case(text,dialog,decision,operation=None,target=None):
            cases.append(dict(text=text,dialog=dialog,expected=dict(decision=decision,operation=operation,
                targets=[target] if target else [],value=None,period=None)))

        variants=(
            ("de","Und der Wert für die Luftfeuchtigkeit?","Und jetzt bitte die Luftfeuchtigkeit?",
             "Wie warm ist es im Beispielraum?","Wie hoch ist die Luftfeuchtigkeit im Beispielraum?",
             "Wie hoch ist die Luftfeuchtigkeit?","Im Beispielraum",
             "keinen eindeutigen passenden Gesprächskontext","In welchem Raum?","54,2 %","read"),
            ("en","And the humidity?","And now please the humidity?",
             "How warm is it in Beispielraum?","What is the humidity in Beispielraum?",
             "What is the humidity?","In Beispielraum",
             "no matching unambiguous conversation context","Which room?","54.2 %","measure_temperature"),
        )
        rules=core.parse_rules(self.options["rules"])
        context=NS(user_id=self.user.id)
        for lang,follow,polite,anchor,explicit,new,room,orphan,question,reading,anchor_op in variants:
            cases.clear()
            for i,phrase in enumerate((follow,polite)):
                with self.subTest(language=lang,phrase=phrase):
                    fresh=f"{lang}-fresh-{i}"
                    anchored=f"{lang}-bound-{i}"
                    self.assertIn(orphan,await self.say(phrase,fresh,language=lang))
                    self.assertIn(orphan,await self.say(room,fresh,language=lang))
                    self.assertIn("°C",await self.say(anchor,anchored,language=lang))
                    self.assertIn(reading,await self.say(phrase,anchored,language=lang))
                    case(phrase,fresh,"orphaned_followup")
                    case(room,fresh,"orphaned_followup")
                    case(anchor,anchored,"proposal",anchor_op,self.temp)
                    case(phrase,anchored,"proposal","measure_humidity",humidity)
            with self.subTest(language=lang,new_measurement=True):
                self.assertIn(reading,await self.say(explicit,f"{lang}-explicit",language=lang))
                self.assertIn(question,await self.say(new,f"{lang}-clarify",language=lang))
                self.assertIn(reading,await self.say(room,f"{lang}-clarify",language=lang))
                case(explicit,f"{lang}-explicit","proposal","measure_humidity",humidity)
                case(new,f"{lang}-clarify","clarify_room")
                case(room,f"{lang}-clarify","proposal","measure_humidity",humidity)

            result=await benchmark.run(self.hass,self.provider,context,self.options,rules,cases,entry=self.entry)
            decisions=[item["actual"]["decision"] for item in result["cases"]]
            self.assertEqual(len(cases),11)
            self.assertEqual(result["correct"],len(cases),decisions)
            self.assertEqual(result["model_api_calls"],0)
        self.native.assert_not_called()
        self.provider._chat.assert_not_called()

    async def test_phase6_benchmark_dialogs_keep_measurement_and_history_bound(self):
        core=import_module(package.__name__+".core")
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            benchmark=import_module(package.__name__+".planning_benchmark")
        self.options["rules"][0]["history_phrases"]=[
            {"phrase":"Temperatur im Beispielraum {period}","aggregation":"mean"}]
        start=self.now.replace(hour=0)-timedelta(days=1)
        window=start.isoformat()+"/"+(start+timedelta(days=1)).isoformat()
        context=NS(user_id=self.user.id)

        def case(text,dialog,decision="proposal",operation=None,target=None,period=None):
            return dict(text=text,dialog=dialog,expected=dict(decision=decision,operation=operation,
                targets=[target] if target else [],value=None,period=period))

        cases=[
            case("Wie warm ist es?","alpha","clarify_room"),
            case("Im Beispielraum","beta","orphaned_followup"),
            case("Im Beispielraum","alpha",operation="measure_temperature",target=self.temp),
            case("Und gestern?","alpha","clarify_aggregation"),
            case("Mittelwert","beta","orphaned_followup"),
            case("Mittelwert","alpha",operation="history_mean",target=self.temp,period=window),
            case("Mittelwert","alpha","orphaned_followup"),
            case("Wie warm ist es im Beispielraum?","beta",operation="read",target=self.temp),
            case("Und gestern im Durchschnitt?","beta",operation="history_mean",target=self.temp,period=window),
            case("Welchen Tagesmittelwert hatte die Temperatur im Beispielraum gestern?","gamma",
                 operation="history_mean",target=self.temp,period=window),
            case("Warm ist es im Beispielraum","alpha",operation="measure_temperature",target=self.temp),
            case("Schalte Beispielsteckdose nicht ein","alpha","no_candidates"),
            case("Und gestern im Durchschnitt?","alpha","orphaned_followup"),
        ]
        report=await benchmark.run(self.hass,self.provider,context,self.options,
                                   core.parse_rules(self.options["rules"]),cases,entry=self.entry)
        self.assertEqual(report["correct"],len(cases),report)
        self.assertEqual(report["model_api_calls"],0)
        self.assertFalse(self.provider.followups.items)
        self.assertFalse(self.provider.pending.items)
        self.recorder.assert_not_called()
        self.native.assert_not_called()

    async def test_phase6_dry_run_routes_lighting_devices_measurement_and_invalid_requests(self):
        core=import_module(package.__name__+".core")
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            benchmark=import_module(package.__name__+".planning_benchmark")
        group,_,members=self.setup_light_group()
        shop=self.shopping_fixture()
        robot="vacuum.fixture_bot"
        self.add_scoped_fixture(robot,"Beispielkehrer","roborock","unavailable",{},permission="read",guard="")
        helpers=sys.modules["homeassistant.helpers"]
        rooms=[NS(id="fixture",name="Beispielraum",aliases=(),floor_id=None),
               NS(id="fixture_outdoor",name="Beispielterrasse",aliases=("Außen",),floor_id=None)]
        helpers.area_registry.async_get=lambda _:NS(
            async_list_areas=lambda:rooms,async_get_area=lambda k:next((r for r in rooms if r.id==k),None))
        outdoor="sensor.fixture_outdoor"
        self.add_scoped_fixture(outdoor,"Außensensor Beispiel","demo","3.2",
                                {"device_class":"temperature","unit_of_measurement":"°C"},permission="read",guard="")
        self.rows[outdoor].area_id="fixture_outdoor"
        self.options["approval_catalog"]["entity_permissions"][outdoor]["area"]="fixture_outdoor"
        binding=import_module(package.__name__+".approval_activation").binding
        self.options["approval_registry_bindings"][outdoor]=binding(self.hass,outdoor)
        regular=import_module(package.__name__+".light_regular")
        self.options[regular.KEY]=regular.build(self.hass,self.options,self.user,{group:["on","brightness"]})
        self.semantic_choice("light_status")
        lamp="light.fixture_table"
        self.add_scoped_fixture(lamp,"Beispieltischlampe","shelly","off",{},permission="read",guard="")
        self.add_scoped_fixture("light.fixture_spots","Beispieltisch Deckenspots","shelly","on",{},
                                permission="read",guard="")
        self.options[regular.KEY]=regular.build(self.hass,self.options,self.user,{group:["on","brightness"]})
        rows=[
            ("Schalte Beispielensemble ein","proposal","on",group,None),
            ("Schalte Beispielsteckdose ein","proposal","switch_on",self.outlet,None),
            ("Starte Beispieltimer für fünf Minuten","proposal","timer_start",self.timer,5),
            ("Pausiere Beispielradio","proposal","media_pause",self.player,None),
            ("Wie warm meldet Beispielthermostat?","proposal","climate_temperature",self.climate,None),
            ("Füge Birnen zu Beispielliste hinzu","proposal","shopping_add",shop,"birnen"),
            ("Was macht Beispielkehrer gerade?","unavailable",None,None,None),
            ("Wie kalt ist es draußen?","proposal","measure_temperature",outdoor,None),
            ("Ist die Lampe über dem Beispieltisch an?","proposal","light_status",lamp,None),
            ("Und was macht Fremdgerät?","orphaned_followup",None,None,None),
            ("Wenn ich sage schalte Beispielsteckdose ein","no_candidates",None,None,None),
            ("Schalte Beispielsteckdose nicht ein","no_candidates",None,None,None),
            ("Ja","confirmation_untracked",None,None,None),
        ]
        cases=[dict(text=text,expected=dict(decision=decision,operation=op,targets=[target] if target else [],
                                           value=value,period=None)) for text,decision,op,target,value in rows]
        report=await benchmark.run(self.hass,self.provider,NS(user_id=self.user.id),self.options,
                                   core.parse_rules(self.options["rules"]),cases,entry=self.entry)
        self.assertEqual(report["correct"],len(rows),report)
        self.assertTrue(all(self.states[eid].state=="off" for eid in (group,*members)))
        self.assertFalse(self.provider.pending.items)
        self.assertFalse(self.provider.light_pilot.arm)
        self.native.assert_not_called()

    async def test_phase6_setpoint_question_cannot_become_current_temperature_or_write(self):
        text="Auf wie viel Grad ist Beispielthermostat eingestellt?"
        answer=await self.say(text)
        self.assertNotIn("21",answer)
        self.assertNotIn("°C",answer)
        self.provider._chat.assert_not_called()
        self.assertIn("keine offene",await self.say("Ja"))
        self.options["rules"].append({"id":"fixture_setpoint","label":"Freigegebener Sollwert",
             "entities":[self.climate],"operation":"read","attribute":"temperature","unit":"°C"})
        self.semantic_choice("read_setpoint")
        for phrase in (text,"Welche Temperaturvorgabe hat Beispielthermostat momentan?"):
            self.assertIn("20,0 °C",await self.say(phrase))
        self.assertIn("19.5 °C",await self.say("Wie warm meldet Beispielthermostat?"))
        self.assertIn("keine offene",await self.say("Ja"))
        self.native.assert_not_called()

    async def test_phase6_replays_recorder_results_with_source_period_and_isolated_context(self):
        benchmark=self.replay_module()
        self.options["rules"][0]["history_phrases"]=[
            {"phrase":"Temperatur {period}","aggregation":"mean"},
            {"phrase":"Minimum {period}","aggregation":"min"}]
        start=self.now.replace(hour=0)-timedelta(days=1)
        period=f"{start.isoformat()}/{(start+timedelta(days=1)).isoformat()}"
        result=dict(kind="recorder",targets=[self.temp],operation="history_mean",
                    period=period,value=19.2,unit="°C",coverage=.5)
        current=self.replay_case("warm ist es im Beispielraum","proposal","measure_temperature",self.temp)
        mean=self.replay_case("Und gestern im Durchschnitt?","proposal","history_mean",self.temp,period=period,fixture=result)
        minimum=self.replay_case("Minimum","proposal","history_min",self.temp,period=period)
        cases=[current,mean,minimum,current,
               self.replay_case("Und gestern im Durchschnitt?","data_unavailable",fixture={**result,"period":"other"}),
               self.replay_case("Minimum","orphaned_followup"),current,
               self.replay_case("Und gestern im Durchschnitt?","data_unavailable",fixture={**result,"value":None,"coverage":0}),
               self.replay_case("Minimum","orphaned_followup"),
               self.replay_case("Minimum","orphaned_followup",dialog="untouched")]
        report=await self.run_replay(benchmark,cases)
        self.assertEqual(report["correct"],len(cases),report)
        with self.assertRaisesRegex(ValueError,"Invalid replay result"):
            await self.run_replay(benchmark,[{**mean,"fixture":{**result,"coverage":1.5}}])
        self.recorder.assert_not_called()

    async def test_phase6_replays_only_verified_confirmed_light_fixture(self):
        benchmark=self.replay_module()
        group,_,members=self.setup_light_group()
        action=self.replay_case("Schalte Beispielensemble ein","proposal","on",group)
        evidence=dict(kind="light",target=group,operation="on",status="verified",value=None,transition=None)
        confirm=self.replay_case("Ja","proposal","on",group,fixture=evidence)
        cases=[action,self.replay_case("Ja","confirmation_untracked",dialog="outside"),confirm,
               self.replay_case("Und auf 50 Prozent","proposal","brightness",group,value=50),
               self.replay_case("Nein","cancelled"),
               self.replay_case("Ja","confirmation_untracked",fixture=evidence),
               action,self.replay_case("Ja","data_unavailable",fixture={**evidence,"status":"unverified"}),
               self.replay_case("Ja","confirmation_untracked"),
               action,self.replay_case("Ja","data_unavailable"),
               self.replay_case("Und auf 50 Prozent","orphaned_followup")]
        report=await self.run_replay(benchmark,cases)
        self.assertEqual(report["correct"],len(cases),report)
        self.assertTrue(all(self.states[eid].state=="off" for eid in (group,*members)))
        self.assertFalse(self.provider.light_context.items)
        self.assertFalse(self.provider.light_pilot.arm)

        from itertools import count
        clock=count(step=100)
        with patch.object(benchmark,"time",NS(monotonic=lambda:next(clock))):
            expired=await self.run_replay(benchmark,[action,
                self.replay_case("Ja","confirmation_untracked",fixture=evidence)])
        self.assertEqual(expired["correct"],2,expired)

    async def test_phase6_quality_fixture_controls_followup_without_running_quality_executor(self):
        benchmark=self.replay_module()
        self.options["rules"][0]["quality"]={"unit":"°C","minimum":0,"maximum":35,"tolerance":1,
            "sources":[{"entity_id":self.temp,"max_age":60,"kind":"measured","clock":"reported"}]}
        fixture=dict(kind="quality",target=self.temp,status="ok",value=21.4,unit="°C")
        current=self.replay_case("warm ist es im Beispielraum","proposal","measure_temperature",self.temp,fixture=fixture)
        cases=[current,self.replay_case("Und gestern?","clarify_aggregation"),
               {**current,"fixture":{**fixture,"value":91},"expected":self.replay_case("","data_unavailable")["expected"]},
               self.replay_case("Und gestern?","orphaned_followup"),
               {k:v for k,v in current.items() if k!="fixture"},
               self.replay_case("Und gestern?","orphaned_followup")]
        report=await self.run_replay(benchmark,cases)
        self.assertEqual(report["correct"],len(cases),report)

    def replay_module(self):
        with patch.dict(sys.modules,{"aiohttp":NS(ClientError=OSError)}):
            return import_module(package.__name__+".planning_benchmark")

    def replay_case(self,text,decision,operation=None,target=None,*,value=None,period=None,fixture=None,dialog="fixture"):
        case=dict(text=text,dialog=dialog,expected=dict(decision=decision,operation=operation,
            targets=[target] if target else [],value=value,period=period))
        if fixture is not None:
            case["fixture"]=fixture
        return case

    async def run_replay(self,benchmark,cases):
        core=import_module(package.__name__+".core")
        report=await benchmark.run(self.hass,self.provider,NS(user_id=self.user.id),self.options,
                                   core.parse_rules(self.options["rules"]),cases,entry=self.entry)
        self.native.assert_not_called()
        self.assertFalse(self.provider.pending.items)
        return report

    async def test_phase6_legacy_replay_uses_dialog_history_and_ordered_clause_gate(self):
        import json

        self.options.pop("approval_catalog")
        self.options["allow_control"]=True
        left,right="light.fixture_left","light.fixture_right"
        self.options["rules"]=[
            {"id":"left","label":"Beispiel Links","entities":[left],"operation":"on",
             "commands":["Schalte links ein"]},
            {"id":"right","label":"Beispiel Rechts","entities":[right],"operation":"off",
             "commands":["Schalte rechts aus"]},
        ]
        left_result=self.replay_case("","proposal","on",left)["expected"]
        right_result=self.replay_case("","proposal","off",right)["expected"]
        intent_topics=("Schalte rechts aus","Schalte links ein und dann schalte rechts aus")

        async def model(_model,messages,_schema,**kwargs):
            previous=[m["content"] for m in messages[1:-1]]
            utterance=messages[-1]["content"]
            if utterance==intent_topics[1]:
                self.assertEqual(previous,[intent_topics[0]])
            if utterance==intent_topics[0]:
                self.assertEqual(previous,[])
            if utterance=="Und eigentlich?" and not previous:
                return '{"routes":[{"id":"unknown","value":null}]}'
            ids=(["right"] if utterance==intent_topics[0] else
                 ["left"] if utterance=="Schalte bitte links ein" else ["left","right"])
            return json.dumps({"routes":[{"id":rid,"value":None} for rid in ids]})

        self.provider._chat.side_effect=model
        cases=[
            self.replay_case(intent_topics[0],"proposal","off",right),
            dict(text=intent_topics[1],dialog="fixture",expected=dict(decision="proposal",operation="multi",
                 targets=[left,right],value={"steps":[left_result,right_result]},period=None)),
            self.replay_case("Und eigentlich?","no_match",dialog="other"),
            self.replay_case("Schalte links nicht ein und dann schalte rechts aus","no_match"),
            self.replay_case("Schalte links ein und dann schalte rechts nicht aus","no_match"),
            self.replay_case("Schalte links ein und dann schalte rechts an","policy_denied"),
            self.replay_case("Wenn ich sage schalte links ein","policy_denied"),
            self.replay_case("Schalte bitte links ein","confirmation_required","on",left),
        ]
        report=await self.run_replay(self.replay_module(),cases)
        self.assertEqual(report["correct"],len(cases),report)
