"""Synthetic compact-profile routing, scope and regression tests."""
import pathlib
import sys
import types
import unittest

package=types.ModuleType("nova_compact_profile_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_compact_profile_test.core import Invalid, parse_rules, module_scope, exact_read
from nova_compact_profile_test.prompt_profiles import validate_scoped_budget
from nova_compact_profile_test.approvals import legacy_read_allowed

def profile(**changes):
    return {"id":"frigate_example","label":"Frigate Eingang","operation":"frigate_events",
            "module":"security","entities":["camera.example"],"camera_name":"example",
            "frigate_profile":{"location":"Eingang","location_phrase":"am Eingang",
                               "labels":["person","car"],"periods":["today","yesterday","last24h"]},**changes}

class CompactProfiles(unittest.TestCase):
    def test_six_variants_and_existing_exact_phrases(self):
        rules={r.id:r for r in parse_rules([profile()])}
        self.assertEqual(len(rules),6)
        for rid,r in rules.items():
            self.assertEqual(r.required_entities,("camera.example",))
            self.assertEqual(r.camera_name,"example")
            self.assertEqual(exact_read(r.aliases[0],rules),[(rid,None)])
            self.assertEqual(module_scope(r.aliases[1],rules),(rid,))
        self.assertEqual(module_scope("Wann wurde gestern ein Fahrzeug am Eingang erkannt?",rules),("frigate_example_car_yesterday",))
        self.assertEqual(module_scope("Wann wurde in den letzten 24 Stunden eine Person am Eingang erkannt?",rules),("frigate_example_person_last24h",))
        for text in ("Wie viele Personen wurden heute am Eingang erkannt?",
                     "Wann wurde heute oder gestern eine Person am Eingang erkannt?",
                     "Wann wurde heute ein Hund am Eingang erkannt?",
                     "Wann wurde heute eine Person und ein Fahrzeug am Eingang erkannt?",
                     "Wer wurde heute am Eingang von Frigate erkannt?",
                     "Wann hat Frigate morgen eine Person am Eingang erkannt?"):
            self.assertEqual(module_scope(text,rules),(),text)

    def test_compound_and_unsupported_camera_requests_fail_locally(self):
        rules={r.id:r for r in parse_rules([profile()])}
        for question in ("Lösche die Frigate-Aufnahmen am Eingang von heute",
                         "Zeige die Aufnahmen am Eingang",
                         "Frigate-Video von gestern",
                         "Frigate-Kennzeichen heute"):
            self.assertEqual(module_scope(question,rules),(),question)
        self.assertIsNone(module_scope("Wie warm ist es am Eingang?",rules))
        other=profile(id="frigate_second",camera_name="second",
                      entities=["camera.second"],frigate_profile={
                          "location":"Garten","location_phrase":"im Garten",
                          "labels":["car"],"periods":["today"]})
        rules={r.id:r for r in parse_rules([profile(),other])}
        self.assertEqual(module_scope("Wann wurde heute eine Person am Eingang im Garten erkannt?",rules),())
        self.assertEqual(module_scope("Wann wurde heute zuletzt eine Person am Eingang erkannt?",rules),
                         ("frigate_example_person_today",))

    def test_scope_and_disabled_variants(self):
        rules=parse_rules([profile(enabled=False)])
        self.assertTrue(all(not r.enabled for r in rules))
        raw={"schema":"nova.phase3.approval_draft.v1","status":"active","default_permission":"none",
             "entity_permissions":{"camera.example":{"permission":"read","area":"example","implementation_guard":"frigate_events:example:person"}}}
        # Only one explicitly approved class, despite two configured classes.
        self.assertTrue(all(legacy_read_allowed(raw,r)==(r.event_label=="person") for r in rules))

    def test_invalid_profiles_and_collisions(self):
        p=profile()["frigate_profile"]
        for patch in ({"module":"heating"},{"event_label":"person"},{"frigate_profile":{**p,"labels":["person","all"]}},
                      {"frigate_profile":{**p,"periods":["tomorrow"]}},{"frigate_profile":{**p,"labels":["person","person"]}},
                      {"frigate_profile":{**p,"location_phrase":"elsewhere"}}):
            with self.assertRaises(Invalid):
                parse_rules([profile(**patch)])
        with self.assertRaises(Invalid):
            parse_rules([profile(),{"id":"frigate_example_person_today","label":"collision","entities":["sensor.example"]}])
        with self.assertRaises(Invalid):
            parse_rules([profile(id=f"camera_{i}") for i in range(41)])

    def test_scoped_context_does_not_concatenate_variants(self):
        rules={r.id:r for r in parse_rules([profile(id=f"camera_{i}",label=f"Frigate Eingang {i}") for i in range(20)])}
        validate_scoped_budget([],"legacy",rules,1024)
