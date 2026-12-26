"""Synthetic tests for the one-shot direct-light pilot; no hardware."""
import pathlib
import sys
import types
import unittest
from enum import IntFlag
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

package=types.ModuleType("nova_light_pilot_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_light_pilot_test import light_pilot as m, light_regular as regular, light_settings as settings, light_wrappers as wrappers
from nova_light_pilot_test.approvals import ApprovalError, SCHEMA


class PilotTests(unittest.IsolatedAsyncioTestCase):
    def test_native_intflag_light_features(self):
        class Features(IntFlag):
            EFFECT=4
            FLASH=8
            TRANSITION=32
        state=NS(attributes={"supported_features":Features.EFFECT|Features.FLASH|Features.TRANSITION})
        for bit in (4,8,32):
            self.assertTrue(settings.feature(state,bit))
        self.assertFalse(settings.feature(state,16))
        for invalid in (True,False,-1,"44",44.0,None):
            state.attributes["supported_features"]=invalid
            self.assertFalse(settings.feature(state,4))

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
        self.user=NS(id="admin",is_admin=True,is_active=True,permissions=NS(check_entity=lambda eid,policy:True))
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
            patch.object(m,"binding",return_value="identity"),
            patch.object(regular,"binding",return_value="identity"),
            patch.object(wrappers,"binding",return_value="identity")]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    async def change_state(self,domain,service,data,**kwargs):
        self.assertEqual((domain,data["entity_id"]),("light",self.eid))
        self.assertIn(service,{"turn_on","turn_off"})
        self.state.state=service.removeprefix("turn_")
        if "brightness_pct" in data:
            self.state.attributes["brightness"]=round(data["brightness_pct"]*255/100)
        if "color_temp_kelvin" in data:
            self.state.attributes.update(color_mode="color_temp",color_temp_kelvin=data["color_temp_kelvin"])
        if "hs_color" in data:
            self.state.attributes.update(color_mode="hs",hs_color=data["hs_color"])
        if "rgb_color" in data:
            self.state.attributes.update(color_mode="rgb",rgb_color=data["rgb_color"])
        if "effect" in data:
            self.state.attributes["effect"]=data["effect"]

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
        for platform in ("template","group","switch_as_x","lightener"):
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
        self.assertIs(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")),m.ExecutionResult.FAILED)
        self.hass.services.async_call.assert_awaited_once()
        self.assertFalse(self.pilot.status()["armed"])
        self.assertFalse(self.pilot.status()["running"])

    async def test_closed_action_scope(self):
        self.assertEqual(m.command("Bitte schalte Example Light aus"),("example light","off"))
        self.assertEqual(m.command("Turn Example Light on"),("example light","on"))
        self.assertEqual(m.command("Dimme Example Light auf 50 Prozent"),("example light","brightness",50))
        for q in ("Und schalte Example Light ein","Dimme Example Light um 50 Prozent",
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

    def dimmable(self):
        self.row.platform="mqtt"
        self.state.state="on"
        self.state.attributes={"supported_color_modes":["color_temp","hs"],"color_mode":"color_temp",
            "brightness":255,"color_temp_kelvin":3500,"min_color_temp_kelvin":2000,"max_color_temp_kelvin":6500}

    async def perform(self,op,value,phrase,expected_data):
        reviewed=await m.review(self.hass,self.entry,"admin",self.eid,op,value)
        self.pilot.enable("admin",reviewed)
        seq,_=self.pilot.begin(self.key)
        self.assertEqual(await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command(phrase)),reviewed)
        self.hass.services.async_call.assert_not_called()
        seq,pending=self.pilot.begin(self.key)
        self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()
        self.assertEqual(self.hass.services.async_call.await_args.args,("light","turn_on",{"entity_id":self.eid,**expected_data}))
        self.assertFalse(self.pilot.status()["armed"])

    async def test_brightness(self):
        self.dimmable()
        await self.perform("brightness",42,"Stelle Example Light auf 42 Prozent Helligkeit",{"brightness_pct":42})

    async def test_kelvin(self):
        self.dimmable()
        self.row.platform="tuya"
        await self.perform("kelvin",3000,"Set Example Light to 3000 kelvin",{"color_temp_kelvin":3000})

    async def test_hs_color(self):
        self.dimmable()
        self.row.platform="nanoleaf"
        await self.perform("color","blue","Stelle Example Light auf blau",{"hs_color":(240,100)})

    async def test_bounds_and_capabilities(self):
        self.dimmable()
        for op,value in (("brightness",0),("brightness",101),("brightness",True),
                         ("brightness","40"),("kelvin",1900),("kelvin",6501),
                         ("color","nonexistent"),("on",5),("brightness",100)):
            with self.subTest(op=op,value=value),self.assertRaises(ApprovalError):
                await m.review(self.hass,self.entry,"admin",self.eid,op,value)
        self.state.state="off"
        for op,value in (("brightness",40),("kelvin",3000),("color","blau")):
            with self.assertRaises(ApprovalError):
                await m.review(self.hass,self.entry,"admin",self.eid,op,value)
        self.state.state="on"
        self.state.attributes["supported_color_modes"]=["onoff"]
        for op,value in (("brightness",40),("kelvin",3000),("color","blau")):
            with self.assertRaises(ApprovalError):
                await m.review(self.hass,self.entry,"admin",self.eid,op,value)
        self.state.attributes["supported_color_modes"]=["rgbw"]
        with self.assertRaises(ApprovalError):
            await m.review(self.hass,self.entry,"admin",self.eid,"color","blau")
        self.hass.services.async_call.assert_not_called()

    async def test_parameter_bound_and_state_attributes_changed(self):
        self.dimmable()
        reviewed=await m.review(self.hass,self.entry,"admin",self.eid,"brightness",40)
        self.pilot.enable("admin",reviewed)
        seq,_=self.pilot.begin(self.key)
        with self.assertRaises(ApprovalError):
            await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command("Stelle Example Light auf 50 Prozent Helligkeit"))
        await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command("Stelle Example Light auf 40 Prozent Helligkeit"))
        seq,pending=self.pilot.begin(self.key)
        self.state.attributes["brightness"]=200
        with self.assertRaises(ApprovalError):
            await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
        self.hass.services.async_call.assert_not_called()

    async def test_state_verification_rejects_bad_attributes(self):
        self.dimmable()
        self.assertFalse(m.matches(self.state,"brightness",40))
        self.state.attributes["brightness"]=True
        self.assertFalse(m.matches(self.state,"brightness",1))
        self.state.attributes["color_temp_kelvin"]=3000
        self.state.attributes["color_mode"]="hs"
        self.assertFalse(m.matches(self.state,"kelvin",3000))
        self.state.attributes["hs_color"]=(359,98)
        self.assertTrue(m.matches(self.state,"color","rot"))
        self.state.attributes["hs_color"]=(0,30)
        self.assertFalse(m.matches(self.state,"color","rot"))

    async def test_unverified_parameter_never_retried(self):
        self.dimmable()
        reviewed=await m.review(self.hass,self.entry,"admin",self.eid,"brightness",40)
        self.pilot.enable("admin",reviewed)
        seq,_=self.pilot.begin(self.key)
        await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command("Dimme Example Light auf 40 Prozent"))
        seq,pending=self.pilot.begin(self.key)
        self.hass.services.async_call.side_effect=None
        with patch.object(m.asyncio,"sleep",new_callable=AsyncMock):
            self.assertFalse(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()
        self.assertFalse(self.pilot.status()["armed"])


    def group_fixture(self):
        self.row.platform="group"
        self.row.device_id=None
        ids=["light.child_a","light.child_b","light.child_c"]
        self.state.attributes={"entity_id":ids.copy(),"supported_color_modes":["color_temp","xy"]}
        self.entry.options["approval_catalog"]["entity_permissions"][self.eid].update(
            group_members_expected=ids.copy(),group_members_do_not_inherit_permission=True)
        for i,mid in enumerate(ids):
            self.registry.entities[mid]=NS(entity_id=mid,name=f"Child {i}",original_name=None,aliases=[],
                platform="mqtt",device_id=f"device{i}",area_id="room",disabled_by=None)
            self.states[mid]=NS(entity_id=mid,name=f"Child {i}",state="off",last_changed="before",
                attributes={"supported_color_modes":["color_temp","xy"],"min_color_temp_kelvin":2000,
                            "max_color_temp_kelvin":6500,"brightness":255,"color_mode":"color_temp",
                            "color_temp_kelvin":3500})
            self.entry.options["approval_registry_bindings"][mid]="identity"
        self.registry.entities["light.outside"]=NS(entity_id="light.outside",name="Outside",original_name=None,aliases=[])
        self.states["light.outside"]=NS(entity_id="light.outside",name="Outside",state="off",attributes={})
        return ids

    def group_on(self,ids):
        self.state.state="on"
        for mid in ids:
            self.states[mid].state="on"

    async def group_challenge(self,op,value,phrase):
        reviewed=await m.review(self.hass,self.entry,"admin",self.eid,op,value)
        self.pilot.enable("admin",reviewed)
        seq,_=self.pilot.begin(self.key)
        await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command(phrase))
        self.hass.services.async_call.assert_not_called()
        return reviewed,self.pilot.begin(self.key)

    async def test_group_scope_without_inherited_entitlement(self):
        ids=self.group_fixture()
        reviewed,(seq,pending)=await self.group_challenge("on",None,"Schalte Example Light ein")
        self.assertEqual(reviewed.members,tuple(ids))
        self.assertIn("alle 3 Leuchten",m.question(reviewed,"de"))
        self.assertIn("all 3 lights",m.question(reviewed,"en"))
        with self.assertRaises(ApprovalError):
            await m.review(self.hass,self.entry,"admin",ids[0],"on")
        async def service(domain,action,data,**kwargs):
            self.assertEqual((domain,action,data),("light","turn_on",{"entity_id":ids}))
            for mid in ids:
                self.states[mid].state="on"
            # Aggregate state is deliberately stale.
        self.hass.services.async_call.side_effect=service
        self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()
        self.assertEqual(self.states["light.outside"].state,"off")
        self.assertFalse(self.pilot.status()["armed"])
        self.assertEqual(set(self.entry.options["approval_catalog"]["entity_permissions"]),{self.eid})

    async def test_group_parameter_fanout(self):
        ids=self.group_fixture()
        self.group_on(ids)
        async def service(domain,action,data,**kwargs):
            self.assertEqual((domain,action,data["entity_id"]),("light","turn_on",ids))
            for mid in ids:
                attrs=self.states[mid].attributes
                if "brightness_pct" in data:
                    attrs["brightness"]=round(data["brightness_pct"]*255/100)
                elif "color_temp_kelvin" in data:
                    attrs.update(color_mode="color_temp",color_temp_kelvin=data["color_temp_kelvin"])
                else:
                    self.assertIn("xy_color",data)
                    self.assertNotIn("hs_color",data)
                    attrs.update(color_mode="xy",xy_color=data["xy_color"])
        self.hass.services.async_call.side_effect=service
        with patch.object(m,"xy_target",return_value=(0.135,0.039)):
            for op,value,phrase,expected in (
                ("brightness",40,"Dimme Example Light auf 40 Prozent",{"brightness_pct":40}),
                ("kelvin",3000,"Stelle Example Light auf 3000 Kelvin",{"color_temp_kelvin":3000}),
                ("color","blau","Stelle Example Light auf blau",{"xy_color":(0.135,0.039)})):
                with self.subTest(op=op):
                    self.hass.services.async_call.reset_mock()
                    reviewed,(seq,pending)=await self.group_challenge(op,value,phrase)
                    self.assertEqual(reviewed.members,tuple(ids))
                    self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
                    self.hass.services.async_call.assert_awaited_once()
                    self.assertEqual(self.hass.services.async_call.await_args.args,("light","turn_on",{"entity_id":ids,**expected}))

    async def test_group_rejects_drift_and_conflicting_grants(self):
        ids=self.group_fixture()
        grants=self.entry.options["approval_catalog"]["entity_permissions"]
        for reason in ("membership","binding","unavailable","nested","platform","read_only","guard","room","ha_permission"):
            with self.subTest(reason=reason):
                mid=ids[1]
                row=self.registry.entities[mid]
                state=self.states[mid]
                bindings=self.entry.options["approval_registry_bindings"]
                if reason=="membership":
                    self.state.attributes["entity_id"].append("light.outside")
                elif reason=="binding":
                    bindings[mid]="old"
                elif reason=="unavailable":
                    state.state="unavailable"
                elif reason=="nested":
                    state.attributes["entity_id"]=["light.outside"]
                elif reason=="platform":
                    row.platform="switch_as_x"
                elif reason=="read_only":
                    grants[mid]={"area":"room","permission":"read"}
                elif reason=="guard":
                    grants[mid]={"area":"room","permission":"control","implementation_guard":"special"}
                elif reason=="room":
                    row.area_id="other"
                    bindings[mid]="old-area-identity"
                else:
                    self.user.permissions.check_entity=lambda eid,policy:eid!=mid or policy!="control"
                with self.assertRaises(ApprovalError):
                    await self.reviewed()
                self.state.attributes["entity_id"]=ids.copy()
                bindings[mid]="identity"
                state.state="off"
                state.attributes.pop("entity_id",None)
                row.platform="mqtt"
                row.area_id="room"
                grants.pop(mid,None)
                self.user.permissions.check_entity=lambda *args:True
        self.hass.services.async_call.assert_not_called()

    async def test_group_changed_before_confirmation(self):
        ids=self.group_fixture()
        self.group_on(ids)
        _,(seq,pending)=await self.group_challenge("brightness",40,"Dimme Example Light auf 40 Prozent")
        self.states[ids[2]].attributes["brightness"]=200
        with self.assertRaises(ApprovalError):
            await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
        self.hass.services.async_call.assert_not_called()

    async def test_group_rejects_partial_capabilities(self):
        ids=self.group_fixture()
        self.group_on(ids)
        self.states[ids[1]].state="off"
        with self.assertRaises(ApprovalError):
            await m.review(self.hass,self.entry,"admin",self.eid,"brightness",40)
        self.states[ids[1]].state="on"
        self.states[ids[1]].attributes["max_color_temp_kelvin"]=4000
        with self.assertRaises(ApprovalError):
            await m.review(self.hass,self.entry,"admin",self.eid,"kelvin",6000)
        self.states[ids[1]].attributes["supported_color_modes"]=["onoff"]
        with self.assertRaises(ApprovalError):
            await m.review(self.hass,self.entry,"admin",self.eid,"color","rot")
        self.hass.services.async_call.assert_not_called()

    async def test_group_partial_execution_not_verified_or_retried(self):
        ids=self.group_fixture()
        _,(seq,pending)=await self.group_challenge("on",None,"Schalte Example Light ein")
        async def partial(*args,**kwargs):
            self.state.state="on"
            self.states[ids[0]].state="on"
        self.hass.services.async_call.side_effect=partial
        with patch.object(m.asyncio,"sleep",new_callable=AsyncMock):
            self.assertFalse(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()
        self.assertEqual(self.states[ids[2]].state,"off")
        self.assertFalse(self.pilot.status()["armed"])

    async def test_xy_state_matches_native_mode(self):
        self.dimmable()
        self.state.attributes.update(supported_color_modes=["xy"],color_mode="xy",xy_color=(0.14,0.04))
        with patch.object(m,"xy_target",return_value=(0.135,0.039)):
            self.assertTrue(m.matches(self.state,"color","blau"))
            self.state.attributes["xy_color"]=(0.64,0.33)
            self.assertFalse(m.matches(self.state,"color","blau"))
            self.state.attributes["xy_color"]=(0.99,0.99)
            self.assertFalse(m.matches(self.state,"color","blau"))
        self.assertEqual(m.color_mode(self.state),"xy")

    async def test_numbered_label_and_raw_identifier(self):
        self.state.name="1. Example Light"
        reviewed=await self.reviewed()
        self.assertEqual(m.command(m.phrases(reviewed)[0]),("1. example light","on"))
        self.state.name="light.example"
        with self.assertRaises(ApprovalError):
            await self.reviewed()


    async def extended_action(self,op,value,phrase,expected,transition=None):
        reviewed=await m.review(self.hass,self.entry,"admin",self.eid,op,value,transition)
        self.pilot.enable("admin",reviewed)
        seq,_=self.pilot.begin(self.key)
        self.assertEqual(await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command(phrase)),reviewed)
        seq,pending=self.pilot.begin(self.key)
        self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()
        self.assertEqual(self.hass.services.async_call.await_args.args,("light","turn_off" if reviewed.effective_operation=="off" else "turn_on",{"entity_id":self.eid,**expected}))

    async def test_native_rgb_values_and_named_colors(self):
        self.dimmable()
        self.state.attributes["supported_color_modes"]=["rgb"]
        await self.extended_action("rgb","128,64,0","Stelle Example Light auf RGB 128,64,0",{"rgb_color":(255,128,0)})
        self.assertEqual(settings.canonical("color","purple"),"lila")
        self.assertEqual(m.command("Stelle Example Light auf warmweiß"),("example light","kelvin",2700))
        self.assertEqual(m.command("Stelle Example Light auf türkis"),("example light","color","türkis"))
        for value in ("256,1,1","0,0,0","1,2,-3","1,2,3,4"):
            with self.assertRaises(ApprovalError):
                settings.canonical("rgb",value)

    async def test_off_light_accepts_only_reviewed_absolute_brightness(self):
        self.state.state = "off"
        self.state.attributes.update(supported_color_modes=["brightness"], brightness=100)
        self.entry.options[regular.KEY] = regular.build(
            self.hass, regular.options_for(self.entry), self.user,
            {self.eid: ["on", "brightness", "brightness_step"]})
        result = await m.review(self.hass, self.entry, "admin", self.eid, "brightness", 50, regular=True)
        self.assertEqual(result.leaf_plan[0][1], (("brightness", 50),))
        for op, value in (("brightness_step", 15), ("brightness", 50)):
            with self.assertRaises(ApprovalError):
                await m.review(self.hass, self.entry, "admin", self.eid, op, value,
                               regular=True, allow_absolute_wake=False)
        self.entry.options[regular.KEY]["targets"][self.eid].remove("on")
        with self.assertRaises(ApprovalError):
            await m.review(self.hass, self.entry, "admin", self.eid, "brightness", 50, regular=True)
        self.hass.services.async_call.assert_not_called()

    async def test_relative_and_transition(self):
        self.dimmable()
        self.state.attributes.update(brightness=102,supported_features=32)
        await self.extended_action("brightness_step",15,"Mache Example Light um 15 Prozent heller mit Übergang 2 Sekunden",
                                  {"brightness_pct":55,"transition":2},2)
        self.assertEqual(self.state.attributes["brightness"],140)

    async def test_toggle(self):
        self.dimmable()
        await self.extended_action("toggle",None,"Schalte Example Light um",{})

    async def test_named_effect(self):
        self.dimmable()
        self.state.attributes.update(supported_features=4,effect_list=["Warm Waves","Bloom"])
        await self.extended_action("effect","Warm Waves","Stelle Example Light auf Effekt warm waves",{"effect":"Warm Waves"})

    def test_spoken_effect_variants(self):
        for phrase,value in (
            ("Stelle indirekt Wohnzimmer auf den Effekt Breathe.","breathe"),
            ("Stelle indirekt Wohnzimmer auf Effekt Color Loop.","color loop"),
            ("Bitte setze indirekt Wohnzimmer auf den Effekt Pulsieren.","pulsieren"),
            ("Stelle indirekt Wohnzimmer auf Effekt Farbwechsel.","farbwechsel"),
            ("Set indirekt Wohnzimmer to the effect Color Loop.","color loop"),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(m.command(phrase),("indirekt wohnzimmer","effect",value))
        for phrase in ("Was ist der Effekt Breathe?",
                       "Stelle indirekt Wohnzimmer auf den Effekt Breathe und ausschalten",
                       "Stelle indirekt Wohnzimmer nicht auf den Effekt Breathe"):
            parsed=m.command(phrase)
            # Negated or compound targets cannot resolve to the exact approved light.
            self.assertTrue(parsed is None or parsed[0]!="indirekt wohnzimmer")
        state=NS(attributes={"supported_features":4,"effect_list":list(set(settings.EFFECT_ALIASES.values()))})
        for alias,native in settings.EFFECT_ALIASES.items():
            self.assertEqual(settings.effect_name(state,alias),native)
        self.assertIsNone(settings.effect_name(state,"pre"))
        state.attributes["effect_list"]=["colorloop","Color Loop"]
        self.assertEqual(settings.effect_name(state,"color loop"),"Color Loop")
        state.attributes["effect_list"]=["breathe","BREATHE"]
        self.assertIsNone(settings.effect_name(state,"pulsieren"))

    async def test_spoken_effect_regular_group_confirmed(self):
        ids=self.group_fixture()
        self.group_on(ids)
        for mid in ids:
            self.states[mid].attributes.update(supported_features=4,effect_list=["breathe","colorloop"],effect=None)
        self.entry.options[regular.KEY]=regular.build(self.hass,m.DEFAULTS|self.entry.options,self.user,
            {self.eid:["effect"]},confirmation_required=False)
        self.pilot.begin(self.key)
        reviewed=await regular.prepare_regular(self.hass,self.entry,self.pilot,self.key,self.pilot.seq,
            m.command("Stelle Example Light auf den Effekt Pulsieren"))
        self.assertTrue(regular.requires_confirmation(m.DEFAULTS|self.entry.options,"admin",reviewed))
        self.assertEqual(reviewed.effect,"breathe")
        self.hass.services.async_call.assert_not_called()
        async def service(domain,action,data,**kwargs):
            self.assertEqual((domain,action,data),("light","turn_on",{"entity_id":ids,"effect":"breathe"}))
            for mid in ids:
                self.states[mid].attributes["effect"]="breathe"
        self.hass.services.async_call.side_effect=service
        seq,pending=self.pilot.begin(self.key)
        self.assertIs(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")),m.ExecutionResult.VERIFIED)
        self.hass.services.async_call.assert_awaited_once()

    async def test_spoken_effect_unsupported_and_mixed_rejected(self):
        ids=self.group_fixture()
        self.group_on(ids)
        for mid in ids:
            self.states[mid].attributes.update(supported_features=4,effect_list=["breathe","colorloop"])
        self.entry.options[regular.KEY]=regular.build(self.hass,m.DEFAULTS|self.entry.options,self.user,
            {self.eid:["effect"]},confirmation_required=False)
        for phrase in ("Stelle Example Light auf Effekt Pre","Stelle Example Light auf den Effekt Pulsieren"):
            self.pilot.begin(self.key)
            if "Pulsieren" in phrase:
                self.states[ids[0]].attributes["effect_list"]=["Pulsieren","colorloop"]
            with self.assertRaises(settings.EffectUnavailable):
                await regular.prepare_regular(self.hass,self.entry,self.pilot,self.key,self.pilot.seq,m.command(phrase))
            self.assertFalse(self.pilot.status()["confirmation_pending"])
        self.hass.services.async_call.assert_not_called()

    async def test_effect_missing_report_is_sent_not_verified(self):
        for report,expected in ((None,m.ExecutionResult.SENT),("Other",m.ExecutionResult.UNVERIFIED),("Bloom",m.ExecutionResult.VERIFIED)):
            with self.subTest(report=report):
                self.dimmable()
                self.state.attributes.update(supported_features=4,effect_list=["Bloom","Other"],effect=None)
                self.hass.services.async_call.reset_mock()
                async def service(*args,**kwargs):
                    self.state.attributes["effect"]=report
                self.hass.services.async_call.side_effect=service
                reviewed=await m.review(self.hass,self.entry,"admin",self.eid,"effect","Bloom")
                self.pilot.enable("admin",reviewed)
                seq,_=self.pilot.begin(self.key)
                await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command("Stelle Example Light auf Effekt bloom"))
                seq,pending=self.pilot.begin(self.key)
                with patch.object(m.asyncio,"sleep",new_callable=AsyncMock):
                    result=await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
                self.assertIs(result,expected)
                self.hass.services.async_call.assert_awaited_once()

    async def test_group_effect_missing_report_and_unavailable(self):
        for unavailable,expected in ((False,m.ExecutionResult.SENT),(True,m.ExecutionResult.UNVERIFIED)):
            with self.subTest(unavailable=unavailable):
                ids=self.group_fixture()
                self.group_on(ids)
                for mid in ids:
                    self.states[mid].attributes.update(supported_features=4,effect_list=["Bloom"],effect=None)
                self.hass.services.async_call.reset_mock()
                async def service(*args,**kwargs):
                    self.states[ids[0]].attributes["effect"]="Bloom"
                    if unavailable:
                        self.states[ids[1]].state="unavailable"
                self.hass.services.async_call.side_effect=service
                _,(seq,pending)=await self.group_challenge("effect","Bloom","Stelle Example Light auf Effekt bloom")
                with patch.object(m.asyncio,"sleep",new_callable=AsyncMock):
                    result=await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
                self.assertIs(result,expected)
                self.hass.services.async_call.assert_awaited_once()

    async def test_flash_never_claims_verified(self):
        self.dimmable()
        self.state.attributes["supported_features"]=8
        reviewed=await m.review(self.hass,self.entry,"admin",self.eid,"flash","short")
        self.pilot.enable("admin",reviewed)
        seq,_=self.pilot.begin(self.key)
        await m.prepare(self.hass,self.entry,self.pilot,self.key,seq,m.command("Lasse Example Light kurz blinken"))
        self.assertIn("Achtung",m.question(reviewed,"de"))
        seq,pending=self.pilot.begin(self.key)
        self.assertIs(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")),m.ExecutionResult.SENT)
        self.hass.services.async_call.assert_awaited_once()
        self.assertEqual(self.hass.services.async_call.await_args.args,("light","turn_on",{"entity_id":self.eid,"flash":"short"}))

    async def test_extended_capability_denials(self):
        self.dimmable()
        for op,value,transition in (("effect","bloom",None),("flash","short",None),
                                    ("brightness",40,3),("brightness",40,11),("brightness_step",101,None)):
            with self.subTest(op=op),self.assertRaises(ApprovalError):
                await m.review(self.hass,self.entry,"admin",self.eid,op,value,transition)
        self.state.attributes.update(supported_features=4,effect_list=["Bloom","BLOOM"])
        with self.assertRaises(ApprovalError):
            await m.review(self.hass,self.entry,"admin",self.eid,"effect","bloom")
        self.hass.services.async_call.assert_not_called()

    async def test_regular_explicit_profile_no_manual_arm_and_confirm(self):
        self.dimmable()
        seq,_=self.pilot.begin(self.key)
        with self.assertRaises(ApprovalError):
            await regular.prepare_regular(self.hass,self.entry,self.pilot,self.key,self.pilot.seq,("example light","brightness",40))
        policy=regular.build(self.hass,m.DEFAULTS|self.entry.options,self.user,{self.eid:["brightness"]})
        self.entry.options[regular.KEY]=policy
        self.assertTrue(regular.status(m.DEFAULTS|self.entry.options)["enabled"])
        seq,_=self.pilot.begin(self.key)
        with self.assertRaises(ApprovalError):
            await regular.prepare_regular(self.hass,self.entry,self.pilot,self.key,self.pilot.seq,("example light","off"))
        with self.assertRaises(ApprovalError):
            await regular.prepare_regular(self.hass,self.entry,self.pilot,self.key,self.pilot.seq,("example light","brightness",40,2))
        with self.assertRaises(ApprovalError):
            await regular.prepare_regular(self.hass,self.entry,self.pilot,("other","session","device"),self.pilot.seq,("example light","brightness",40))
        reviewed=await regular.prepare_regular(self.hass,self.entry,self.pilot,self.key,self.pilot.seq,("example light","brightness",40))
        self.assertEqual(reviewed.value,40)
        self.hass.services.async_call.assert_not_called()
        seq,pending=self.pilot.begin(self.key)
        self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()
        self.assertFalse(self.pilot.status()["armed"])

    async def test_regular_profile_rejects_flash_and_unlisted_members(self):
        ids=self.group_fixture()
        options=m.DEFAULTS|self.entry.options
        for targets in ({self.eid:["flash"]},{ids[0]:["on"]},{self.eid:["unknown"]},{self.eid:["on","on"]}):
            with self.assertRaises(ApprovalError):
                regular.build(self.hass,options,self.user,targets)
        self.entry.options[regular.KEY]=regular.build(self.hass,options,self.user,{self.eid:["on","off"]})
        self.entry.options["approval_registry_bindings"]["light.outside"]="new"
        self.assertFalse(regular.status(m.DEFAULTS|self.entry.options)["enabled"])

    async def test_regular_revocation_after_challenge(self):
        self.dimmable()
        self.entry.options[regular.KEY]=regular.build(self.hass,m.DEFAULTS|self.entry.options,self.user,{self.eid:["brightness"]})
        self.pilot.begin(self.key)
        await regular.prepare_regular(self.hass,self.entry,self.pilot,self.key,self.pilot.seq,("example light","brightness",40))
        seq,pending=self.pilot.begin(self.key)
        self.entry.options.pop(regular.KEY)
        with self.assertRaises(ApprovalError):
            await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
        self.hass.services.async_call.assert_not_called()


    def relay_fixture(self):
        source="switch.relay"
        self.row.platform="switch_as_x"
        self.row.config_entry_id="wrapper-entry"
        self.state.attributes={"supported_color_modes":["onoff"]}
        self.registry.entities[source]=NS(entity_id=source,platform="shelly",device_id="device",area_id="room",disabled_by=None)
        self.states[source]=NS(entity_id=source,name="Relay",state="off",attributes={},last_changed="before")
        # async_all("light") excludes source relay.
        self.hass.states.async_all=lambda domain:[s for s in self.states.values() if s.entity_id.startswith(domain+".")]
        entry=NS(domain="switch_as_x",state=NS(value="loaded"),data={},options={"entity_id":source,"invert":False,"target_domain":"light"})
        self.hass.config_entries=NS(async_get_entry=lambda eid:entry if eid=="wrapper-entry" else None)
        return source,entry

    async def test_wrapper_explicit_binding_only_and_exact_service(self):
        source,entry=self.relay_fixture()
        options=m.DEFAULTS|self.entry.options
        with self.assertRaises(ApprovalError):
            await self.reviewed()
        reviewed=wrappers.review(self.hass,options,self.user,self.eid)
        self.assertEqual(reviewed["source"],source)
        self.entry.options[wrappers.KEY]={self.eid:reviewed}
        await self.challenge()
        seq,pending=self.pilot.begin(self.key)
        async def service(domain,action,data,**kwargs):
            self.assertEqual((domain,action,data),("switch","turn_on",{"entity_id":source}))
            self.states[source].state="on"
            self.state.state="on"
        self.hass.services.async_call.side_effect=service
        self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()
        with self.assertRaises(ApprovalError):
            await m.review(self.hass,self.entry,"admin",source,"off")
        self.assertNotIn(source,self.entry.options["approval_catalog"]["entity_permissions"])

    async def test_wrapper_drift_and_conflicting_permission(self):
        source,entry=self.relay_fixture()
        self.entry.options[wrappers.KEY]={self.eid:wrappers.review(self.hass,m.DEFAULTS|self.entry.options,self.user,self.eid)}
        await self.challenge()
        seq,pending=self.pilot.begin(self.key)
        entry.options["invert"]=True
        with self.assertRaises(ApprovalError):
            await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
        self.pilot.clear()
        entry.options["invert"]=False
        self.states[source].state="on"
        with self.assertRaises(ApprovalError):
            await self.reviewed()
        self.states[source].state="off"
        self.user.permissions.check_entity=lambda eid,policy:eid!=source or policy!="control"
        with self.assertRaises(ApprovalError):
            await self.reviewed()
        self.hass.services.async_call.assert_not_called()

    async def test_reolink_light_only(self):
        self.row.platform="reolink"
        self.state.state="on"
        self.state.attributes={"supported_color_modes":["brightness"],"brightness":255}
        await self.extended_action("brightness",40,"Dimme Example Light auf 40 Prozent",{"brightness_pct":40})
        with self.assertRaises(ApprovalError):
            await m.review(self.hass,self.entry,"admin",self.eid,"effect","blink")

    async def test_regular_inventory_and_exact_alias(self):
        self.dimmable()
        self.row.aliases=["Reading Lamp"]
        self.state.attributes.update(supported_features=36,effect_list=["Bloom"])
        rows=regular.inventory(self.hass,m.DEFAULTS|self.entry.options,self.user)
        self.assertEqual(len(rows),1)
        self.assertEqual(set(rows[0]["operations"]),{"on","off","toggle","brightness","brightness_step","kelvin","color","rgb","effect","transition"})
        self.assertEqual(rows[0]["effects"],["Bloom"])
        self.assertEqual(rows[0]["kelvin"],[2000,6500])
        self.entry.options[regular.KEY]=regular.build(self.hass,m.DEFAULTS|self.entry.options,self.user,{self.eid:["brightness"]})
        self.pilot.begin(self.key)
        parsed=m.command("Dimme die Reading Lamp auf 40%")
        reviewed=await regular.prepare_regular(self.hass,self.entry,self.pilot,self.key,self.pilot.seq,parsed)
        self.assertEqual(reviewed.entity,self.eid)
        self.hass.services.async_call.assert_not_called()
        self.pilot.clear()
        self.registry.entities["light.duplicate"]=NS(entity_id="light.duplicate",name="Reading Lamp",original_name=None,aliases=[])
        self.assertIsNone(regular.resolve_label(self.hass,"reading lamp"))


    async def test_combined_parameters_single_service(self):
        self.dimmable()
        phrase="Stelle Example Light auf 40 Prozent und warmweiß"
        self.assertEqual(m.command(phrase),("example light","combined","40;kelvin;2700"))
        await self.extended_action("combined","40;kelvin;2700",phrase,{"brightness_pct":40,"color_temp_kelvin":2700})

    async def test_combined_requires_each_permission(self):
        self.dimmable()
        self.entry.options[regular.KEY]=regular.build(self.hass,m.DEFAULTS|self.entry.options,self.user,{self.eid:["brightness"]})
        self.pilot.begin(self.key)
        with self.assertRaises(ApprovalError):
            await regular.prepare_regular(self.hass,self.entry,self.pilot,self.key,self.pilot.seq,m.command("Stelle Example Light auf 40 Prozent und warmweiß"))
        self.hass.services.async_call.assert_not_called()

    async def test_mixed_group_relative_values(self):
        ids=self.group_fixture()
        self.group_on(ids)
        self.states[ids[0]].attributes["brightness"]=51
        self.states[ids[1]].attributes["brightness"]=102
        self.states[ids[2]].attributes["brightness"]=153
        reviewed,(seq,pending)=await self.group_challenge("brightness_step",10,"Mache Example Light um 10 Prozent heller")
        self.assertEqual([x[1] for x in reviewed.leaf_plan],[(("brightness",30),),(("brightness",50),),(("brightness",70),)])
        async def service(domain,action,data,**kwargs):
            self.assertEqual((domain,action),("light","turn_on"))
            for mid in data["entity_id"]:
                self.states[mid].attributes["brightness"]=round(data["brightness_pct"]*255/100)
        self.hass.services.async_call.side_effect=service
        self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.assertEqual(self.hass.services.async_call.await_count,3)
        self.assertEqual([self.states[mid].attributes["brightness"] for mid in ids],[76,128,178])

    async def test_mixed_group_stops_after_drift(self):
        ids=self.group_fixture()
        self.group_on(ids)
        self.states[ids[0]].attributes["brightness"]=51
        self.states[ids[1]].attributes["brightness"]=102
        reviewed,(seq,pending)=await self.group_challenge("brightness_step",10,"Mache Example Light um 10 Prozent heller")
        async def service(domain,action,data,**kwargs):
            self.states[ids[1]].attributes["brightness"]=111
        self.hass.services.async_call.side_effect=service
        self.assertFalse(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.hass.services.async_call.assert_awaited_once()

    async def test_mixed_group_native_color_modes(self):
        ids=self.group_fixture()
        self.group_on(ids)
        self.states[ids[1]].attributes["supported_color_modes"]=["hs","color_temp"]
        self.states[ids[2]].attributes["supported_color_modes"]=["rgb","color_temp"]
        async def service(domain,action,data,**kwargs):
            for mid in data["entity_id"]:
                attrs=self.states[mid].attributes
                for mode in ("xy","hs","rgb"):
                    if mode+"_color" in data:
                        attrs.update(color_mode=mode)
                        attrs[mode+"_color"]=data[mode+"_color"]
        self.hass.services.async_call.side_effect=service
        with patch.object(m,"xy_target",return_value=(0.7,0.3)):
            reviewed,(seq,pending)=await self.group_challenge("color","rot","Stelle Example Light auf rot")
            self.assertEqual([x[2] for x in reviewed.leaf_plan],["xy","hs","rgb"])
            self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin")))
        self.assertEqual(self.hass.services.async_call.await_count,3)

    async def test_lightener_curves_and_config_change(self):
        ids=self.group_fixture()
        self.group_on(ids)
        self.row.platform="lightener"
        self.row.config_entry_id="curve-entry"
        config=NS(domain="lightener",version=2,state=NS(value="loaded"),
            data={"entities":{mid:{"brightness":{"1":1,"100":100}} for mid in ids}})
        config.data["entities"][ids[0]]["brightness"]={"1":0,"40":0,"100":100}
        config.data["entities"][ids[1]]["brightness"]={"1":1,"40":20,"100":100}
        self.hass.config_entries=NS(async_get_entry=lambda eid:config)
        with patch.object(m.curves,"translated",side_effect=[0,50,0,50,0,50,0,50]):
            reviewed,(seq,pending)=await self.group_challenge("brightness",40,"Dimme Example Light auf 40 Prozent")
            self.assertEqual([x[1] for x in reviewed.leaf_plan],[(("off",None),),(("brightness_raw",50),),(("brightness",40),)])
            config.data["entities"][ids[0]]["brightness"]["40"]=10
            with self.assertRaises(ApprovalError):
                await m.execute_confirmed(self.hass,self.entry,self.pilot,self.key,seq,pending,NS(user_id="admin"))
        self.hass.services.async_call.assert_not_called()

    async def test_explicit_family_profile_and_confirmation_policy(self):
        self.dimmable()
        member=NS(id="member",is_admin=False,is_active=True,permissions=NS(check_entity=lambda eid,p:True))
        self.hass.auth.async_get_user.side_effect=lambda uid:{"admin":self.user,"member":member}.get(uid)
        opts=m.DEFAULTS|self.entry.options
        profile=regular.build(self.hass,opts,member,{self.eid:["brightness"]},delegated=True,confirmation_required=False)
        regular.store_profile(self.entry.options,"member",profile)
        key=("member","family-session","device")
        self.pilot.begin(key)
        reviewed=await regular.prepare_regular(self.hass,self.entry,self.pilot,key,self.pilot.seq,("example light","brightness",40))
        self.assertFalse(regular.requires_confirmation(m.DEFAULTS|self.entry.options,"member",reviewed))
        self.hass.services.async_call.assert_not_called()
        seq,pending=self.pilot.begin(key)
        self.assertTrue(await m.execute_confirmed(self.hass,self.entry,self.pilot,key,seq,pending,NS(user_id="member")))
        self.assertIsNone(regular.active_policy(m.DEFAULTS|self.entry.options,"unknown"))
        self.hass.services.async_call.assert_awaited_once()

    async def test_family_cannot_use_unarmed_admin_pilot(self):
        self.dimmable()
        member=NS(id="member",is_admin=False,is_active=True,permissions=NS(check_entity=lambda eid,p:True))
        self.hass.auth.async_get_user.side_effect=lambda uid:member
        with self.assertRaises(ApprovalError):
            await m.review(self.hass,self.entry,"member",self.eid,"brightness",40)
        self.hass.services.async_call.assert_not_called()

    async def test_native_rgbw_channel_values(self):
        self.dimmable()
        self.state.attributes["supported_color_modes"]=["rgbw"]
        async def service(domain,action,data,**kwargs):
            self.state.attributes.update(color_mode="rgbw",rgbw_color=data["rgbw_color"])
        self.hass.services.async_call.side_effect=service
        await self.extended_action("rgbw","12,34,56,78","Stelle Example Light auf RGBW 12,34,56,78",{"rgbw_color":(12,34,56,78)})


    async def test_explicit_cross_room_group(self):
        ids=self.group_fixture()
        self.registry.entities[ids[0]].area_id="other-room"
        self.entry.options["approval_catalog"]["entity_permissions"][ids[0]]={"area":"other-room","permission":"control"}
        reviewed=await self.reviewed()
        self.assertEqual(reviewed.members,tuple(ids))
        self.hass.services.async_call.assert_not_called()


    async def test_explicit_power_on_with_combined_parameters(self):
        self.dimmable()
        self.state.state="off"
        self.state.attributes.pop("brightness")
        phrase="Schalte Example Light mit 40 Prozent und warmweiß ein"
        self.assertEqual(m.command(phrase),("example light","on_settings","combined;40;kelvin;2700"))
        self.assertEqual(m.command("Turn Example Light on with 40 percent and warm white"),("example light","on_settings","combined;40;kelvin;2700"))
        await self.extended_action("on_settings","combined;40;kelvin;2700",phrase,{"brightness_pct":40,"color_temp_kelvin":2700})

    async def test_lightener_mapped_off_member_can_recover(self):
        ids=self.group_fixture()
        self.group_on(ids)
        self.row.platform="lightener"
        self.row.config_entry_id="curve-entry"
        self.state.attributes["brightness"]=51
        self.states[ids[0]].state="off"
        self.states[ids[0]].attributes.pop("brightness")
        cfg=NS(domain="lightener",version=2,state=NS(value="loaded"),
            data={"entities":{mid:{"brightness":{"1":1,"100":100}} for mid in ids}})
        cfg.data["entities"][ids[0]]["brightness"]={"1":0,"20":0,"100":100}
        self.hass.config_entries=NS(async_get_entry=lambda eid:cfg)
        with patch.object(m.curves,"translated_raw",return_value=0),patch.object(m.curves,"translated",return_value=100):
            reviewed=await m.review(self.hass,self.entry,"admin",self.eid,"brightness",60)
            self.assertEqual(reviewed.leaf_plan[0][1],(("brightness_raw",100),))
        self.hass.services.async_call.assert_not_called()
