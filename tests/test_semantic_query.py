"""Synthetic tests for grounded measurement classification and time parameters."""
import pathlib
import sys
import types
import unittest
from datetime import datetime, timezone

package=types.ModuleType("nova_semantic_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_semantic_test.approvals import ApprovalError, Profile
from nova_semantic_test.dynamic_query import Request, parse_request, measurement_kind
from nova_semantic_test.followups import missing_room
from nova_semantic_test.semantic_query import candidate, accept, response_schema
from nova_semantic_test.dynamic_history import parse_dynamic_history


class SemanticQueryTest(unittest.TestCase):
    def setUp(self):
        self.profiles=[Profile("sensor.demo","room",("Example Room",),("First",),
                               ("Thermometer",),("temperature",))]
    def test_grounded_free_word_order(self):
        self.assertEqual(candidate("Tell me the temperature in Example Room now",self.profiles),
                         Request("temperature","example room"))
        self.assertEqual(candidate("Sag mir die Temperatur vom Thermometer im Example Room",
                                   self.profiles),Request("temperature","example room","thermometer"))
        self.assertEqual(candidate("Wie sieht die Temperatur im Example Room auf Etage First aus?",
                                   self.profiles),Request("temperature","example room",floor="first"))
        self.assertEqual(candidate("Ist es im Example Room gerade warm?",self.profiles),Request("temperature","example room"))
        self.assertEqual(candidate("Sag mir bitte, wie viele Grad wir im Example Room haben",self.profiles),Request("temperature","example room"))
        self.assertEqual(candidate("Könntest du mir bitte sagen wie warm es im Example Room gerade ist?",self.profiles), Request("temperature","example room"))
        for phrase in ("Bitte, sag mir die Temperatur im Example Room", "Ich möchte wissen, wie warm es im Example Room ist", "Ich würde gern wissen, wie hoch die Temperatur im Example Room ist"):
            self.assertEqual(candidate(phrase,self.profiles),Request("temperature","example room"))
        self.assertIsNone(candidate("How much solar energy now?",self.profiles))
        self.assertIsNone(candidate("Set temperature in Example Room",self.profiles))
        for text in ("Tell me the temperature in Example Room yesterday",
                     "Tell me the temperature in Example Room and the humidity",
                     "Tell me the temperature in Example Room from unknown device"):
            with self.subTest(text=text),self.assertRaises(ApprovalError):
                candidate(text,self.profiles)
        with self.assertRaises(ApprovalError):
            candidate("Tell me the temperature in Example Room",self.profiles+
                [Profile("sensor.other","another",("Example Room",),(),(),("temperature",))])

    def test_atmospheric_pressure_direct_and_room_clarification(self):
        self.assertEqual(parse_request("Wie ist der aktuelle Luftdruck im Beispielraum?"),
                         Request("pressure","beispielraum"))
        self.assertEqual(parse_request("Könntest du mir den Luftdruck im Beispielraum nennen?"),
                         Request("pressure","beispielraum"))
        self.assertEqual(missing_room("Wie hoch ist aktuell der Luftdruck?"),"pressure")
        self.assertEqual(measurement_kind("atmospheric_pressure"),"pressure")
        self.assertEqual(measurement_kind("pressure"),"technical_pressure")

    def test_strict_semantic_output(self):
        self.assertTrue(accept('{"intent":"temperature"}',"temperature"))
        self.assertFalse(accept('{"intent":"unknown"}',"temperature"))
        self.assertEqual(response_schema("temperature")["properties"]["intent"]["enum"],
                         ["temperature","unknown"])
        for raw in ('{"intent":"humidity"}','{"intent":"temperature","entity_id":"sensor.other"}',
                    '{"intent":"unknown","intent":"temperature"}','[]','not JSON'):
            with self.subTest(raw=raw),self.assertRaises(ApprovalError):
                accept(raw,"temperature")

    def test_historical_parameters(self):
        now=datetime(2026,1,15,12,tzinfo=timezone.utc)
        q=parse_dynamic_history("Wie hoch war die durchschnittliche Temperatur im Beispielraum gestern?",now)
        self.assertEqual(q.request,Request("temperature","beispielraum"))
        self.assertEqual(q.aggregation,"mean")
        self.assertEqual(q.window.seconds,86400)
        for text in ("Wie warm war es gestern durchschnittlich im Beispielraum?",
                     "Sag mir bitte, wie warm es gestern durchschnittlich im Beispielraum war.",
                     "Wie warm war es im Beispielraum durchschnittlich gestern?"):
            self.assertEqual(parse_dynamic_history(text,now),q)
        q=parse_dynamic_history("What was the maximum humidity in Example Room period last 3 hours?",now)
        self.assertEqual(q.aggregation,"max")
        self.assertEqual(q.window.seconds,10800)
        with self.assertRaises(ApprovalError):
            parse_dynamic_history("What was the average temperature in Example Room tomorrow?",now)
        self.assertIsNone(parse_dynamic_history("How warm is it in Example Room?",now))
