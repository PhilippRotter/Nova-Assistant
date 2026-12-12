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
from nova_prompt_test.routing_prompt import build_prompt,PROFILES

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
    def test_profiles(self):
        self.assertEqual(PROFILES,("legacy","qwen_de_v1"))
        a,b=(build_prompt(self.rules,p) for p in PROFILES)
        self.assertIn("Classify the last",a)
        self.assertIn("Klassifizierer",b)
        self.assertNotEqual(a,b)
        self.assertEqual(a.split("\n")[-1],b.split("\n")[-1])
        for prompt in (a,b):
            self.assertLess(len(prompt),4096*3)
            for r in self.rules.values():
                self.assertNotIn(r.entities[0],prompt)
        with self.assertRaises(Invalid):
            build_prompt(self.rules,"untrusted")
