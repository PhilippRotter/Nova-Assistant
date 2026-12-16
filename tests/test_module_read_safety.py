"""Synthetic phase-4 safety regression tests."""
import pathlib
import sys
import types
import unittest
from datetime import datetime, timezone, timedelta
package=types.ModuleType("nova_module_safety_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_module_safety_test.core import parse_rules, module_scope, Invalid
from nova_module_safety_test.approvals import legacy_read_allowed, SCHEMA
from nova_module_safety_test.module_state import translated_state, state_stamp
from nova_module_safety_test.data_quality import convert, QualityError

def rule(**kwargs):
    return parse_rules([{"id":"sample","label":"Example","entities":["camera.example"],"module":"security",
                         "operation":"frigate_events","camera_name":"front","event_label":"person",
                         "aliases":["Personen heute"],"module_topics":[["personen"]],"period":"today",**kwargs}])[0]
def catalog(guard, status="active"):
    return {"schema":SCHEMA,"status":status,"default_permission":"none","entity_permissions":{
        "camera.example":{"permission":"read","area":"module:security","implementation_guard":guard}}}
class TestModuleSafety(unittest.TestCase):
    def test_exact_camera_and_label_guard(self):
        r=rule()
        self.assertTrue(legacy_read_allowed(catalog("frigate_events:front:person"),r))
        for guard in ("", "future scoped image_read only", "frigate_events:back:person","frigate_events:front:car","frigate_events:front:all"):
            self.assertFalse(legacy_read_allowed(catalog(guard),r))
        self.assertFalse(legacy_read_allowed(catalog("frigate_events:front:person","draft_not_active"),r))
        for kw in ({"event_label":""},{"event_label":"face"},{"module":"energy"}):
            with self.assertRaises(Invalid): rule(**kw)
    def test_fixed_period_and_history_scope(self):
        r=rule()
        self.assertEqual(module_scope("Personen heute",{r.id:r}),("sample",))
        self.assertEqual(module_scope("Personen gestern",{r.id:r}),())
        flow=rule(entities=["sensor.example"],operation="read",module="heating",aliases=["Vorlauf jetzt"],module_topics=[["vorlauf"]],period="tomorrow")
        self.assertEqual(module_scope("Vorlauf aktuell",{flow.id:flow}),("sample",))
        for text in ("Vorlauf gestern","Vorlauf morgen","Durchschnitt Vorlauf","Vorlauf letzte Woche"):
            self.assertEqual(module_scope(text,{flow.id:flow}),())
    def test_units_and_state_rendering(self):
        self.assertEqual(convert("80.95","EUR","€"),80.95)
        with self.assertRaises(QualityError): convert(1,"EUR/kWh","EUR")
        self.assertEqual(translated_state("light","","","off"),"aus")
        self.assertEqual(translated_state("binary_sensor","motion","","off"),"keine Bewegung erkannt")
        self.assertEqual(translated_state("sensor","","","custom_value"),"custom_value")
        now=datetime.now(timezone.utc)
        s=types.SimpleNamespace(last_reported=now,last_updated=now-timedelta(hours=2))
        self.assertEqual(state_stamp(s,True),now)
        self.assertEqual(state_stamp(s,False),s.last_updated)
