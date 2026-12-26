"""Phase 2: cache is a performance hint, never a permission or value cache."""
import asyncio
import json
import pathlib
import sys
import types
import unittest
from unittest.mock import patch

ROOT=pathlib.Path(__file__).parents[1]
package=types.ModuleType("nova_phase2_test")
package.__path__=[str(ROOT/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_phase2_test.core import Invalid, parse_rules, exact_read, compact_catalog
from nova_phase2_test.provider import Ollama, CACHE_LIMIT, CACHE_TTL
from nova_phase2_test.const import DEFAULTS

def rule(**kwargs):
    return {"id":"power","label":"Power","entities":["sensor.power"],**kwargs}

def catalog(*rows):
    return {r.id:r for r in parse_rules(list(rows))}

class FakeOllama(Ollama):
    def __init__(self):
        super().__init__(None,dict(DEFAULTS))
        self.calls=0
        self.response=[("power",None)]
    async def _chat(self,model,messages,fmt=None):
        self.calls+=1
        return json.dumps({"routes":[{"id":rid,"value":value} for rid,value in self.response]})

class FastAliases(unittest.TestCase):
    def test_exact_only_and_legacy_compatibility(self):
        rules=catalog(rule(aliases=["current power"],fast_aliases=["how much power now?"]))
        self.assertEqual(exact_read("How much power now?",rules),[("power",None)])
        self.assertEqual(exact_read("current power",rules),[("power",None)])
        self.assertIsNone(exact_read("how much power now and tomorrow?",rules))
        self.assertNotIn("how much power now",json.dumps(compact_catalog(rules)))
    def test_collision_and_write_rejection(self):
        rules=catalog(rule(fast_aliases=["same"]),rule(id="other",aliases=["same"]))
        self.assertEqual(exact_read("same",rules),[("unknown",None)])
        with self.assertRaises(Invalid):
            catalog(rule(operation="on",entities=["light.test"],commands=["turn test on"],fast_aliases=["turn test on"]))
        for bad in ["not a list",[""]*25,[""]]:
            with self.assertRaises(Invalid):
                catalog(rule(fast_aliases=bad))

class CacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.p=FakeOllama()
        self.rules=catalog(rule())
        self.q="How much does the building draw?"
    async def test_repeat_and_force(self):
        for source in ("ollama","intent_cache"):
            self.assertEqual(await self.p.classify(self.q,self.rules),[("power",None)])
            self.assertEqual(self.p.last_metrics["source"],source)
        self.assertEqual(self.p.calls,1)
        await self.p.classify(self.q,self.rules,force_model=True)
        self.assertEqual(self.p.calls,2)
        self.assertEqual(self.p.last_metrics["source"],"ollama")
        self.p.clear_cache()
        await self.p.classify(self.q,self.rules)
        self.assertEqual(self.p.calls,3)
    async def test_context_and_permissions(self):
        await self.p.classify(self.q,self.rules)
        await self.p.classify(self.q,self.rules,[{"role":"user","content":"earlier"}])
        self.assertEqual(self.p.calls,2)
        self.p.response=[("unknown",None)]
        self.assertEqual(await self.p.classify(self.q,{}),[("unknown",None)])
        self.assertEqual(self.p.calls,3)
        changed=catalog(rule(entities=["sensor.other"]))
        self.p.response=[("power",None)]
        await self.p.classify(self.q,changed)
        self.assertEqual(self.p.calls,4)
        self.p.options["router_model"]="another-installed-model"
        await self.p.classify(self.q,changed)
        self.assertEqual(self.p.calls,5)
        self.p.options["router_prompt"]="qwen_v2"
        await self.p.classify(self.q,changed)
        self.assertEqual(self.p.calls,6)
    async def test_never_cache_fallbacks_writes_or_multi(self):
        for fallback in ("unknown","knowledge"):
            self.p.response=[(fallback,None)]
            for _ in range(2):
                await self.p.classify("What does this mean?",self.rules)
        self.assertEqual(self.p.calls,4)
        rules=catalog(rule(),rule(id="other"),rule(id="switch_on",operation="on",entities=["light.test"],commands=["turn test on"]))
        for response,query in [([("switch_on",None)],"turn test on"),([("power",None),("other",None)],"power and other")]:
            self.p.response=response
            for _ in range(2):
                await self.p.classify(query,rules)
        self.assertEqual(self.p.calls,8)
        self.assertEqual(len(self.p._read_cache),0)
    async def test_exact_path_precedes_cache(self):
        rules=catalog(rule(fast_aliases=[self.q]))
        self.assertEqual(await self.p.classify(self.q,rules),[("power",None)])
        self.assertEqual(self.p.calls,0)
        self.assertEqual(self.p.last_metrics["source"],"exact_read")
    async def test_expiry_capacity_and_immutable_hit(self):
        with patch("nova_phase2_test.provider.time.monotonic",return_value=100):
            await self.p.classify(self.q,self.rules)
            hit=await self.p.classify(self.q,self.rules)
            hit.clear()
            self.assertEqual(await self.p.classify(self.q,self.rules),[("power",None)])
        with patch("nova_phase2_test.provider.time.monotonic",return_value=100+CACHE_TTL):
            await self.p.classify(self.q,self.rules)
        self.assertEqual(self.p.calls,2)
        for i in range(CACHE_LIMIT+5):
            await self.p.classify(f"request {i}",self.rules)
        self.assertEqual(len(self.p._read_cache),CACHE_LIMIT)
        self.assertTrue(all(isinstance(key,bytes) and len(key)==32 for key in self.p._read_cache))

class ProviderTimeoutTests(unittest.IsolatedAsyncioTestCase):
    async def test_response_body_deadline_does_not_retry_and_releases_slot(self):
        class Response:
            def raise_for_status(self):
                pass

            async def json(self):
                await asyncio.Event().wait()

        class Request:
            async def __aenter__(self):
                return Response()

            async def __aexit__(self, *exc):
                pass

        class Session:
            calls = 0

            def post(self, *args, **kwargs):
                self.calls += 1
                return Request()

        session = Session()
        provider = Ollama(session, {**DEFAULTS, "timeout": 0.01})
        with self.assertRaises(TimeoutError):
            await provider._chat("synthetic", [])
        self.assertEqual(provider.last_metrics["timeout_phase"], "body")
        self.assertEqual(session.calls, 1)
        self.assertGreater(provider.last_metrics["api_duration"], 0)
        self.assertFalse(provider.chat_lock.locked())

    async def test_queue_deadline_does_not_issue_a_request(self):
        provider = Ollama(None, {**DEFAULTS, "timeout": 0.01})
        async with provider.chat_lock:
            with self.assertRaises(TimeoutError):
                await provider._chat("synthetic", [])
            self.assertEqual(provider.last_metrics["timeout_phase"], "queue")
