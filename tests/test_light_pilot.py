"""Synthetic tests for the one-shot direct-light pilot; no hardware."""
import pathlib
import sys
import types
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

package=types.ModuleType("nova_light_pilot_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_light_pilot_test import light_pilot as m
from nova_light_pilot_test.approvals import ApprovalError, SCHEMA


class PilotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now=100
        self.key=("admin","session","device")
        self.pilot=m.Pilot(lambda:self.now)
        self.eid="light.example"
        self.row=NS(entity_id=self.eid, name="Example Light",original_name="Example Light",
                    aliases=[],platform="shelly",disabled_by=None,device_id="device",area_id="room")
        self.state=NS(entity_id=self.eid,name="Example Light",state="off",
                      attributes={},last_changed="before")
        self.registry=NS(entities={self.eid:self.row},async_get=lambda eid:self.registry.entities.get(eid))
        self.states={self.eid:self.state}
        self.entry=NS(data={},options={"exposure":"nova","approval_catalog":{
            "schema":SCHEMA,"status":"active","default_permission":"none",
            "entity_permissions":{self.eid:{"area":"room","permission":"control"}}},
            "approval_registry_bindings":{self.eid:"identity"}},
            state=NS(value="loaded"),runtime_data=NS(light_pilot=self.pilot))
        self.user=NS(is_admin=True,is_active=True,permissions=NS(check_entity=lambda eid,policy:True))
        self.hass=NS(auth=NS(async_get_user=AsyncMock(side_effect=lambda uid:self.user if uid=="admin" else None)),
            states=NS(get=self.states.get,async_all=lambda domain:list(self.states.values())),
            services=NS(async_call=AsyncMock(side_effect=self.change_state)))
        fake=types.ModuleType("homeassistant.helpers")
        fake.entity_registry=NS(async_get=lambda hass:self.registry)
        fake.device_registry=NS(async_get=lambda hass:NS(async_get=lambda device:NS(area_id="room")))
        exposed=types.ModuleType("homeassistant.components.homeassistant.exposed_entities")
        exposed.async_should_expose=lambda *args:True
        self.patches=[patch.dict(sys.modules,{"homeassistant.helpers":fake,
            "homeassistant.components.homeassistant.exposed_entities":exposed}),
            patch.object(m,"binding",return_value="identity")]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    async def change_state(self,domain,service,data,**kwargs):
        self.assertEqual((domain,data),("light",{"entity_id":self.eid}))
        self.assertIn(service,{"turn_on","turn_off"})
        self.state.state=service.removeprefix("turn_")

    async def reviewed(self):
        return await m.review(self.hass,self.entry,"admin",self.eid,"on")

    async def challenge(self):
        review=await self.reviewed()
        self.pilot.enable("admin",review)
        seq,pending=self.pilot.begin(self.key)
        self.assertIsNone(pending)
        self.assertEqual(await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,
            m.command("Schalte Example Light ein")),review)
        self.hass.services.async_call.assert_not_called()
        return review

    async def test_one_confirmed_service_and_replay_denied(self):
        await self.challenge()
        seq,pending=self.pilot.begin(self.key)
        ctx=NS(user_id="admin")
        self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,ctx))
        self.hass.services.async_call.assert_awaited_once()
        self.assertFalse(self.pilot.status()["armed"])
        with self.assertRaises(ApprovalError):
            await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,ctx)
        self.hass.services.async_call.assert_awaited_once()

    async def test_no_confirmation_without_arm_or_other_session(self):
        seq,_=self.pilot.begin(self.key)
        with self.assertRaises(ApprovalError):
            await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,("example light","on"))
        await self.challenge()
        self.assertEqual(self.pilot.begin(("other","session","device")),(None,None))
        self.assertTrue(self.pilot.status()["confirmation_pending"])
        self.assertEqual(self.pilot.begin(("admin","other","device")),(None,None))
        self.assertFalse(self.pilot.status()["armed"])
        self.hass.services.async_call.assert_not_called()

    async def test_expired_replaced_or_cancelled_confirmation(self):
        await self.challenge()
        self.now+=m.CONFIRM_TTL
        self.assertEqual(self.pilot.begin(self.key),(None,None))
        await self.challenge()
        seq,pending=self.pilot.begin(self.key)
        self.pilot.begin(self.key)
        with self.assertRaises(ApprovalError):
            await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
        self.pilot.clear()
        await self.challenge()
        seq,pending=self.pilot.begin(self.key)
        self.pilot.clear()
        with self.assertRaises(ApprovalError):
            await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
        self.hass.services.async_call.assert_not_called()

    async def test_changed_configuration_state_or_identity(self):
        for changed in ("rules","state","rights","runtime"):
            with self.subTest(changed=changed):
                self.pilot.clear()
                await self.challenge()
                seq,pending=self.pilot.begin(self.key)
                old_options=dict(self.entry.options)
                old_runtime=self.entry.runtime_data
                if changed=="rules":
                    self.entry.options["rules"]=[{"changed":True}]
                elif changed=="state":
                    self.state.last_changed="changed"
                elif changed=="rights":
                    self.user.is_admin=False
                else:
                    self.entry.runtime_data=NS(light_pilot=m.Pilot())
                with self.assertRaises(ApprovalError):
                    await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
                self.entry.options=old_options
                self.entry.runtime_data=old_runtime
                self.state.last_changed="before"
                self.user.is_admin=True
        self.hass.services.async_call.assert_not_called()

    async def test_review_denies_non_direct_or_unapproved_lights(self):
        row=self.entry.options["approval_catalog"]["entity_permissions"][self.eid]
        for field,value in (("permission","read"),("implementation_guard","guard"),
                            ("area","wrong")):
            with self.subTest(field=field):
                old=dict(row)
                row[field]=value
                with self.assertRaises(ApprovalError):
                    await self.reviewed()
                row.clear()
                row.update(old)
        row.update(group_members_expected=["light.member"],group_members_do_not_inherit_permission=True)
        with self.assertRaises(ApprovalError):
            await self.reviewed()
        row.pop("group_members_expected")
        row.pop("group_members_do_not_inherit_permission")
        for platform in ("template","group","mqtt","switch_as_x"):
            self.row.platform=platform
            with self.assertRaises(ApprovalError):
                await self.reviewed()
        self.row.platform="shelly"
        self.row.disabled_by="user"
        with self.assertRaises(ApprovalError):
            await self.reviewed()
        self.row.disabled_by=None
        self.user.is_admin=False
        with self.assertRaises(ApprovalError):
            await self.reviewed()
        self.user.is_admin=True
        self.user.permissions.check_entity=lambda eid,policy:policy=="read"
        with self.assertRaises(ApprovalError):
            await self.reviewed()
        self.user.permissions.check_entity=lambda *args:True
        self.registry.entities["light.duplicate"]=NS(entity_id="light.duplicate",name="Example Light",
            original_name=None,aliases=[],disabled_by="user")
        with self.assertRaises(ApprovalError):
            await self.reviewed()
        self.hass.services.async_call.assert_not_called()

    async def test_unverified_service_is_not_retried(self):
        await self.challenge()
        self.hass.services.async_call.side_effect=RuntimeError("service failed")
        seq,pending=self.pilot.begin(self.key)
        self.assertFalse(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()
        self.assertFalse(self.pilot.status()["armed"])
        self.assertFalse(self.pilot.status()["running"])

    async def test_closed_action_scope(self):
        self.assertEqual(m.command("Bitte schalte Example Light aus"),("example light","off"))
        self.assertEqual(m.command("Turn Example Light on"),("example light","on"))
        for q in ("Und schalte Example Light ein","Dimme Example Light auf 50 Prozent",
                  "Turn Example Light on?","What is Example Light?"):
            self.assertIsNone(m.command(q))
        await self.challenge()
        seq,_=self.pilot.begin(self.key)
        for q in ("Schalte light.example ein","Schalte Example Light und anderes Licht ein",
                  "Schalte Example Light aus","Turn Example Light on and off"):
            with self.assertRaises(ApprovalError):
                await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command(q))
        self.hass.services.async_call.assert_not_called()

    async def test_off_operation(self):
        self.state.state="on"
        reviewed=await m.review(self.hass,self.entry,"admin",self.eid,"off")
        self.pilot.enable("admin",reviewed)
        seq,_=self.pilot.begin(self.key)
        await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command("Turn Example Light off"))
        seq,pending=self.pilot.begin(self.key)
        self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()
        self.assertEqual(self.state.state,"off")
