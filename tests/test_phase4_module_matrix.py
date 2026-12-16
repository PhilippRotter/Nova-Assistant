"""Synthetic per-module regression of shared read, quality and permission gates."""
import pathlib
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone

package = types.ModuleType("nova_phase4_matrix")
package.__path__ = [str(pathlib.Path(__file__).parents[1] / "custom_components/nova_assistant")]
sys.modules[package.__name__] = package
from nova_phase4_matrix.core import parse_rules, module_scope
from nova_phase4_matrix.approvals import legacy_read_allowed, SCHEMA
from nova_phase4_matrix.data_quality import Sample, select_quality

MODULES = ("energy", "heating", "vehicle", "lighting", "media", "daily",
           "security", "aquarium", "system")


class Phase4ModuleMatrix(unittest.TestCase):
    def test_shared_numeric_read_gates_for_all_modules(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        for module in MODULES:
            with self.subTest(module=module):
                entity = "sensor.example"
                row = {
                    "id": "sample", "label": "Beispielwert", "operation": "read",
                    "module": module, "entities": [entity],
                    "aliases": ["Aktueller Beispielwert"],
                    "module_topics": [["beispielwert"]],
                    "quality": {"unit": "W", "minimum": 0, "maximum": 1000,
                                "tolerance": 0, "sources": [
                                    {"entity_id": entity, "max_age": 60,
                                     "clock": "reported", "kind": "reported"}]},
                }
                rule = parse_rules([row])[0]
                rules = {rule.id: rule}
                self.assertEqual(module_scope("Aktueller Beispielwert", rules), ("sample",))
                self.assertEqual(module_scope("Wie hoch ist der Beispielwert?", rules), ("sample",))
                self.assertEqual(module_scope("Beispielwert gestern", rules), ())
                other = parse_rules([{**row, "id": "other", "aliases": ["Alternativer Messwert"],
                                      "enabled": False}])[0]
                self.assertEqual(module_scope("Wie hoch ist der Beispielwert?",
                                              {**rules, other.id: other}), ())
                entry = {"permission": "read", "area": "example"}
                catalog = {"schema": SCHEMA, "status": "active",
                           "default_permission": "none",
                           "entity_permissions": {entity: entry}}
                self.assertTrue(legacy_read_allowed(catalog, rule))
                self.assertFalse(legacy_read_allowed(
                    {**catalog, "entity_permissions": {}}, rule))
                self.assertFalse(legacy_read_allowed(
                    {**catalog, "status": "draft_not_active"}, rule))
                fresh = Sample(12, "W", now, now)
                old = now - timedelta(seconds=61)
                stale = Sample(12, "W", old, old)
                missing = Sample("unavailable", "W", now, now)
                result = select_quality(rule.quality, {entity: fresh}, now)
                self.assertEqual((result.status, result.value), ("ok", 12))
                for samples in ({}, {entity: stale}, {entity: missing}):
                    result = select_quality(rule.quality, samples, now)
                    self.assertEqual((result.status, result.value), ("unavailable", None))
