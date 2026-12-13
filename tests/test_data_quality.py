"""Quality policy: explicit sources, provenance and conservative failure."""
import pathlib
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone

package=types.ModuleType("nova_quality_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_quality_test.data_quality import Sample, parse_quality, select_quality, convert, QualityError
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
