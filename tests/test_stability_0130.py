"""Focused stability regressions: synthetic examples, no household configuration."""
import pathlib
import sys
import types
import unittest
from datetime import datetime, timezone

package=types.ModuleType("nova_stability_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_stability_test.approvals import ApprovalError
from nova_stability_test.dynamic_query import Request, parse_request
from nova_stability_test.dynamic_history import parse_dynamic_history
from nova_stability_test.history_query import match_history
from nova_stability_test.core import parse_rules, module_scope


class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,1,15,12,tzinfo=timezone.utc)

    def test_explicit_room_variants(self):
        for text,expected in (
            ("Wie warm ist es bei Beispielkind?",Request("temperature","beispielkind")),
            ("Wie warm ist es momentan im Beispielraum?",Request("temperature","beispielraum")),
            ("Wie feucht ist es in der Waschküche?",Request("humidity","waschküche")),
            ("Wie feucht ist es aktuell im Beispielraum?",Request("humidity","beispielraum")),
        ):
            with self.subTest(text=text):
                self.assertEqual(parse_request(text),expected)
        for text in ("Wie feucht ist es im Bad und in der Küche?",
                     "Wie warm ist es bei sensor.demo?",
                     "Wie feucht ist es im Bad gestern?"):
            with self.subTest(text=text),self.assertRaises(ApprovalError):
                parse_request(text)

    def test_historical_word_order(self):
        for text,agg in (
            ("Was war gestern die höchste Temperatur im Beispielraum?","max"),
            ("Wie hoch war gestern die Mindesttemperatur im Beispielraum?","min"),
            ("Wie hoch war die maximale Temperatur im Beispielraum gestern?","max"),
            ("Wie warm war es gestern im Beispielraum im Durchschnitt?","mean"),
            ("Wie warm war es gestern durchschnittlich im Beispielraum?","mean"),
            ("Wie hoch war gestern die durchschnittliche Luftfeuchtigkeit im Beispielraum?","mean"),
        ):
            with self.subTest(text=text):
                q=parse_dynamic_history(text,self.now)
                self.assertEqual(q.request.area,"beispielraum")
                self.assertEqual(q.aggregation,agg)
                self.assertEqual(q.window.seconds,86400)
        for text in ("Was war morgen die höchste Temperatur im Beispielraum?",
                     "Was war gestern und heute die höchste Temperatur im Beispielraum?",
                     "Was war gestern die höchste Temperatur im Beispielraum und im Bad?"):
            with self.subTest(text=text),self.assertRaises(ApprovalError):
                parse_dynamic_history(text,self.now)

    def test_overlapping_history_templates(self):
        row={"id":"temp","label":"Example","entities":["sensor.example"],
             "history_phrases":[
                {"phrase":"Wie warm war es {period} im Beispielraum","aggregation":"mean"},
                {"phrase":"Wie warm war es {period} durchschnittlich im Beispielraum","aggregation":"mean"},
                {"phrase":"Wie warm war es {period} maximal im Beispielraum","aggregation":"max"}],
             "history_topics":[["temperatur","beispielraum"],["warm","beispielraum"]]}
        rules={r.id:r for r in parse_rules([row])}
        for q,agg in (("Wie warm war es gestern durchschnittlich im Beispielraum?","mean"),
                      ("Wie warm war es gestern maximal im Beispielraum?","max"),
                      ("Wie hoch war gestern die maximale Temperatur im Beispielraum?","max")):
            with self.subTest(q=q):
                r=match_history(q,rules,self.now)
                self.assertEqual((r.route,r.aggregation,r.window.seconds),("temp",agg,86400))
        ambiguous={r.id:r for r in parse_rules([row,{**row,"id":"other"}])}
        self.assertIsNone(match_history("Wie warm war es gestern maximal im Beispielraum?",ambiguous,self.now).window)
        self.assertIsNone(match_history("Wie warm war es gestern und heute maximal im Beispielraum?",rules,self.now).window)

    def test_module_inflections_and_ambiguity(self):
        rows=[{"id":"power","label":"Power","module":"aquarium","operation":"read",
               "entities":["sensor.example"],"module_topics":[["aquarium","elektrische leistung"]]},
              {"id":"ram","label":"RAM","module":"system","operation":"read",
               "entities":["sensor.ram"],"module_topics":[["unraid","arbeitsspeicher","auslastung"]]}]
        rules={r.id:r for r in parse_rules(rows)}
        self.assertEqual(module_scope("Wie hoch ist die elektrische Leistung des Aquariums aktuell?",rules),("power",))
        self.assertEqual(module_scope("Wie hoch ist die Auslastung des Arbeitsspeichers von Unraid?",rules),("ram",))
        self.assertEqual(module_scope("Wie hoch war die elektrische Leistung des Aquariums gestern?",rules),())
        self.assertIsNone(module_scope("Wie hoch ist die elektrische Leistung des Aquariumfilters?",rules))
        other=parse_rules([{**rows[0],"id":"other","enabled":False}])[0]
        self.assertEqual(module_scope("Wie hoch ist die elektrische Leistung des Aquariums?",{**rules,"other":other}),())
