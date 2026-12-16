"""Regression for a real collision between a generic history profile and a module."""
import pathlib
import sys
import types
import unittest
from datetime import datetime, timezone
package=types.ModuleType("nova_module_history_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_module_history_test.core import parse_rules, module_aware_history, module_scope, Invalid
from nova_module_history_test.history_query import match_history

class HistoryPrecedence(unittest.TestCase):
    def setUp(self):
        rows=[
            {"id":"legacy","label":"Gesamtenergie","entities":["sensor.power"],"history_sources":["sensor.energy"],
             "history_phrases":[{"phrase":"Wie viel Energie haben wir {period} verbraucht","aggregation":"energy"}],
             "history_topics":[["energie"]]},
            {"id":"heating_daily","label":"Wärmepumpenenergie heute","module":"heating","entities":["sensor.heating_daily"],
             "aliases":["Wie viel Energie hat die Wärmepumpe heute verbraucht"],
             "module_topics":[["wärmepumpe","heute","energie"]]},
            {"id":"flow","label":"Vorlauftemperatur","module":"heating","entities":["sensor.flow"],
             "module_topics":[["vorlauf"]],"history_phrases":[{"phrase":"Wie warm war der Vorlauf {period}","aggregation":"mean"}],
             "history_topics":[["vorlauf"]]}
        ]
        self.rules={r.id:r for r in parse_rules(rows)}
        self.now=datetime(2026,12,16,10,tzinfo=timezone.utc)
    def test_exact_module_wins(self):
        q="Wie viel Energie hat die Wärmepumpe heute verbraucht"
        self.assertIsNotNone(match_history(q,self.rules,self.now))
        self.assertEqual(module_scope(q,self.rules),("heating_daily",))
        self.assertIsNone(module_aware_history(q,self.rules,self.rules,self.now))
        self.assertIsNone(module_aware_history(q,self.rules,{"legacy":self.rules["legacy"]},self.now))
    def test_topic_module_not_hijacked(self):
        q="Welche Energie meldet die Wärmepumpe heute"
        self.assertEqual(module_scope(q,self.rules),("heating_daily",))
        self.assertIsNone(module_aware_history(q,self.rules,self.rules,self.now))
    def test_legacy_and_specific_history_preserved(self):
        q="Wie viel Energie haben wir gestern verbraucht"
        self.assertEqual(module_aware_history(q,self.rules,self.rules,self.now).route,"legacy")
        q="Wie warm war der Vorlauf gestern"
        self.assertEqual(module_scope(q,self.rules),())
        self.assertEqual(module_aware_history(q,self.rules,self.rules,self.now).route,"flow")
    def test_state_labels_validation(self):
        row={"id":"motion","label":"Personenerkennung","entities":["binary_sensor.example"],"module":"security",
             "state_labels":{"on":"Person erkannt","off":"Keine Person gemeldet"}}
        self.assertEqual(dict(parse_rules([row])[0].state_labels)["off"],"Keine Person gemeldet")
        for extra in ({"state_labels":{"unknown":"gut"}},{"module":""},{"attribute":"humidity"},{"factor":100}):
            with self.assertRaises(Invalid):parse_rules([{**row,**extra}])
