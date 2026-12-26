"""Exercise the conversation entity with synthetic Home Assistant boundaries."""
from datetime import datetime, timedelta, timezone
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
        recorder=patch.object(history_access,"read_history",AsyncMock(return_value={
            "route":"synthetic_history","value":19.2,"status":"complete","unit":"°C"}))
        self.recorder=recorder.start()
        self.addCleanup(recorder.stop)

    async def service(self,domain,action,data,*,blocking,context):
        eid=data["entity_id"]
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
