"""Exercise active policy identity, revocation and migration checks."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from custom_components.nova_assistant.approvals import SCHEMA, ApprovalError
from custom_components.nova_assistant.approval_activation import build_active, current_policy_matches, registry_review, active_digest, suspended, revoke, group_members_match
from custom_components.nova_assistant.const import DEFAULTS
from custom_components.nova_assistant.core import parse_rules


class ApprovalActivationTest(TestCase):
    def setUp(self):
        self.eid="sensor.demo"
        self.options={**DEFAULTS,"exposure":"nova","rules":[{"id":"demo","label":"Demo","entities":[self.eid]}]}
        self.rule=parse_rules(self.options["rules"])[0]
        self.raw={"schema":SCHEMA,"status":"draft_not_active","default_permission":"none",
                  "entity_permissions":{self.eid:{"area":"room","permission":"read"}}}
        self.entry=SimpleNamespace(data={},options=self.options)
        self.hass=SimpleNamespace(config_entries=SimpleNamespace(async_entries=Mock(return_value=[self.entry])))
        self.patch=patch("custom_components.nova_assistant.approval_activation.binding",return_value="fingerprint")
        self.binding=self.patch.start()
        self.addCleanup(self.patch.stop)
        self.registry=patch("homeassistant.helpers.entity_registry.async_get")
        r=self.registry.start()
        self.registry_get=r.return_value.async_get
        self.registry_get.return_value=SimpleNamespace(disabled_by=None,platform="template")
        self.addCleanup(self.registry.stop)

    def test_activation_identity_and_revocation(self):
        active=build_active(self.hass,self.raw,self.options)
        self.assertFalse(active["allow_control"])
        self.assertIsNone(active_digest(self.options))
        self.assertEqual(active["approval_registry_bindings"],{self.eid:"fingerprint"})
        self.entry.options=active
        self.assertTrue(current_policy_matches(self.hass,active,self.rule))
        self.assertFalse(current_policy_matches(self.hass,self.options,self.rule))
        self.binding.return_value="different"
        self.assertFalse(current_policy_matches(self.hass,active,self.rule))
        self.binding.return_value="fingerprint"
        revoked=revoke(active,self.eid)
        self.entry.options=revoked
        self.assertFalse(current_policy_matches(self.hass,active,self.rule))
        self.assertFalse(current_policy_matches(self.hass,revoked,self.rule))
        stopped=suspended(active)
        self.entry.options=stopped
        self.assertFalse(current_policy_matches(self.hass,active,self.rule))
        self.assertFalse(current_policy_matches(self.hass,stopped,self.rule))
        self.assertNotEqual(active_digest(active),active_digest(stopped))

    def test_review_and_migration(self):
        before=registry_review(self.hass,self.raw,self.options)
        self.binding.return_value="different"
        self.assertNotEqual(before,registry_review(self.hass,self.raw,self.options))
        with self.assertRaises(ApprovalError):
            build_active(self.hass,self.raw,{**self.options,"allow_control":True})
        with self.assertRaises(ApprovalError):
            build_active(self.hass,{**self.raw,"entity_permissions":{"sensor.other":{"area":"room","permission":"read"}}},self.options)
        self.binding.return_value=None
        with self.assertRaises(ApprovalError):
            build_active(self.hass,self.raw,self.options)


    def test_explicit_aggregate_members_without_individual_rights(self):
        members=("sensor.member_a","sensor.member_b")
        self.registry_get.side_effect=lambda eid: SimpleNamespace(
            disabled_by=None,platform="group" if eid==self.eid else "template")
        self.hass.states=SimpleNamespace(get=Mock(side_effect=lambda eid: SimpleNamespace(
            attributes={"entity_id":list(members)} if eid==self.eid else {})))
        with self.assertRaises(ApprovalError):
            build_active(self.hass,self.raw,self.options)
        self.raw["entity_permissions"][self.eid].update(
            group_members_expected=list(members),group_members_do_not_inherit_permission=True)
        active=build_active(self.hass,self.raw,self.options)
        self.entry.options=active
        self.assertEqual(set(active["approval_registry_bindings"]),{self.eid,*members})
        self.assertEqual(set(active["approval_catalog"]["entity_permissions"]),{self.eid})
        self.assertTrue(current_policy_matches(self.hass,active,self.rule))
        member_rule=parse_rules([{"id":"member","label":"Member","entities":[members[0]]}])[0]
        self.assertFalse(current_policy_matches(self.hass,active,member_rule))
        self.hass.states.get.side_effect=lambda eid: SimpleNamespace(
            attributes={"entity_id":[members[0],"sensor.unreviewed"]} if eid==self.eid else {})
        self.assertFalse(current_policy_matches(self.hass,active,self.rule))
        with self.assertRaises(ApprovalError):
            build_active(self.hass,self.raw,self.options)

    def test_lightener_group_read_verification_and_nested_rejection(self):
        eid="light.example"
        members=("light.member_a","light.member_b")
        self.registry_get.side_effect=lambda target: SimpleNamespace(disabled_by=None,
            platform="lightener" if target==eid else "template")
        self.hass.states=SimpleNamespace(get=Mock(side_effect=lambda target: SimpleNamespace(
            attributes={"entity_id":list(members)} if target==eid else {})))
        self.assertTrue(group_members_match(self.hass,eid,members))
        self.registry_get.side_effect=lambda target: SimpleNamespace(disabled_by=None,
            platform="lightener" if target in (eid,members[0]) else "template")
        self.assertFalse(group_members_match(self.hass,eid,members))
