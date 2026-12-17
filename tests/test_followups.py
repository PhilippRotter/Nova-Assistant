"""Synthetic context-boundary tests; no private data or device actions."""
import pathlib
import sys
import types
import unittest

package=types.ModuleType("nova_followup_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_followup_test.approvals import ApprovalError
from nova_followup_test.dynamic_query import Request
from nova_followup_test.followups import Followups, resolve_followup, is_followup, TTL, LIMIT


class FollowupTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.store=Followups(lambda:self.now)
        self.key=("user","session","device")
        self.request=Request("temperature","example room",floor="first")
        self.fp=b"configuration"
    def seed(self):
        token,_=self.store.begin(self.key,self.fp)
        self.store.remember(self.key,token,self.request,"sensor.example",self.fp)
        return token
    def test_closed_grammar(self):
        self.assertEqual(resolve_followup("Und die Luftfeuchtigkeit?",self.request),
                         Request("humidity","example room",floor="first"))
        self.assertEqual(resolve_followup("Und der Luftdruck?",self.request),
                         Request("pressure","example room",floor="first"))
        self.assertEqual(resolve_followup("And in the other room?",self.request),
                         Request("temperature","other room"))
        for q in ("Und gestern?", "Und schalte das Licht ein", "Und der Batteriestand?",
                  "And turn on the light", "Und 22 Grad", "Und die Temperatur und Luftfeuchtigkeit"):
            self.assertTrue(is_followup(q))
            self.assertIsNone(resolve_followup(q,self.request))
        self.assertFalse(is_followup("Wie warm ist es im Raum?"))
        self.assertIsNone(resolve_followup("Und die Temperatur?",None))
        self.assertIsNone(resolve_followup("Und die Temperatur?",Request("battery","room")))
        self.assertIsNone(resolve_followup("Und die Temperatur?",Request("temperature","room","device")))
        for q in ("Und im sensor.fake?", "Und im Bad und in der Küche?", "Und im Bad gestern?"):
            with self.subTest(q=q),self.assertRaises(ApprovalError):
                resolve_followup(q,self.request)
    def test_isolated_and_consumed(self):
        self.seed()
        for key in (("other","session","device"),("user","other","device"),("user","session","other"),(None,"session","device")):
            self.assertIsNone(self.store.begin(key,self.fp)[1])
        token,anchor=self.store.begin(self.key,self.fp)
        self.assertEqual(anchor.request,self.request)
        self.assertEqual(anchor.entity_id,"sensor.example")
        self.assertIsNone(self.store.begin(self.key,self.fp)[1])
        self.store.remember(self.key,token,self.request,"sensor.example",self.fp)
        self.assertIsNone(self.store.begin(self.key,self.fp)[1],"late completion restored old context")
    def test_expiry_and_config_changes(self):
        self.seed()
        self.now+=TTL
        self.assertIsNone(self.store.begin(self.key,self.fp)[1])
        self.seed()
        self.assertIsNone(self.store.begin(self.key,b"changed")[1])
        self.assertEqual(self.store.begin(("user",None,"device"),self.fp),(None,None))
    def test_bounded_and_untrusted_targets(self):
        for i in range(LIMIT+5):
            self.store.begin(("user",str(i),"device"),self.fp)
        self.assertEqual(len(self.store.items),LIMIT)
        token,_=self.store.begin(self.key,self.fp)
        self.store.remember(self.key,token,Request("temperature","room","device"),"sensor.example",self.fp)
        self.assertIsNone(self.store.begin(self.key,self.fp)[1])
