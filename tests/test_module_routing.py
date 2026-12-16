"""Synthetic read-module scope and provider regression tests; no HA data."""
import json
import pathlib
import sys
import types
import unittest

package=types.ModuleType("nova_module_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_module_test.core import Invalid, parse_rules, module_scope
from nova_module_test.const import DEFAULTS
from nova_module_test.provider import Ollama

def row(rid="flow", **kwargs):
    return {"id":rid,"label":rid,"operation":"read","entities":["sensor.example"],**kwargs}

def catalog(*rows):
    return {r.id:r for r in parse_rules(list(rows))}

def flow(**kwargs):
    return row("flow",module="heating",module_topics=[["heizung","vorlauf"]],**kwargs)

class ModuleTest(unittest.TestCase):
    def test_explicit_scope_and_legacy(self):
        rules=catalog(flow(aliases=["Heizungsvorlauf"]),row("legacy",aliases=["Vorlauf der Heizung"]))
        self.assertEqual(module_scope("Wie warm ist der Vorlauf der Heizung?",rules),("flow",))
        self.assertEqual(module_scope("Heizungsvorlauf?",rules),("flow",))
        self.assertIsNone(module_scope("Vorlauf der Heizung",rules))
        self.assertIsNone(module_scope("Heizungsanlage Vorlauf",rules))
        self.assertIsNone(module_scope("Heizung",rules))
    def test_ambiguity_even_when_disabled(self):
        rules=catalog(flow(),row("other",module="heating",module_topics=[["heizung","vorlauf"]],enabled=False))
        self.assertEqual(module_scope("Vorlauf der Heizung",rules),())
    def test_invalid_module_or_writes(self):
        for config in (row(module="unknown"),row(module_topics=[["foo"]]),row(module="heating",module_topics="bad"),
                       row(module="lighting",operation="on",entities=["light.example"],commands=["turn light on"]),
                       row(module="security",operation="frigate_events",entities=["camera.example"],camera_name="example")):
            with self.assertRaises(Invalid):
                catalog(config)
        self.assertEqual(catalog(row(module="lighting",entities=["switch.example"]))["flow"].module,"lighting")
        with self.assertRaises(Invalid):
            catalog(row(entities=["switch.example"]))

class Fake(Ollama):
    def __init__(self):
        super().__init__(None,dict(DEFAULTS))
        self.calls=[]
        self.answer="unknown"
    async def _chat(self,model,messages,fmt=None):
        self.calls.append((messages,fmt))
        return json.dumps({"routes":[{"id":self.answer,"value":None}]})

class ModuleProvider(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.p=Fake()
        self.rules=catalog(flow(aliases=["Heizungsvorlauf"]),row("legacy"))
    async def test_only_one_candidate_sent(self):
        self.p.answer="flow"
        self.assertEqual(await self.p.classify("Vorlauf der Heizung?",self.rules),[("flow",None)])
        self.assertNotIn('"id":"legacy"',self.p.calls[0][0][0]["content"])
        self.assertEqual(self.p.calls[0][1]["properties"]["routes"]["items"]["properties"]["id"]["enum"],["flow","unknown","knowledge"])
        self.p.answer="legacy"
        self.assertEqual(await self.p.classify("Andere Frage",self.rules),[("legacy",None)])
        self.assertNotIn('"id":"flow"',self.p.calls[1][0][0]["content"])
    async def test_denial_and_commands(self):
        only_legacy={"legacy":self.rules["legacy"]}
        for question in ("Vorlauf der Heizung?", "Heizungsvorlauf"):
            self.assertEqual(await self.p.classify(question,only_legacy,configured_rules=self.rules),[("unknown",None)])
        self.assertEqual(await self.p.classify("Stelle den Vorlauf der Heizung höher",self.rules),[("unknown",None)])
        self.assertFalse(self.p.calls)
    async def test_exact_and_forced_model(self):
        self.assertEqual(await self.p.classify("Heizungsvorlauf",self.rules),[("flow",None)])
        self.assertFalse(self.p.calls)
        self.p.answer="knowledge"
        self.assertEqual(await self.p.classify("Heizungsvorlauf",self.rules,force_model=True),[("unknown",None)])
        self.p.answer="legacy"
        with self.assertRaises(Invalid):
            await self.p.classify("Heizungsvorlauf",self.rules,force_model=True)
