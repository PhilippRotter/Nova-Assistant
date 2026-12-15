"""Exercise the actual HA executor boundary; all fixtures are synthetic."""
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from custom_components.nova_assistant.approvals import SCHEMA
from custom_components.nova_assistant.core import Invalid, parse_rules
from custom_components.nova_assistant.executor import allowed, eligible, execute


def catalog(status="active", entries=None):
    return {"schema": SCHEMA, "status": status, "default_permission": "none",
            "entity_permissions": entries if entries is not None else {
                "sensor.demo": {"area": "demo", "permission": "read"},
                "light.demo": {"area": "demo", "permission": "control"},
            }}


class ApprovalBoundaryTest(IsolatedAsyncioTestCase):
    def setUp(self):
        policy=patch('custom_components.nova_assistant.executor.current_policy_matches',return_value=True)
        policy.start()
        self.addCleanup(policy.stop)
        self.permissions = Mock()
        self.permissions.check_entity.return_value = True
        self.user = SimpleNamespace(id="test_user", is_active=True, is_admin=True,
                                    permissions=self.permissions)
        self.hass = SimpleNamespace(
            auth=SimpleNamespace(async_get_user=AsyncMock(return_value=self.user)),
            services=SimpleNamespace(async_call=AsyncMock()),
        )
        self.context = SimpleNamespace(user_id="test_user")
        self.read, self.write = parse_rules([
            {"id": "read_demo", "label": "Demo", "entities": ["sensor.demo"]},
            {"id": "write_demo", "label": "Light", "entities": ["light.demo"],
             "operation": "on", "commands": ["turn demo on"]},
        ])
        self.options = {"exposure": "nova", "allow_control": True,
                        "allow_routines": False, "confirm_semantic_writes": True,
                        "frigate_url": "", "approval_catalog": catalog()}

    async def test_executor_checks_catalog_and_ha_permissions(self):
        self.assertTrue(await allowed(self.hass, self.context, self.read, self.options))
        self.permissions.check_entity.return_value = False
        self.assertFalse(await allowed(self.hass, self.context, self.read, self.options))
        self.assertFalse(await allowed(self.hass, None, self.read, self.options))

    async def test_no_service_call_for_denied_write(self):
        self.assertEqual(await eligible(self.hass, self.context,
                                       [self.read, self.write], self.options),
                         {self.read.id: self.read})
        with self.assertRaises(Invalid):
            await execute(self.hass, self.context, self.write, None,
                          self.options, "turn demo on", "en", confirmed=True)
        self.hass.services.async_call.assert_not_awaited()

    async def test_draft_malformed_and_empty_catalog_never_fall_back(self):
        for value in (None, {}, catalog("draft_not_active"), catalog(entries={})):
            with self.subTest(value=value):
                options = {**self.options, "approval_catalog": value}
                self.assertFalse(await allowed(self.hass, self.context, self.read, options))
                self.assertEqual(await eligible(self.hass, self.context, [self.read], options), {})
        legacy = dict(self.options)
        del legacy["approval_catalog"]
        self.assertTrue(await allowed(self.hass, self.context, self.read, legacy))
