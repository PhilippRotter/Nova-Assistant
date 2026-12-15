"""Exercise permission, freshness and registry race checks without device services."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from custom_components.nova_assistant.approvals import SCHEMA, ApprovalError, Profile
from custom_components.nova_assistant.const import DEFAULTS
from custom_components.nova_assistant.core import Invalid, parse_rules
from custom_components.nova_assistant.dynamic_access import read_dynamic, legacy_dependencies
from custom_components.nova_assistant.dynamic_query import Request


class DynamicAccessTest(IsolatedAsyncioTestCase):
    def setUp(self):
        policy=patch("custom_components.nova_assistant.executor.current_policy_matches",return_value=True)
        policy.start()
        self.addCleanup(policy.stop)
        self.eid="sensor.demo"
        self.request=Request("temperature","room")
        self.profile=Profile(self.eid,"room",("Room",),("First",),("Thermometer",),("temperature",))
        self.options={**DEFAULTS,"exposure":"nova","approval_catalog":{
            "schema":SCHEMA,"status":"active","default_permission":"none",
            "entity_permissions":{self.eid:{"area":"room","permission":"read"}}}}
        self.entry=SimpleNamespace(data={},options=self.options.copy())
        self.user=SimpleNamespace(id="test_user",is_active=True,is_admin=True,permissions=Mock())
        self.user.permissions.check_entity.return_value=True
        self.state=SimpleNamespace(state="21.4",name="Room sensor",
            attributes={"device_class":"temperature","unit_of_measurement":"°C"},
            last_updated=datetime.now(timezone.utc),last_reported=datetime.now(timezone.utc))
        self.hass=SimpleNamespace(auth=SimpleNamespace(async_get_user=AsyncMock(return_value=self.user)),
            states=SimpleNamespace(get=Mock(return_value=self.state)),
            services=SimpleNamespace(async_call=AsyncMock()))
        self.context=SimpleNamespace(user_id="test_user")

    async def read(self, rules=()):
        with patch("custom_components.nova_assistant.dynamic_access.profiles",return_value=[self.profile]), patch("custom_components.nova_assistant.dynamic_access.er.async_get") as registry:
            registry.return_value.async_get.return_value=SimpleNamespace(disabled_by=None)
            return await read_dynamic(self.hass,self.entry,self.context,self.request,self.options,rules,"de")

    async def test_real_authorization_and_no_services(self):
        result=await self.read()
        self.assertEqual((result.value,result.unit),(21.4,"°C"))
        self.assertTrue(result.route.startswith("dynamic_"))
        self.hass.services.async_call.assert_not_awaited()
        self.user.permissions.check_entity.return_value=False
        with self.assertRaises(Invalid):
            await self.read()

    async def test_draft_revocation_and_registry_changes(self):
        self.options={**self.options,"approval_catalog":{**self.options["approval_catalog"],"status":"draft_not_active"}}
        with self.assertRaises(ApprovalError):
            await self.read()
        self.options=self.entry.options.copy()
        self.entry.options={**self.options,"allow_control":True}
        with self.assertRaises(Invalid):
            await self.read()
        self.entry.options=self.options.copy()
        with patch("custom_components.nova_assistant.dynamic_access.profiles",
                   side_effect=[[self.profile],[self.profile,Profile("sensor.denied","room",("Room",),(),(),("temperature",))]]), patch("custom_components.nova_assistant.dynamic_access.er.async_get") as registry:
            registry.return_value.async_get.return_value=SimpleNamespace(disabled_by=None)
            with self.assertRaises(ApprovalError):
                await read_dynamic(self.hass,self.entry,self.context,self.request,self.options,(),"de")

    async def test_invalid_units_and_old_data(self):
        self.state.attributes["unit_of_measurement"]="kWh"
        with self.assertRaises(Invalid):
            await self.read()
        self.state.attributes["unit_of_measurement"]="°C"
        self.state.last_reported-=timedelta(days=2)
        with self.assertRaises(Invalid):
            await self.read()

    async def test_existing_rules_keep_restrictions(self):
        base={"id":"temp","label":"Temp","entities":[self.eid]}
        rules=parse_rules([{**base,"users":["other_user"]}])
        with self.assertRaises(Invalid):
            await self.read(rules)
        self.state.last_updated-=timedelta(minutes=10)
        stricter=parse_rules([{**base,"max_age":60}])
        with self.assertRaises(Invalid):
            await self.read(stricter)
        special=parse_rules([{**base,"factor":2}])
        with self.assertRaises(ApprovalError):
            legacy_dependencies(special,self.eid)
        self.hass.services.async_call.assert_not_awaited()


    async def test_atmospheric_pressure_and_technical_pressure_separation(self):
        self.profile=Profile(self.eid,"room",("Room",),("First",),("Barometer",),("pressure",))
        self.request=Request("pressure","room")
        self.state.attributes={"device_class":"atmospheric_pressure","unit_of_measurement":"hPa"}
        self.state.state="936.8"
        self.assertEqual((await self.read()).value,936.8)
        self.state.attributes["device_class"]="pressure"
        with self.assertRaises(Invalid):
            await self.read()

    async def test_legacy_quality_read_reused_without_generic_fallback(self):
        rules=parse_rules([{"id":"temp","label":"Temp","entities":[self.eid],
            "quality":{"unit":"°C","minimum":-5,"maximum":50,"tolerance":2,
                "sources":[{"entity_id":self.eid,"clock":"reported","max_age":60,"kind":"measured"}]}}])
        result=await self.read(rules)
        self.assertEqual(result.route,"temp")
        self.assertIn("21",result.answer)
        self.state.last_reported-=timedelta(minutes=10)
        with self.assertRaises(Invalid):
            await self.read(rules)
        self.hass.services.async_call.assert_not_awaited()
