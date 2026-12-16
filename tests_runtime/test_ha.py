"""Smoke tests in the official HA runtime, with fake devices and no network calls."""
import unittest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from homeassistant.core import Context, State
from custom_components.nova_assistant import config_flow, conversation, panel, executor
from custom_components.nova_assistant.const import DEFAULTS
from custom_components.nova_assistant.core import parse_rules, Invalid

class HATest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass=MagicMock()
        self.hass.config_entries.async_entries.return_value=[]
        self.user=MagicMock(is_active=True)
        self.user.permissions.check_entity.return_value=True
        self.hass.auth.async_get_user=AsyncMock(return_value=self.user)
        self.hass.services.async_call=AsyncMock()
        self.context=Context(user_id="test-user")
        self.opts={**DEFAULTS,"exposure":"nova"}
        self.states={}
        self.hass.states.get.side_effect=self.states.get
    def r(self,**kw):
        return parse_rules([{"id":"test","label":"Test","entities":["sensor.power"],**kw}])[0]
    async def test_sidebar_does_not_replace_native_options(self):
        self.hass.http.async_register_static_paths=AsyncMock()
        with patch.object(panel,"async_get_integration",new=AsyncMock(return_value=MagicMock(version="0.1.25"))), patch.object(panel.panel_custom,"async_register_panel",new=AsyncMock()) as register, patch.object(panel.websocket_api,"async_register_command"):
            await panel.async_setup_panel(self.hass)
        kwargs=register.call_args.kwargs
        self.assertEqual(kwargs["frontend_url_path"],"nova-assistant")
        self.assertTrue(kwargs["require_admin"])
        self.assertNotIn("config_panel_domain",kwargs)

    async def test_real_state_read(self):
        self.states["sensor.power"]=State("sensor.power","123.45",{"unit_of_measurement":"W"})
        self.assertEqual(await executor.execute(self.hass,self.context,self.r(),None,self.opts,"power","en"),"Test: 123.5 W.")
        self.hass.services.async_call.assert_not_called()
    async def test_no_anonymous_or_denied(self):
        self.assertFalse(await executor.allowed(self.hass,Context(),self.r(),self.opts))
        self.user.permissions.check_entity.return_value=False
        with self.assertRaises(Invalid):
            await executor.execute(self.hass,self.context,self.r(),None,self.opts,"power","en")
    async def test_exposure(self):
        with patch.object(executor,"async_should_expose",return_value=False):
            self.assertFalse(await executor.allowed(self.hass,self.context,self.r(),{**self.opts,"exposure":"assist"}))
    async def test_units(self):
        rule=self.r(operation="balance",entities=["sensor.grid","sensor.pv","sensor.export"])
        for eid,value,unit in zip(rule.entities,[100,50,5],["W","kW","W"]):
            self.states[eid]=State(eid,str(value),{"unit_of_measurement":unit})
        with self.assertRaises(Invalid):
            await executor.execute(self.hass,self.context,rule,None,self.opts,"power","en")
    async def test_device_disabled_by_default(self):
        rule=self.r(operation="on",entities=["light.test"],commands=["turn test on"])
        self.states["light.test"]=State("light.test","off")
        with self.assertRaises(Invalid):
            await executor.execute(self.hass,self.context,rule,None,self.opts,"turn test on","en")
        self.hass.services.async_call.assert_not_called()
    async def test_device_verified(self):
        rule=self.r(operation="on",entities=["light.test"],commands=["turn test on"])
        self.states["light.test"]=State("light.test","off")
        async def change(*args,**kwargs):
            self.states["light.test"]=State("light.test","on")
        self.hass.services.async_call.side_effect=change
        result=await executor.execute(self.hass,self.context,rule,None,{**self.opts,"allow_control":True},"turn test on","en")
        self.assertIn("verified",result)
        self.hass.services.async_call.assert_awaited_once()
        self.assertEqual(self.hass.services.async_call.call_args.kwargs["context"],self.context)
    async def test_relative_dimming(self):
        rule=self.r(operation="dim_relative",entities=["light.test"],factor=-10,commands=["dim test down"])
        self.states["light.test"]=State("light.test","on",{"brightness":128})
        async def change(*args,**kwargs):
            self.states["light.test"]=State("light.test","on",{"brightness":102})
        self.hass.services.async_call.side_effect=change
        result=await executor.execute(self.hass,self.context,rule,None,{**self.opts,"allow_control":True},"dim test down","en")
        self.assertIn("verified",result)
        self.assertEqual(self.hass.services.async_call.call_args.args[2]["brightness_pct"],40)
    async def test_timer(self):
        rule=self.r(operation="timer_start",entities=["timer.test"],factor=60,commands=["start test for {value} minutes"])
        self.states["timer.test"]=State("timer.test","idle")
        async def change(*args,**kwargs):
            self.states["timer.test"]=State("timer.test","active",{"duration":"0:05:00"})
        self.hass.services.async_call.side_effect=change
        result=await executor.execute(self.hass,self.context,rule,5,{**self.opts,"allow_control":True},"start test for 5 minutes","en")
        self.assertIn("verified",result)
        self.assertEqual(self.hass.services.async_call.call_args.args[2]["duration"],"0:05:00")
    async def test_todo(self):
        rule=self.r(operation="todo_add",entities=["todo.test"],commands=["add {text} to shopping"])
        self.states["todo.test"]=State("todo.test","0")
        self.hass.services.async_call.side_effect=[{"todo.test":{"items":[]}},None,{"todo.test":{"items":[{"summary":"milk"}]}}]
        result=await executor.execute(self.hass,self.context,rule,"milk",{**self.opts,"allow_control":True},"add milk to shopping","en")
        self.assertIn("Item verified",result)
        self.assertEqual(self.hass.services.async_call.call_args_list[1].args[2]["item"],"milk")
    async def test_user_allowlist(self):
        self.user.id="other"
        rule=self.r(users=["permitted"])
        self.assertFalse(await executor.allowed(self.hass,self.context,rule,self.opts))
    async def test_stale(self):
        from datetime import timedelta
        from homeassistant.util import dt as dt_util
        self.states["sensor.power"]=State("sensor.power","100",{"unit_of_measurement":"W"},last_updated=dt_util.utcnow()-timedelta(minutes=10))
        with self.assertRaises(Invalid):
            await executor.execute(self.hass,self.context,self.r(max_age=60),None,self.opts,"power","en")
    async def test_routine_requires_admin_opt_in_and_verified_change(self):
        self.user.is_admin=True
        rule=self.r(operation="routine",entities=["script.test","light.test"],commands=["start test routine"],verify_states=["on"])
        self.states.update({"script.test":State("script.test","off"),"light.test":State("light.test","off")})
        opts={**self.opts,"allow_control":True}
        with self.assertRaises(Invalid):
            await executor.execute(self.hass,self.context,rule,None,opts,"start test routine","en")
        self.hass.services.async_call.assert_not_called()
        async def change(*args,**kwargs):
            self.states["light.test"]=State("light.test","on")
        self.hass.services.async_call.side_effect=change
        opts["allow_routines"]=True
        result=await executor.execute(self.hass,self.context,rule,None,opts,"start test routine","en")
        self.assertIn("verified",result)
        self.assertEqual(self.hass.services.async_call.call_args.args[:2],("script","turn_on"))
        result=await executor.execute(self.hass,self.context,rule,None,opts,"start test routine","en")
        self.assertIn("not repeated",result)
        self.hass.services.async_call.assert_awaited_once()
        self.user.is_admin=False
        self.assertFalse(await executor.allowed(self.hass,self.context,rule,opts))
    async def test_frigate_permission_and_explicit_camera(self):
        rule=self.r(operation="frigate_events",entities=["camera.test"],camera_name="test_camera")
        self.user.is_admin=False
        opts={**self.opts,"frigate_url":"http://localhost:5000"}
        self.assertFalse(await executor.allowed(self.hass,self.context,rule,opts))
        self.user.is_admin=True
        self.assertTrue(await executor.allowed(self.hass,self.context,rule,opts))
        with self.assertRaises(Invalid):
            self.r(operation="frigate_events",entities=["camera.test"],camera_name="all")
    async def test_confirmation_bypass_only_ordinary_controls(self):
        from custom_components.nova_assistant.confirmation import Pending,question
        rule=self.r(operation="on",entities=["light.test"],commands=["turn test on"])
        self.states["light.test"]=State("light.test","off",{"friendly_name":"Test light"})
        opts={**self.opts,"allow_control":True}
        pending=Pending()
        key=("test-user","session","device")
        self.assertIn("Test light",question(self.hass,rule,None,"en"))
        pending.set(key,rule,None)
        self.assertIsNone(pending.pop(("other-user","session","device")))
        self.assertEqual(pending.pop(key),(rule,None))
        self.assertIsNone(pending.pop(key))
        async def change(*args,**kwargs):
            self.states["light.test"]=State("light.test","on")
        self.hass.services.async_call.side_effect=change
        with self.assertRaises(Invalid):
            await executor.execute(self.hass,self.context,rule,None,opts,"yes","en")
        self.assertIn("verified",await executor.execute(self.hass,self.context,rule,None,opts,"yes","en",confirmed=True))
        self.hass.services.async_call.assert_awaited_once()
    def test_registry_alias_sentinel(self):
        from enum import Enum
        class ComputedNameType(Enum):
            NAME="computed_name"
        row=MagicMock()
        row.aliases={ComputedNameType.NAME,"Wohnzimmer","Esstisch",None,""}
        self.assertEqual(panel.explicit_aliases(row),["Esstisch","Wohnzimmer"])
        row.aliases=None
        self.assertEqual(panel.explicit_aliases(row),[])
        self.assertEqual(panel.explicit_aliases(None),[])
    def test_native_config_schema(self):
        self.assertEqual(config_flow.fields(DEFAULTS)({})["context"],4096)
    def test_conversation_entity(self):
        entry=MagicMock()
        entry.entry_id="test"
        entry.data={}
        entry.options={}
        entity=conversation.NovaConversation(entry)
        self.assertEqual(entity.supported_languages,["de","en"])
    async def test_panel_admin_gate(self):
        conn=MagicMock()
        conn.user.is_admin=False
        tasks=[]
        def schedule(coro,*args,**kwargs):
            task=asyncio.create_task(coro)
            tasks.append(task)
            return task
        self.hass.async_create_task.side_effect=schedule
        self.hass.async_create_background_task.side_effect=schedule
        conn.async_create_task.side_effect=schedule
        panel.ws_get(self.hass,conn,{"id":1,"type":"nova_assistant/get"})
        self.assertTrue(tasks)
        await asyncio.gather(*tasks)
        conn.send_error.assert_called_once()
        conn.send_result.assert_not_called()

    async def test_profile_admin_gate(self):
        for handler in (panel.ws_profiles,panel.ws_profile_save,panel.ws_profile_export,panel.ws_profile_import,panel.ws_profile_activate):
            conn=MagicMock()
            conn.user.is_admin=False
            tasks=[]
            def schedule(coro,*args,**kwargs):
                task=asyncio.create_task(coro)
                tasks.append(task)
                return task
            self.hass.async_create_task.side_effect=schedule
            self.hass.async_create_background_task.side_effect=schedule
            conn.async_create_task.side_effect=schedule
            handler(self.hass,conn,{"id":1})
            await asyncio.gather(*tasks)
            conn.send_error.assert_called_once()
            conn.send_result.assert_not_called()

if __name__=="__main__":
    unittest.main()
