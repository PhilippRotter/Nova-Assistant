"""Validiert Testdaten und Prompt-Verträge; kein Modellqualitätsnachweis."""
import json
import pathlib
import sys
import types
import unittest

ROOT=pathlib.Path(__file__).parents[1]
package=types.ModuleType("nova_prompt_test")
package.__path__=[str(ROOT/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_prompt_test.core import parse_rules,parse_plan,guard_plan,Invalid
from nova_prompt_test.routing_prompt import build_prompt,PROFILES,FALLBACK_GUIDANCE,SCOPE_GUIDANCE

class PromptBenchmark(unittest.TestCase):
    def setUp(self):
        self.fixture=json.loads((ROOT/"benchmarks/router_de.json").read_text(encoding="utf-8"))
        self.rules={r.id:r for r in parse_rules(self.fixture["rules"])}
    def test_fixture(self):
        cases=self.fixture["cases"]
        self.assertEqual(len(cases),100)
        self.assertEqual(len({c["text"] for c in cases}),100)
        for c in cases:
            with self.subTest(text=c["text"]):
                plan=parse_plan(json.dumps({"routes":[{"id":rid,"value":None} for rid in c["expected"]]}),self.rules)
                self.assertEqual([rid for rid,_ in guard_plan(c["text"],plan,self.rules)],c["expected"])
        self.assertEqual({c["category"] for c in cases},{"single","multi","unknown","knowledge"})
    def test_phase4_local_expectation_overlay(self):
        overlay=json.loads((ROOT/"benchmarks/router_de_phase4_overlay.json").read_text(encoding="utf-8"))
        self.assertEqual(overlay["version"],1)
        self.assertEqual(overlay["base_fixture"],"router_de.json")
        self.assertEqual(overlay["base_fixture_version"],self.fixture["version"])
        self.assertEqual(len(overlay["overrides"]),1)
        entry=overlay["overrides"][0]
        self.assertEqual(entry["case_index"],68)
        case=self.fixture["cases"][entry["case_index"]-1]
        self.assertEqual(entry["text"],case["text"])
        self.assertEqual(entry["original_expected"],case["expected"])
        self.assertEqual(entry["original_expected"],["unknown"])
        self.assertEqual(entry["expected"],["house_power"])
        self.assertEqual(entry["required_source"],"history")
        self.assertIn("house_power",self.rules)

    def test_profiles(self):
        self.assertEqual(PROFILES,("legacy","qwen_de_v1","qwen_v2","qwen_v2_scope"))
        a,b,c,d=(build_prompt(self.rules,p) for p in PROFILES)
        prefix,catalog=a.split("\n",1)
        self.assertEqual(c,prefix+" "+FALLBACK_GUIDANCE+"\n"+catalog)
        self.assertEqual(d,prefix+" "+FALLBACK_GUIDANCE+SCOPE_GUIDANCE+"\n"+catalog)
        self.assertNotIn(SCOPE_GUIDANCE,c)
        self.assertIn('{"routes":[{"id":"knowledge","value":null}]}',c)
        self.assertIn('{"routes":[{"id":"unknown","value":null}]}',c)
        self.assertIn("Classify the last",a)
        self.assertIn("Klassifizierer",b)
        self.assertNotEqual(a,b)
        self.assertEqual(a.split("\n")[-1],b.split("\n")[-1])
        for prompt in (a,b,c,d):
            self.assertLess(len(prompt),4096*3)
            for r in self.rules.values():
                self.assertNotIn(r.entities[0],prompt)
        with self.assertRaises(Invalid):
            build_prompt(self.rules,"untrusted")
