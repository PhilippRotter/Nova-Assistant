"""Tests run without a HA instance."""
import types
import pathlib
import sys
import unittest
p=pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant/core.py"
package=types.ModuleType("nova_core_test")
package.__path__=[str(p.parent)]
sys.modules[package.__name__]=package
from nova_core_test import core

def rule(**kwargs):
    return {"id":"power","label":"Power","entities":["sensor.power"],**kwargs}

class CoreTest(unittest.TestCase):
    def setUp(self):
        self.rules={r.id:r for r in core.parse_rules([rule()])}
    def test_valid(self):
        self.assertEqual(core.parse_plan('{"routes":[{"id":"power","value":null}]}',self.rules),[("power",None)])
    def test_unknown(self):
        for raw in ['{"routes":[{"id":"injected","value":null}]}','{"routes":[{"id":"power","value":null,"service":"lock.unlock"}]}','{"routes":[{"id":"power","value":0}]}','{"routes":[{"id":"power","value":NaN}]}','{"routes":[]}','{"routes":[{"id":"unknown","value":null},{"id":"power","value":null}]}']:
            with self.subTest(raw=raw),self.assertRaises(core.Invalid):
                core.parse_plan(raw,self.rules)
    def test_duplicate(self):
        with self.assertRaises(core.Invalid):
            core.parse_rules([rule(),rule()])
    def test_forbidden_domain(self):
        with self.assertRaises(core.Invalid):
            core.parse_rules([rule(entities=["lock.front_door"],operation="on")])
        with self.assertRaises(core.Invalid):
            core.parse_rules([rule(entities=["sensor.power"],attribute="access_token")])
    def test_balance(self):
        r=core.parse_rules([rule(entities=["sensor.grid","sensor.pv","sensor.export"],operation="balance",decimals=0)])[0]
        self.assertEqual(core.calculate(r,["400","150","10"]),"540")
        for values in [["unavailable","0","0"],["0","0","50"],["NaN","0","0"]]:
            with self.assertRaises(core.Invalid):
                core.calculate(r,values)
    def test_price(self):
        r=core.parse_rules([rule(factor=100,decimals=2)])[0]
        self.assertEqual(core.calculate(r,["0.4178"]),"41.78")
    def test_action_bounds(self):
        r=core.parse_rules([rule(entities=["light.test"],operation="brightness",commands=["set test to {value} percent"])])[0]
        for value in ["true","0","101","null"]:
            with self.assertRaises(core.Invalid):
                core.parse_plan('{"routes":[{"id":"power","value":'+value+'}]}',{"power":r})
    def test_explicit_control(self):
        self.assertTrue(core.explicit_control("Bitte schalte das Licht ein"))
        self.assertFalse(core.explicit_control("Schalte das Licht nicht ein"))
        self.assertFalse(core.explicit_control("Schalte das Licht ein?"))
        self.assertFalse(core.explicit_control("Ist das Licht an"))
    def test_write_guard(self):
        r=core.parse_rules([rule(entities=["light.test"],operation="brightness",commands=["set test to {value} percent"])])[0]
        self.assertTrue(core.command_matches("Set test to 25 percent!",r,25))
        self.assertFalse(core.command_matches("Set test to 25 percent",r,26))
        self.assertFalse(core.command_matches("Set another lamp to 25 percent",r,25))
        with self.assertRaises(core.Invalid):
            core.parse_rules([rule(entities=["light.test"],operation="on")])
    def test_compound_write(self):
        a,b=core.parse_rules([rule(id="on_a",entities=["light.a"],operation="on",commands=["turn a on"]),rule(id="off_b",entities=["light.b"],operation="off",commands=["turn b off"])])
        rules={a.id:a,b.id:b}
        self.assertEqual(core.approved_clauses("turn a on and then turn b off",[("on_a",None),("off_b",None)],rules),["turn a on","turn b off"])
        with self.assertRaises(core.Invalid):
            core.approved_clauses("turn a on and then turn b on",[("on_a",None),("off_b",None)],rules)
    def test_todo(self):
        r=core.parse_rules([rule(entities=["todo.shopping"],operation="todo_add",commands=["add {text} to shopping"])])[0]
        self.assertEqual(core.parse_plan('{"routes":[{"id":"power","value":"milk"}]}',{"power":r}),[("power","milk")])
        self.assertTrue(core.command_matches("add milk to shopping",r,"milk"))
        self.assertFalse(core.command_matches("add milk to shopping",r,"bread"))
    def test_reply_template(self):
        self.assertEqual(core.parse_rules([rule(response_template="Power is {value} {unit}.")])[0].response_template,"Power is {value} {unit}.")
        for template in ["{value.__class__}","{value!r}","hello","{value:{unit}}"]:
            with self.assertRaises(core.Invalid):
                core.parse_rules([rule(response_template=template)])
    def test_confirmation_and_knowledge(self):
        self.assertTrue(core.confirmation_answer("Ja bitte!"))
        self.assertFalse(core.confirmation_answer("Nein"))
        self.assertIsNone(core.confirmation_answer("ja, schalte auch die andere Lampe"))
        self.assertTrue(core.confirmation_answer("Ja. Ja!"))
        self.assertFalse(core.confirmation_answer("Nein, nein"))
        for phrase in ("Ja?","Ja, nein","Ja. Schalte die andere Lampe ein"):
            self.assertIsNone(core.confirmation_answer(phrase))
        self.assertTrue(core.knowledge_safe("Warum ist der Himmel blau?"))
        self.assertFalse(core.knowledge_safe("Wie hoch ist unser Stromverbrauch?"))
    def test_exact_read_and_guard(self):
        r=core.parse_rules([rule(aliases=["how much power?"])])[0]
        self.assertEqual(core.exact_read("How much power?",{"power":r}),[("power",None)])
        self.assertIsNone(core.exact_read("how much power and temperature?",{"power":r}))
        self.assertEqual(core.guard_plan("turn on the light",[("power",None)],{"power":r}),[("unknown",None)])
        self.assertEqual(core.guard_plan("how much power?",[("power",None)],{"power":r}),[("power",None)])
        self.assertEqual(core.compact_catalog({"power":r}),[{"id":"power","meaning":"Power","aliases":("how much power?",)}])
    def test_duplicate_read_alias_abstains(self):
        rules={r.id:r for r in core.parse_rules([rule(aliases=["same"]),rule(id="other",aliases=["same"])])}
        self.assertEqual(core.exact_read("Same",rules),[("unknown",None)])
    def test_knowledge_guard_matches_runtime(self):
        self.assertEqual(core.guard_plan("Wie warm ist es bei uns?",[("knowledge",None)],self.rules),[("unknown",None)])
        self.assertEqual(core.guard_plan("Warum ist der Himmel blau?",[("knowledge",None)],self.rules),[("knowledge",None)])
    def test_negated_command_does_not_become_a_read(self):
        for text in ("Schalte das Licht nicht ein", "Schalte das Licht ein?"):
            self.assertEqual(core.guard_plan(text,[("power",None)],self.rules),[("unknown",None)])
            self.assertIsNone(core.exact_read(text,self.rules))
    def test_url(self):
        self.assertEqual(core.validate_url("http://localhost:11434/"),"http://localhost:11434")
        for value in ["file:///tmp/x","http://name:secret@localhost","http://localhost?a=b"]:
            with self.assertRaises(core.Invalid):
                core.validate_url(value)
if __name__=="__main__":
    unittest.main()
