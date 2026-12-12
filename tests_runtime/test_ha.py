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

if __name__=="__main__":
    unittest.main()
