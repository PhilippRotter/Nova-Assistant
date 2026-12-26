"""Offline checks for explicit native command templates and catalog opt-in."""
import pathlib
import sys
import types
import unittest

package=types.ModuleType("nova_device_commands_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_device_commands_test import device_commands as commands
from nova_device_commands_test.approvals import ApprovalError, DEVICE_COMMAND_GUARD, RELAY_COMMAND_GUARD, SCHEMA, device_command_granted, parse_catalog
from nova_device_commands_test.confirmation import Pending
from nova_device_commands_test.const import DEFAULTS
from nova_device_commands_test.core import Invalid, parse_rules


def rule(route, op, entity, command, **options):
    return {"id":route,"operation":op,"entities":[entity],"label":"Fixture",
            "commands":[command],**options}


class DeviceCommandsTest(unittest.TestCase):
    def setUp(self):
        self.socket=rule("outlet","switch_on","switch.fixture","Schalte Beispielsteckdose ein")
        self.volume=rule("volume","volume","media_player.fixture","Stelle Beispielradio auf {value} Prozent")
        self.timer=rule("timer","timer_start","timer.fixture","Starte Beispieltimer für {value} Minuten",factor=60)
        self.rules=parse_rules([self.socket,self.volume,self.timer])

    def test_types_and_exact_commands(self):
        for phrase,index,value in (
                ("Schalte Beispielsteckdose ein!",0,None),
                ("Stelle Beispielradio auf vierzig Prozent",1,40),
                ("Starte Beispieltimer für ein und zwanzig Minuten",2,21),
                ("Starte Beispieltimer für 1,5 Minuten",2,1.5)):
            with self.subTest(phrase=phrase):
                candidate,=commands.candidates(phrase,self.rules)
                self.assertEqual(candidate,commands.Match(self.rules[index],value,self.rules[index].commands[0]))
                self.assertTrue(commands._valid_value(candidate.rule,candidate.value))

    def test_no_implicit_multi_action_or_negated_match(self):
        for text in ("Schalte sie ein","Schalte Beispielsteckdose nicht ein",
                     "Schalte Beispielsteckdose ein?","Schalte Beispielsteckdose ein und dann aus",
                     "Schalte Beispielsteckdose ein; Starte Beispieltimer",
                     "Jetzt lauter","Stelle Beispielradio auf 30","Starte einen Timer",
                     "Starte Beispieltimer für 5 Stunden"):
            with self.subTest(text=text):
                self.assertFalse(commands.candidates(text,self.rules))

    def test_disabled_collisions_and_invalid_targets(self):
        another={**self.socket,"id":"other","entities":["switch.other"],"enabled":False}
        rules=parse_rules([self.socket,another])
        self.assertEqual(len(commands.candidates("Schalte Beispielsteckdose ein",rules)),2)
        light={**self.volume,"id":"brightness","operation":"brightness","entities":["light.fixture"]}
        rules=parse_rules([self.volume,light])
        self.assertEqual(len(commands.candidates("Stelle Beispielradio auf 40 Prozent",rules)),2)
        with self.assertRaises(Invalid):
            parse_rules([{**self.socket,"entities":["lock.fixture"]}])

    def test_bounds_and_unit_factor(self):
        for utterance in ("Starte Beispieltimer für 0 Minuten","Starte Beispieltimer für 0,01 Minuten",
                          "Starte Beispieltimer für 1500 Minuten","Stelle Beispielradio auf 101 Prozent"):
            candidate,=commands.candidates(utterance,self.rules)
            self.assertFalse(commands._valid_value(candidate.rule,candidate.value))
        incorrect=parse_rules([{**self.timer,"factor":3600}])
        self.assertFalse(commands.candidates("Starte Beispieltimer für 5 Minuten",incorrect))

    def test_catalog_grants_no_implicit_migration_and_confirmation_is_one_shot(self):
        eid=self.socket["entities"][0]
        row={"area":"fixture","permission":"control","implementation_guard":DEVICE_COMMAND_GUARD}
        catalog={"schema":SCHEMA,"status":"active","default_permission":"none","entity_permissions":{eid:row}}
        options={**DEFAULTS,"approval_catalog":catalog}
        self.assertFalse(device_command_granted(options,self.rules[0]))
        options["device_commands_enabled"]=True
        self.assertTrue(device_command_granted(options,self.rules[0]))
        self.assertFalse(device_command_granted({**options,"allow_control":True},self.rules[0]))
        row["implementation_guard"]=""
        self.assertFalse(device_command_granted(options,self.rules[0]))
        row.update(implementation_guard=DEVICE_COMMAND_GUARD,permission="read")
        self.assertEqual(parse_catalog(catalog).entries[eid].permission,"read")
        self.assertFalse(device_command_granted(options,self.rules[0]))
        pending=Pending()
        key=("synthetic-user","synthetic-session","synthetic-device")
        pending.set(key,self.rules[2],5,device_command=True)
        self.assertIsNone(pending.pop((key[0],"other",key[2])))
        self.assertEqual(pending.pop(key),(self.rules[2],5))
        self.assertIsNone(pending.pop(key))


    def test_scoped_operations_cannot_cross_device_types(self):
        for operation,entity in (("relay_on","cover.fixture"),("vacuum_start","switch.fixture"),
                                 ("shopping_complete","calendar.fixture"),("tv_status","climate.fixture"),
                                 ("cover_open_preview","switch.fixture"),("switch_status","light.fixture")):
            with self.subTest(operation=operation),self.assertRaises(Invalid):
                parse_rules([rule("wrong_type",operation,entity,"Schalte Beispiel ein")])

    def test_relay_guard_never_reinterprets_existing_grants(self):
        raw=rule("relay","relay_on","switch.fixture","Schalte Beispielrelais ein")
        relay=parse_rules([raw])[0]
        row={"area":"fixture","permission":"control"}
        catalog={"schema":SCHEMA,"status":"active","default_permission":"none",
                 "entity_permissions":{"switch.fixture":row}}
        options={**DEFAULTS,"approval_catalog":catalog,"device_commands_enabled":True}
        for guard in ("",DEVICE_COMMAND_GUARD,"protected_fixture"):
            row["implementation_guard"]=guard
            self.assertFalse(device_command_granted(options,relay))
        row["implementation_guard"]=RELAY_COMMAND_GUARD
        self.assertTrue(device_command_granted(options,relay))
        self.assertFalse(device_command_granted(options,self.rules[0]))
        row["permission"]="read"
        self.assertFalse(device_command_granted(options,relay))

    def test_preview_only_operations_cannot_open_confirmation(self):
        key=("fixture-user","fixture-session","fixture-device")
        for op,eid in (("button_preview","button.fixture"),("cover_close_preview","cover.fixture"),
                      ("number_preview","number.fixture"),("media_resume","media_player.fixture")):
            parsed=parse_rules([rule("preview",op,eid,"Schalte Beispiel ein")])[0]
            with self.subTest(operation=op),self.assertRaises(Invalid):
                Pending().set(key,parsed,None,device_command=True)


class DeviceRegistryTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, patch

        self.NS=NS
        self.rows={}
        self.states={}
        identity="synthetic-area"
        registry=NS(entities=self.rows,async_get=self.rows.get)
        devices=NS(async_get=lambda key:NS(area_id=identity))
        self.permissions=AsyncMock(return_value=True)
        self.services=AsyncMock()
        self.hass=NS(states=NS(get=self.states.get,async_all=lambda: self.states.values()),services=NS(async_call=self.services))
        self.context=NS(user_id="synthetic-user")
        self.options={**DEFAULTS,"approval_catalog":{"schema":SCHEMA,"status":"active","default_permission":"none",
                                                     "entity_permissions":{}}}
        self.entry=NS(data={},options=self.options,state=NS(value="loaded"))
        fake_helpers=NS(entity_registry=NS(async_get=lambda hass:registry),
                        device_registry=NS(async_get=lambda hass:devices))
        media=NS(MediaPlayerEntityFeature=NS(PLAY=1,PAUSE=2,VOLUME_SET=4))
        stubs={"homeassistant.helpers":fake_helpers,"homeassistant.components.media_player":media,
               "homeassistant.util":NS(dt=NS()),package.__name__+".executor":NS(allowed=self.permissions)}
        patches=patch.dict(sys.modules,stubs)
        patches.start()
        self.addCleanup(patches.stop)

    def target(self,eid,label,platform,state,**attrs):
        self.rows[eid]=self.NS(entity_id=eid,name=label,original_name=label,device_id="fixture-device",
                               area_id="synthetic-area",platform=platform)
        self.states[eid]=self.NS(entity_id=eid,state=state,name=label,attributes=attrs,last_changed=0)
        self.options["approval_catalog"]["entity_permissions"][eid]={"area":"synthetic-area",
            "permission":"control","implementation_guard":DEVICE_COMMAND_GUARD}

    async def review(self,raw,utterance):
        match,=commands.candidates(utterance,parse_rules([raw]))
        return await commands.review(self.hass,self.entry,self.context,self.options,match)

    async def test_exact_outlet_name_collision_and_denial(self):
        eid="switch.fixture"
        label="Beispielsteckdose"
        self.target(eid,label,"shelly","off",device_class="outlet")
        explicit="Schalte Beispielsteckdose ein"
        raw=rule("outlet","switch_on",eid,explicit)
        self.assertEqual((await self.review(raw,explicit)).label,label)
        opposite="Schalte Beispielsteckdose aus"
        with self.assertRaises(ApprovalError):
            await self.review({**raw,"commands":[opposite]},opposite)
        implicit="Schalte sie ein"
        with self.assertRaises(ApprovalError):
            await self.review({**raw,"commands":[implicit]},implicit)
        self.target("light.other",label,"template","off")
        with self.assertRaises(ApprovalError):
            await self.review(raw,explicit)
        self.rows.pop("light.other")
        self.permissions.return_value=False
        with self.assertRaises(ApprovalError):
            await self.review(raw,explicit)
        self.services.assert_not_called()

    async def test_sonos_must_report_standalone_capability(self):
        eid="media_player.fixture"
        self.target(eid,"Beispielradio","sonos","paused",group_members=[eid],supported_features=1)
        text="Starte Beispielradio"
        raw=rule("play","media_play",eid,text)
        self.assertEqual((await self.review(raw,text)).label,"Beispielradio")
        for attrs in ({"group_members":[eid,"media_player.other"],"supported_features":1},
                      {"supported_features":1},{"group_members":[eid],"supported_features":2}):
            self.states[eid].attributes=attrs
            with self.assertRaises(ApprovalError):
                await self.review(raw,text)
        self.services.assert_not_called()

    async def test_timer_start_and_confirmation_snapshot(self):
        eid="timer.fixture"
        self.target(eid,"Beispieltimer","timer","idle")
        text="Starte Beispieltimer für fünf Minuten"
        raw=rule("timer","timer_start",eid,"Starte Beispieltimer für {value} Minuten",factor=60)
        self.assertEqual((await self.review(raw,text)).value,5)
        self.states[eid].state="active"
        self.states[eid].attributes["finishes_at"]="first"
        with self.assertRaises(ApprovalError):
            await self.review(raw,text)
        cancel="Stoppe Beispieltimer"
        raw=rule("cancel","timer_cancel",eid,cancel)
        before=await self.review(raw,cancel)
        self.states[eid].attributes["finishes_at"]="second"
        self.assertNotEqual(before,await self.review(raw,cancel))
        self.services.assert_not_called()
