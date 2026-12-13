"""Unveränderliche Revisionen, Importprüfung und Katalogintegrität."""
import pathlib
import sys
import types
import unittest
ROOT=pathlib.Path(__file__).parents[1]
package=types.ModuleType("nova_library_test")
package.__path__=[str(ROOT/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_library_test.core import Invalid,parse_rules
from nova_library_test.routing_prompt import PROFILES,build_prompt
from nova_library_test.prompt_profiles import choices,create_revision,catalog,resolve,export_profile,import_profile,revision_heads,change_status,digest

class PromptProfiles(unittest.TestCase):
    def setUp(self):
        self.rules={r.id:r for r in parse_rules([{"id":"test","label":"Test","entities":["sensor.private"]}])}
    def test_revision_and_rollback(self):
        records,a=create_revision([],"trial","Trial","Instructions A",0)
        updated,b=create_revision(records,"trial","Trial","Instructions B",1)
        self.assertEqual(len(records),1)
        self.assertEqual(a,"custom:trial:1")
        self.assertEqual(b,"custom:trial:2")
        self.assertNotEqual(resolve(updated,a,self.rules),resolve(updated,b,self.rules))
        self.assertEqual(resolve(updated,a,self.rules),resolve(records,a,self.rules))
        with self.assertRaises(Invalid):
            create_revision(updated,"trial","Trial","Concurrent edit",1)
        self.assertEqual(choices(updated),(*PROFILES,a,b))
    def test_builtin_and_catalog(self):
        for profile in PROFILES:
            self.assertEqual(resolve([],profile,self.rules)[0],build_prompt(self.rules,profile))
        records,ref=create_revision([],"legacy","Custom","Test instructions",0)
        prompt,_=resolve(records,ref,self.rules)
        self.assertTrue(prompt.startswith("Test instructions\n"))
        self.assertEqual(prompt.rsplit("\n",1)[1],build_prompt(self.rules,"legacy").rsplit("\n",1)[1])
        self.assertNotIn("sensor.private",prompt)
        self.assertNotEqual(ref,"legacy")
    def test_export_import(self):
        records,ref=create_revision([],"trial","Trial","Example\ntext",0)
        payload=export_profile(records,ref)
        updated,copy=import_profile(records,payload,"copy",0)
        self.assertEqual(resolve(records,ref,self.rules),resolve(updated,copy,self.rules))
        for bad in [{**payload,"instructions":"tampered"},{**payload,"extra":True},{**payload,"version":True}]:
            with self.assertRaises(Invalid):
                import_profile([],bad,"copy",0)
        for text in ["","\x00","x"*8001]:
            with self.assertRaises(Invalid):
                create_revision([],"trial","Trial",text,0)
        with self.assertRaises(Invalid):
            resolve([],"custom:missing:1",self.rules)
    def test_invalid_slug_and_history(self):
        for slug in ["bad:1","Upper","../test","x"*33]:
            with self.assertRaises(Invalid):
                create_revision([],slug,"Trial","Text",0)
        records,ref=create_revision([],"test","Trial","Text",0)
        with self.assertRaises(Invalid):
            choices([{**records[0],"revision":2}])

    def test_archive_delete_and_protected_rollback(self):
        rows,a=create_revision([],"trial","A","Instructions A",0)
        rows,b=create_revision(rows,"trial","B","Instructions B",1)
        rows,c=create_revision(rows,"trial","C","Instructions C",2)
        def change(records,profile,action,archived=False,protected=False,confirm=""):
            row=next(r for r in catalog(records) if r["id"]==profile)
            return change_status(records,profile,c,action,row["sha256"],archived,protected,confirm)
        protected=change(rows,a,"protect")
        with self.assertRaises(Invalid):
            change(protected,a,"archive",protected=True)
        with self.assertRaises(Invalid):
            change(protected,c,"archive")
        archived=change(protected,b,"archive")
        self.assertNotIn(b,choices(archived))
        self.assertIn(a,choices(archived))
        self.assertTrue(next(r for r in catalog(archived) if r["id"]==b)["archived"])
        self.assertEqual(export_profile(archived,b),export_profile(rows,b))
        with self.assertRaises(Invalid):
            resolve(archived,b,self.rules)
        with self.assertRaises(Invalid):
            change(archived,b,"restore")  # stale status
        restored=change(archived,b,"restore",archived=True)
        self.assertEqual(resolve(restored,b,self.rules),resolve(rows,b,self.rules))
        with self.assertRaises(Invalid):
            change(archived,b,"delete",archived=True)
        deleted=change(archived,b,"delete",archived=True,confirm=b)
        self.assertEqual(deleted[1],{"slug":"trial","revision":2,"deleted":True})
        self.assertEqual(revision_heads(deleted),{"trial":3})
        self.assertNotIn(b,[r["id"] for r in catalog(deleted)])
        with self.assertRaises(Invalid):
            export_profile(deleted,b)
        with self.assertRaises(Invalid):
            change_status(deleted,a,c,"archive",digest("Instructions A"),False,True)
        updated,d=create_revision(deleted,"trial","D","Instructions D",3)
        self.assertEqual(d,"custom:trial:4")
        self.assertEqual(resolve(updated,c,self.rules),resolve(rows,c,self.rules))
    def test_latest_deleted_and_no_rollback(self):
        rows,a=create_revision([],"trial","A","Instructions A",0)
        rows,b=create_revision(rows,"trial","B","Instructions B",1)
        with self.assertRaises(Invalid):
            change_status(rows,b,a,"archive",digest("Instructions B"),False,False)
        archived=change_status(rows,b,"legacy","archive",digest("Instructions B"),False,False)
        deleted=change_status(archived,b,"legacy","delete",digest("Instructions B"),True,False,b)
        self.assertEqual(revision_heads(deleted),{"trial":2})
        new,c=create_revision(deleted,"trial","C","Instructions C",2)
        self.assertEqual(c,"custom:trial:3")
        with self.assertRaises(Invalid):
            change_status(new,"legacy",a,"archive","",False,False)
