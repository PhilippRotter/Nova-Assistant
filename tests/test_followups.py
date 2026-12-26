"""Synthetic context-boundary tests; no private data or device actions."""
import pathlib
import sys
import types
import unittest
from datetime import datetime, timezone

package=types.ModuleType("nova_followup_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_followup_test.approvals import ApprovalError
from nova_followup_test.dynamic_query import Request
from nova_followup_test.followups import (Followups, resolve_followup, is_followup, TTL, LIMIT,
    historical_followup, PeriodClarification, aggregation_reply, missing_room, room_reply, Clarification, is_topic_reply, is_period_reply)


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
    def test_yesterday_average_keeps_room_and_quantity(self):
        request=Request("temperature","beispielraum")
        now=datetime(2026,1,15,12,tzinfo=timezone.utc)
        h=historical_followup("Und gestern im Durchschnitt?",request,now)
        self.assertEqual(h.request,request)
        self.assertEqual(h.aggregation,"mean")
        self.assertEqual(h.window.start.date().isoformat(),"2026-01-14")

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
    def test_generalized_fragments_preserve_context_boundaries(self):
        for phrase in ("Luftfeuchtigkeit?", "Wie sieht es mit der Luftfeuchtigkeit aus?", "Und jetzt bitte die Luftfeuchtigkeit?"):
            with self.subTest(phrase=phrase):
                self.assertTrue(is_topic_reply(phrase))
                self.assertEqual(resolve_followup(phrase,self.request),Request("humidity","example room",floor="first"))
                self.assertIsNone(resolve_followup(phrase,None))
        self.assertEqual(resolve_followup("Und bitte im anderen Raum?",self.request),Request("temperature","anderen raum"))
        self.assertEqual(room_reply("Bitte im Beispielraum","temperature"),Request("temperature","beispielraum"))
        for phrase in ("Nicht Luftfeuchtigkeit?", "Luftfeuchtigkeit und Temperatur", "Schalte die Heizung ein", "Luftfeuchtigkeit gestern"):
            self.assertFalse(is_topic_reply(phrase))
            self.assertIsNone(resolve_followup(phrase,self.request))

    def test_generalized_period_fragments(self):
        now=datetime(2026,1,15,12,tzinfo=timezone.utc)
        self.assertTrue(is_period_reply("Gestern bitte",now))
        self.assertIsInstance(historical_followup("Gestern bitte",self.request,now),PeriodClarification)
        result=historical_followup("Durchschnittlich in den letzten vier und zwanzig Stunden",self.request,now)
        self.assertEqual(result.window.seconds,86400)
        for phrase in ("In den letzten halb Stunden","In den letzten 3,5 Stunden","Gestern und morgen","Morgen"):
            self.assertFalse(is_period_reply(phrase,now))
            self.assertIsNone(historical_followup(phrase,self.request,now))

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

    def test_historical_followups(self):
        now=datetime(2026,1,15,12,tzinfo=timezone.utc)
        pending=historical_followup("Und gestern?",self.request,now)
        self.assertIsInstance(pending,PeriodClarification)
        self.assertEqual(pending.window.seconds,86400)
        q=aggregation_reply("Maximum",self.request,pending.window)
        self.assertEqual((q.request,q.aggregation,q.window),(self.request,"max",pending.window))
        self.assertEqual(historical_followup("Und gestern maximal?",self.request,now),q)
        self.assertEqual(historical_followup("Und maximal gestern?",self.request,now),q)
        changed=historical_followup("Und vorgestern?",self.request,now,q)
        self.assertEqual(changed.aggregation,"max")
        self.assertEqual(changed.window.end,q.window.start)
        self.assertEqual(historical_followup("Und minimal?",self.request,now,q).aggregation,"min")
        for text in ("Und morgen?", "Und gestern und heute?", "Und gestern maximal und minimal?",
                     "Und gestern maximal schalte das Licht ein", "Und gestern sensor.fake"):
            self.assertIsNone(historical_followup(text,self.request,now))
        self.assertIsNone(aggregation_reply("Maximum und Licht an",self.request,pending.window))
        self.assertIsNone(historical_followup("Und gestern?",Request("battery","room"),now))

    def test_room_clarification(self):
        self.assertEqual(missing_room("Wie warm ist es?"),"temperature")
        self.assertEqual(missing_room("What is the humidity?"),"humidity")
        self.assertIsNone(missing_room("Wie warm ist es im Raum?"))
        self.assertEqual(room_reply("Im Beispielraum","temperature"),Request("temperature","beispielraum"))
        self.assertIsNone(room_reply("Schalte das Licht ein","temperature"))
        with self.assertRaises(ApprovalError):
            room_reply("Im Bad und im Wohnzimmer","temperature")
        token,_=self.store.begin(self.key,self.fp)
        self.store.clarify_room(self.key,token,"humidity",self.fp)
        self.assertIsNone(self.store.begin(("other","session","device"),self.fp)[1])
        _,anchor=self.store.begin(self.key,self.fp)
        self.assertIsInstance(anchor,Clarification)
        self.assertEqual(anchor.measurement,"humidity")
        self.assertIsNone(self.store.begin(self.key,self.fp)[1])
