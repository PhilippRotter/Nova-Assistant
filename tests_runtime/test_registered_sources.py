"""Registered read-source validation in Home Assistant's runtime."""
import unittest
from unittest.mock import patch, MagicMock
from custom_components.nova_assistant.panel import validate_sources
from custom_components.nova_assistant.core import parse_rules, Invalid

class RegisteredSourcesTests(unittest.TestCase):
    def setUp(self):
        self.hass=MagicMock()
        self.registry=MagicMock()
        self.hass.states.get.return_value=None
        self.registry.async_get.return_value=MagicMock(disabled_by=None)
        patcher=patch("custom_components.nova_assistant.panel.er.async_get",return_value=self.registry)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.read={"id":"power","label":"Power","entities":["sensor.power"]}
    def test_registered_read_without_state(self):
        validate_sources(self.hass,parse_rules([self.read]))
    def test_unknown_source_rejected(self):
        self.registry.async_get.return_value=None
        with self.assertRaises(Invalid):
            validate_sources(self.hass,parse_rules([self.read]))
    def test_disabled_source_rejected(self):
        self.registry.async_get.return_value=MagicMock(disabled_by="user")
        with self.assertRaises(Invalid):
            validate_sources(self.hass,parse_rules([self.read]))
    def test_missing_control_source_rejected(self):
        rule={"id":"lamp","label":"Lamp","operation":"on","entities":["light.test"],"commands":["Turn lamp on"]}
        with self.assertRaises(Invalid):
            validate_sources(self.hass,parse_rules([rule]))
