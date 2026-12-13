"""Historical utterance grammar and ambiguity regression tests."""
import pathlib
import sys
import types
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
package=types.ModuleType("nova_history_query_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_history_query_test.history_query import period_window, match_history, parse_phrases
from nova_history_query_test.core import parse_rules, Invalid
from nova_history_query_test.data_quality import QualityError

class HistoryQueryTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,13,22,4,tzinfo=ZoneInfo("Europe/Berlin"))
        self.rule={"id":"energy","label":"Consumption","entities":["sensor.power"],"history_sources":["sensor.energy"],
                   "history_phrases":[{"phrase":"Wie viel Strom haben wir {period} verbraucht","aggregation":"energy"}]}
        self.rules={r.id:r for r in parse_rules([self.rule])}
    def test_calendar_periods(self):
        for phrase,hours in [("gestern",24),("vorgestern",24),("letzte woche",168),("letzten monat",720),("letztes jahr",8760),("in den letzten 3 stunden",3),("vom 01.12.2026 bis 03.12.2026",72)]:
            with self.subTest(phrase=phrase):
                self.assertEqual(period_window(phrase,self.now).seconds,hours*3600)
        self.assertEqual(period_window("am 29.03.2026",self.now).seconds,23*3600)
        self.assertEqual(period_window("am 25.10.2026",self.now).seconds,25*3600)
    def test_safe_matching(self):
        match=match_history("Wie viel Strom haben wir gestern verbraucht?",self.rules,self.now)
        self.assertEqual((match.route,match.aggregation,match.window.seconds),("energy","energy",86400))
        self.assertIsNone(match_history("Wie viel Strom haben wir gestern verbraucht?",{},self.now))
        for period in ("morgen","in den letzten 0 stunden","letzte 6 jahre","am 31.02.2026","gestern und heute"):
            with self.subTest(period=period):
                self.assertIsNone(match_history(f"Wie viel Strom haben wir {period} verbraucht?",self.rules,self.now).window)
        self.assertIsNone(match_history("Wie viel Strom haben wir gestern verbraucht und wie warm ist es?",self.rules,self.now))
    def test_ambiguity_and_validation(self):
        other={**self.rule,"id":"other"}
        rules={r.id:r for r in parse_rules([self.rule,other])}
        self.assertIsNone(match_history("Wie viel Strom haben wir gestern verbraucht?",rules,self.now).window)
        for raw in ([{"phrase":"No period","aggregation":"energy"}],[{"phrase":"{period} {period}","aggregation":"mean"}],[{"phrase":"Test {period}","aggregation":"bad"}]):
            with self.assertRaises(QualityError): parse_phrases(raw)
        with self.assertRaises(Invalid): parse_rules([{**self.rule,"history_sources":[]}])
        with self.assertRaises(Invalid): parse_rules([{**self.rule,"attribute":"temperature"}])

    def test_compositional_history(self):
        raw={**self.rule,"history_topics":[["strom","verbraucht"],["stromverbrauch"],["hausverbrauch"]]}
        rules={r.id:r for r in parse_rules([raw])}
        for q,h in [("Gestern wie viel Strom haben wir verbraucht?",24),("Wie hoch war unser Stromverbrauch in den letzten drei Tagen?",72),("Hausverbrauch im Jahr 2025",8760),("Wie hoch war der Hausverbrauch in den letzten zwei Jahren?",17520)]:
            with self.subTest(q=q):
                r=match_history(q,rules,self.now)
                self.assertEqual((r.route,r.aggregation,r.window.seconds),("energy","energy",h*3600))
        for q in ("Stromverbrauch gestern und heute","Stromverbrauch gestern mit Kosten","Stromverbrauch letzte 6 Jahre","Stromverbrauch gestern maximal"):
            with self.subTest(q=q):
                self.assertIsNone(match_history(q,rules,self.now).window)
        self.assertIsNone(match_history("Wie hoch ist der Stromverbrauch gerade?",rules,self.now))
    def test_topic_validation(self):
        with self.assertRaises(Invalid): parse_rules([{**self.rule,"history_phrases":[],"history_topics":[["stromverbrauch"]]}])
        with self.assertRaises(Invalid): parse_rules([{**self.rule,"history_topics":[["sensor.unapproved"]]}])

    def test_named_month_and_clock_bounds(self):
        self.assertEqual(period_window("im november",self.now).seconds,720*3600)
        self.assertEqual(period_window("im februar 2024",self.now).seconds,29*86400)
        self.assertEqual(period_window("von 01.12.2026 10:00 bis 01.12.2026 14:30",self.now).seconds,4.5*3600)
        for text in ("von 25.10.2026 02:30 bis 25.10.2026 04:00","von 29.03.2026 02:30 bis 29.03.2026 04:00"):
            with self.assertRaises(QualityError): period_window(text,self.now)
