"""Phase 3: diagnostic labels are not automatic semantic judgments."""
import pathlib
import sys
import types
import unittest

ROOT=pathlib.Path(__file__).parents[1]
package=types.ModuleType("nova_feedback_test")
package.__path__=[str(ROOT/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_feedback_test.core import Invalid
from nova_feedback_test.feedback import failure_outcome, review_record, propose_read_alias, rules_digest

class FeedbackTests(unittest.TestCase):
    def test_outcomes(self):
        for err,stage,expected in [
            (Invalid("Unavailable entity"),"execution","data_unavailable"),
            (Invalid("Source units differ"),"execution","data_unavailable"),
            (Invalid("Permission denied"),"execution","policy_rejected"),
            (Invalid("Unknown route"),"routing","invalid_output"),
            (Invalid("Fallback must stand alone"),"routing","invalid_output"),
            (TimeoutError("private address"),"routing","timeout"),
            (RuntimeError("private text"),"execution","execution_error"),
        ]:
            with self.subTest(stage=stage,expected=expected):
                self.assertEqual(failure_outcome(err,stage),expected)
    def test_human_review_is_separate(self):
        row={"id":"example","outcome":"success","routes":["old"],"success":True}
        edited=review_record(row,"incorrect","new",{"new"})
        self.assertEqual(edited["review"],"incorrect")
        self.assertEqual(edited["expected_route"],"new")
        self.assertEqual(edited["routes"],["old"])
        self.assertEqual(edited["outcome"],"success")
        self.assertNotIn("review",row)
        self.assertEqual(review_record(edited,"clear",None,{"new"}),row)
        self.assertNotIn("expected_route",review_record(edited,"correct",None,{"new"}))
    def test_invalid_reviews(self):
        for verdict,target in [("bad",None),("correct","new"),("incorrect","write"),("incorrect","missing"),("clear","new")]:
            with self.subTest(verdict=verdict,target=target),self.assertRaises(Invalid):
                review_record({},""+verdict,target,{"new"})

    def test_learning_preview_is_pure(self):
        rules=[{"id":"power","label":"Power","entities":["sensor.power"],"aliases":["power now"]},
               {"id":"other","label":"Other","entities":["sensor.other"],"enabled":False,"fast_aliases":["occupied phrase"]}]
        row={"review":"incorrect","expected_route":"power"}
        candidate=propose_read_alias(rules,row,"How much power right now?",{"power"})
        self.assertEqual(candidate["case"],{"text":"How much power right now?","expected":["power"]})
        self.assertTrue(candidate["simulation"])
        self.assertEqual(candidate["source"],"exact_read")
        self.assertEqual(candidate["base_sha256"],rules_digest(rules))
        self.assertNotIn("fast_aliases",rules[0])
        self.assertEqual(candidate["rules"][0]["fast_aliases"],["How much power right now?"])
        self.assertEqual(candidate["rules"][1],rules[1])
        for phrase in ("power now?", "OCCUPIED PHRASE!", "turn test on", "ja", "power; other", "x"*101, "line\nnext"):
            with self.subTest(phrase=phrase),self.assertRaises(Invalid):
                propose_read_alias(rules,row,phrase,{"power"})
        with self.assertRaises(Invalid):
            propose_read_alias(rules,row,"new phrase",set())
        with self.assertRaises(Invalid):
            propose_read_alias(rules,{"review":"correct","expected_route":"power"},"new phrase",{"power"})
        self.assertNotEqual(rules_digest(rules),rules_digest(candidate["rules"]))
