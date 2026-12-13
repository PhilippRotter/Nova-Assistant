"""Quality policy: explicit sources, provenance and conservative failure."""
import pathlib
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone

package=types.ModuleType("nova_quality_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_quality_test.data_quality import Sample, parse_quality, select_quality, convert, QualityError, timestamp, quality_entities
from nova_quality_test.core import parse_rules, Invalid

class QualityTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,1,1,tzinfo=timezone.utc)
        self.raw={"unit":"W","minimum":0,"maximum":20000,"tolerance":100,"sources":[
            {"entity_id":"sensor.primary","max_age":60,"kind":"measured","clock":"reported"},
            {"entity_id":"sensor.backup","max_age":120,"kind":"estimated","clock":"updated"}]}
        self.config=parse_quality(self.raw,"sensor.primary")
    def sample(self,value,unit="W",age=0,update_age=None):
        return Sample(value,unit,self.now-timedelta(seconds=age),self.now-timedelta(seconds=age if update_age is None else update_age))
    def select(self,primary,backup):
        return select_quality(self.config,{"sensor.primary":primary,"sensor.backup":backup},self.now)
    def test_primary_unchanged_but_reported(self):
        r=self.select(self.sample("2000",update_age=3600),self.sample("2.05","kW"))
        self.assertEqual((r.status,r.value,r.source),("ok",2000,"sensor.primary"))
    def test_unavailable_stale_and_units(self):
        for primary in (None,self.sample("unavailable"),self.sample(2000,age=61),self.sample(2,"kWh"),self.sample(float("nan")),self.sample(-1),self.sample(2,age=-1)):
            with self.subTest(primary=primary):
                r=self.select(primary,self.sample(2,"kW",age=20))
                self.assertEqual((r.status,r.value,r.kind),("fallback",2000,"estimated"))
        r=self.select(None,self.sample(2,"kW",update_age=121))
        self.assertIsNone(r.value)
        self.assertEqual(r.status,"unavailable")
    def test_conflict_and_real_zero(self):
        r=self.select(self.sample(1000),self.sample(2,"kW"))
        self.assertEqual((r.status,r.value),("conflict",1000))
        self.assertEqual(self.select(self.sample(0),None).value,0)
        self.assertIsNone(self.select(None,None).value)
    def test_conversion_and_validation(self):
        self.assertAlmostEqual(convert(68,"°F","°C"),20)
        self.assertAlmostEqual(convert(42,"ct/kWh","EUR/kWh"),.42)
        with self.assertRaises(QualityError): convert(1,"kWh","W")
        with self.assertRaises(QualityError): parse_quality(self.raw,"sensor.other")
        with self.assertRaises(QualityError): parse_quality({**self.raw,"maximum":float("inf")},"sensor.primary")
        rule={"id":"power","label":"Power","entities":["sensor.primary"],"quality":self.raw}
        self.assertEqual(parse_rules([rule])[0].quality,self.config)
        for extra in ({"factor":100},{"attribute":"temperature"},{"max_age":60},{"response_template":"{value}"},{"operation":"on","commands":["turn on"]}):
            with self.subTest(extra=extra),self.assertRaises(Invalid): parse_rules([{**rule,**extra}])

    def test_capture_is_not_receipt(self):
        raw={**self.raw,"unit":"%","maximum":100,"tolerance":5,"sources":[
            {"entity_id":"sensor.primary","max_age":3600,"kind":"reported","clock":"captured",
             "status_entity":"sensor.status","status_value":"VALID","receipt_entity":"sensor.receipt","receipt_max_age":600},
            {"entity_id":"sensor.backup","max_age":3600,"kind":"estimated","clock":"updated"}]}
        cfg=parse_quality(raw,"sensor.primary")
        self.assertEqual(set(quality_entities(cfg)),{"sensor.primary","sensor.status","sensor.receipt","sensor.backup"})
        def api(age,status="VALID",receipt_age=5):
            return Sample(24,"%",self.now,self.now,self.now-timedelta(seconds=age),status,self.now-timedelta(seconds=receipt_age))
        backup=self.sample(27,"%",age=120)
        for primary in (api(7200),api(100,"INVALID"),api(100,receipt_age=601),api(1,receipt_age=5),self.sample(24,"%")):
            r=select_quality(cfg,{"sensor.primary":primary,"sensor.backup":backup},self.now)
            self.assertEqual((r.source,r.kind,r.status),("sensor.backup","estimated","fallback"))
        r=select_quality(cfg,{"sensor.primary":api(120),"sensor.backup":backup},self.now)
        self.assertEqual((r.value,r.clock,r.age_seconds),(24,"captured",120))
        self.assertIsNone(timestamp("2026-01-01T10:00:00"))
        self.assertIsNone(timestamp("invalid"))
    def test_balance_profiles_and_history_sources(self):
        def q(e):
            return {**self.raw,"sources":[{"entity_id":e,"kind":"measured","clock":"reported","max_age":60}]}
        entities=["sensor.import_power","sensor.production_power","sensor.export_power"]
        counters=["sensor.import_energy","sensor.production_energy","sensor.export_energy"]
        raw={"id":"balance","label":"House power","operation":"balance","entities":entities,
             "operand_quality":[q(e) for e in entities],"max_skew_seconds":20,"history_sources":counters}
        rule=parse_rules([raw])[0]
        self.assertEqual(set(rule.required_entities),set(entities+counters))
        for extra in ({"max_skew_seconds":0},{"operand_quality":[q(e) for e in entities[:2]]},
                      {"history_sources":["sensor.import_energy","sensor.import_energy","sensor.export_energy"]},
                      {"history_sources":["lock.test","sensor.a","sensor.b"]}):
            with self.subTest(extra=extra),self.assertRaises(Invalid): parse_rules([{**raw,**extra}])

    def test_strict_conflict_and_recovery(self):
        cfg=parse_quality({**self.raw,"conflict_policy":"reject"},"sensor.primary")
        samples={"sensor.primary":self.sample(1000),"sensor.backup":self.sample(2000)}
        r=select_quality(cfg,samples,self.now)
        self.assertIsNone(r.value)
        self.assertEqual(r.status,"conflict_unresolved")
        samples["sensor.primary"]=self.sample("unavailable")
        self.assertEqual(select_quality(cfg,samples,self.now).source,"sensor.backup")
        samples["sensor.primary"]=self.sample(2000)
        self.assertEqual(select_quality(cfg,samples,self.now).source,"sensor.primary")
    def test_status_age_validation(self):
        raw={**self.raw,"sources":[{**self.raw["sources"][0],"status_entity":"sensor.health","status_value":"VALID","status_max_age":60},self.raw["sources"][1]]}
        cfg=parse_quality(raw,"sensor.primary")
        for age,expected in [(59,"sensor.primary"),(61,"sensor.backup")]:
            p=Sample(2000,"W",self.now,self.now,status="VALID",status_reported=self.now-timedelta(seconds=age))
            r=select_quality(cfg,{"sensor.primary":p,"sensor.backup":self.sample(2000)},self.now)
            self.assertEqual(r.source,expected)
        with self.assertRaises(QualityError): parse_quality({**self.raw,"conflict_policy":"average"},"sensor.primary")

    def test_explicit_pv_zero_policy(self):
        cfg=parse_quality({**self.raw,"pv_missing_zero":True},"sensor.primary")
        for sample in (None,self.sample("unavailable"),self.sample("unknown"),self.sample(500,age=61),self.sample(500,"kWh"),self.sample(-1),self.sample("bad")):
            r=select_quality(cfg,{"sensor.primary":sample},self.now)
            self.assertEqual((r.value,r.status,r.kind,r.source,r.age_seconds),(0,"pv_zero_assumed","estimated",None,None))
        for value in (0,500):
            r=select_quality(cfg,{"sensor.primary":self.sample(value)},self.now)
            self.assertEqual((r.value,r.status,r.kind),(value,"ok","measured"))
        r=select_quality(cfg,{"sensor.backup":self.sample(400)},self.now)
        self.assertEqual((r.value,r.status),(400,"fallback"))
        self.assertIsNone(self.select(None,None).value)
        for extra in ({"unit":"kWh"},{"minimum":-1},{"pv_missing_zero":"yes"}):
            with self.assertRaises(QualityError): parse_quality({**self.raw,"pv_missing_zero":True,**extra},"sensor.primary")
    def test_pv_zero_only_on_production_operand(self):
        entities=["sensor.import_power","sensor.production_power","sensor.export_power"]
        def q(e,zero=False):
            return {**self.raw,"pv_missing_zero":zero,"sources":[{"entity_id":e,"kind":"measured","clock":"reported","max_age":60}]}
        raw={"id":"balance","label":"House power","operation":"balance","entities":entities,"max_skew_seconds":20}
        for index in range(3):
            config={**raw,"operand_quality":[q(e,i==index) for i,e in enumerate(entities)]}
            if index==1:
                self.assertTrue(parse_rules([config])[0].operand_quality[1].pv_missing_zero)
            else:
                with self.assertRaises(Invalid): parse_rules([config])
