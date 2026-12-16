"""Additional phase-4 unit tests using no household data."""
import pathlib
import sys
import types
import unittest
package=types.ModuleType("nova_module_advanced_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_module_advanced_test.core import service_period, parse_rules, module_scope
from nova_module_advanced_test.frigate_scope import parse_frigate_guard, filtered_metadata
from nova_module_advanced_test.approvals import legacy_read_allowed, parse_catalog, SCHEMA, ApprovalError
from nova_module_advanced_test.data_quality import convert, QualityError

class AdvancedTests(unittest.TestCase):
    def test_explicit_period(self):
        for text,expected in [("heute","today"),("morgen","tomorrow"),("gestern","yesterday"),("letzten 24 stunden","last24h"),("nächsten sieben tage","next7d"),("nächsten 24 stunden","next24h"),("heute und morgen",None),("heute bis 15 uhr",None),("vorgestern",None),("heute 15",None)]:
            self.assertEqual(service_period(text),expected)
        rule=parse_rules([{"id":"events","label":"Kalender heute","operation":"events","module":"daily","entities":["calendar.example"],"period":"today","module_topics":[["kalender","heute"]]}])[0]
        self.assertEqual(module_scope("Was ist heute im Kalender",{rule.id:rule}),("events",))
        self.assertEqual(module_scope("Kalender heute und morgen",{rule.id:rule}),())
    def test_frigate_scope(self):
        self.assertEqual(parse_frigate_guard("frigate_events:front:person,car"),("front",frozenset({"person","car"})))
        for g in ("frigate_events:all:person","frigate_events:front:all","frigate_events:front:person,person","frigate_events:front:face","frigate_events:front:","frigate_events:front:person,"):
            self.assertIsNone(parse_frigate_guard(g))
        raw={"schema":SCHEMA,"status":"active","default_permission":"none","entity_permissions":{"camera.example":{"permission":"read","area":"example","implementation_guard":"frigate_events:front:person,car"}}}
        for label in ("person","car","dog"):
            r=parse_rules([{"id":"sample","label":"Example","module":"security","operation":"frigate_events","entities":["camera.example"],"camera_name":"front","event_label":label}])[0]
            self.assertEqual(legacy_read_allowed(raw,r),label!="dog")
        raw["entity_permissions"]["camera.example"]["permission"]="control"
        with self.assertRaises(ApprovalError):parse_catalog(raw)
    def test_filtered_metadata(self):
        e={"camera":"front","label":"person","start_time":10,"id":"private-id","sub_label":"private-name","thumbnail":"private-image"}
        self.assertEqual(filtered_metadata([e,e],"front","person",0,20),[(10.0,"person")])
        self.assertEqual(filtered_metadata([],"front","person",0,20),[])
        for bad in ({"camera":"back"},{"label":"car"},{"start_time":21},{"start_time":"nan"},{"start_time":True}):
            with self.assertRaises(ValueError):filtered_metadata([{**e,**bad}],"front","person",0,20)
        with self.assertRaises(ValueError):filtered_metadata([e]*11,"front","person",0,20)
    def test_cop_quality(self):
        self.assertEqual(convert("4.8","COP","COP"),4.8)
        with self.assertRaises(QualityError):convert(4.8,"COP","kWh")
