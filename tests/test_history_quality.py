"""Historical coverage, boundary and DST tests without HA."""
import pathlib
import sys
import types
import unittest
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
package=types.ModuleType("nova_history_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_history_test.history_quality import parse_window,aggregate_hours,aggregate_energy_balance,split_window,merge_chunks
from nova_history_test.data_quality import QualityError

class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,31,tzinfo=timezone.utc)
        self.start=datetime(2026,12,1,tzinfo=timezone.utc)
    def row(self,h,**values):
        ts=(self.start+timedelta(hours=h)).timestamp()
        return {"start":ts,"end":ts+3600,**values}
    def window(self,a=0,b=3):
        return parse_window((self.start+timedelta(hours=a)).isoformat(),(self.start+timedelta(hours=b)).isoformat(),self.now)
    def test_energy_requires_contiguous_baseline(self):
        rows=[self.row(-1,sum=1000),self.row(0,sum=1500),self.row(1,sum=2000),self.row(2,sum=2200)]
        result=aggregate_hours(rows,self.window(),"energy","Wh","kWh")
        self.assertAlmostEqual(result["value"],1.2)
        self.assertEqual(result["status"],"complete")
        gap=aggregate_hours([rows[0],rows[1],rows[3]],self.window(),"energy","Wh","kWh")
        self.assertEqual((gap["value"],gap["status"],gap["missing_hour_count"]),(.5,"partial",2))
        self.assertIsNone(aggregate_hours(rows[3:],self.window(),"energy","Wh","kWh")["value"])
        self.assertIsNone(aggregate_hours([self.row(-1,sum=100),self.row(0,sum=1)],self.window(0,1),"energy","kWh","kWh")["value"])
    def test_edges_and_mean(self):
        rows=[self.row(0,mean=10),self.row(1,mean=20),self.row(2,mean=30)]
        result=aggregate_hours(rows,self.window(.5,2.5),"mean","°C","°C")
        self.assertEqual((result["value"],result["coverage"],result["excluded_boundary_seconds"]),(20,.5,3600))
        self.assertIsNone(aggregate_hours(rows,self.window(.1,.2),"mean","°C","°C")["value"])
        self.assertEqual(aggregate_hours(rows+[rows[1]],self.window(),"mean","°C","°C")["missing_hour_count"],1)
    def test_timezone_and_dst(self):
        for start,end,hours in [("2026-03-29T00:00:00+01:00","2026-03-30T00:00:00+02:00",23),("2026-10-25T00:00:00+02:00","2026-10-26T00:00:00+01:00",25)]:
            w=parse_window(start,end,self.now)
            self.assertEqual(w.seconds,hours*3600)
            rows=[{"start":w.start.timestamp()+i*3600,"end":w.start.timestamp()+(i+1)*3600,"mean":20} for i in range(hours)]
            self.assertEqual(aggregate_hours(rows,w,"mean","°C","°C")["coverage"],1)
        with self.assertRaises(QualityError): parse_window("2026-01-01","2026-01-02",self.now)
        with self.assertRaises(QualityError): parse_window("2020-01-01T00:00:00+00:00","2026-01-01T00:00:00+00:00",self.now)
        with self.assertRaises(QualityError): aggregate_hours([],self.window(),"energy","W","kWh")

    def test_energy_balance_intersection(self):
        imports=[self.row(-1,sum=0),self.row(0,sum=3),self.row(1,sum=6),self.row(2,sum=9)]
        solar=[self.row(-1,sum=0),self.row(0,sum=1000),self.row(1,sum=2000),self.row(2,sum=3000)]
        exports=[self.row(-1,sum=0),self.row(0,sum=.5),self.row(1,sum=1),self.row(2,sum=1.5)]
        r=aggregate_energy_balance([(imports,"kWh"),(solar,"Wh"),(exports,"kWh")],self.window())
        self.assertEqual((r["value"],r["coverage"],r["status"]),(10.5,1,"complete"))
        r=aggregate_energy_balance([(imports,"kWh"),(solar[:2]+solar[3:],"Wh"),(exports,"kWh")],self.window())
        self.assertEqual((r["value"],r["missing_hour_count"],r["status"]),(3.5,2,"partial"))
        r=aggregate_energy_balance([(imports,"kWh"),([],"Wh"),(exports,"kWh")],self.window())
        self.assertIsNone(r["value"])

    def test_chunk_boundaries_and_weighted_mean(self):
        w=parse_window("2025-01-01T00:30:00+00:00","2026-01-01T00:15:00+00:00",self.now)
        pieces=list(split_window(w))
        self.assertGreater(len(pieces),1)
        self.assertEqual(pieces[0].start,w.start)
        self.assertEqual(pieces[-1].end,w.end)
        for a,b in zip(pieces,pieces[1:]):
            self.assertEqual(a.end,b.start)
            self.assertEqual(a.end.timestamp()%3600,0)
        self.assertEqual(sum(p.seconds for p in pieces),w.seconds)
        a,b=self.window(0,1),self.window(1,3)
        p=aggregate_hours([self.row(0,mean=10)],a,"mean","°C","°C")
        q=aggregate_hours([self.row(1,mean=25),self.row(2,mean=25)],b,"mean","°C","°C")
        r=merge_chunks([p,q],self.window(),"mean")
        self.assertEqual((r["value"],r["coverage"]),(20,1))
        empty=aggregate_hours([],b,"mean","°C","°C")
        r=merge_chunks([p,empty],self.window(),"mean")
        self.assertEqual((r["value"],r["missing_hour_count"],r["status"]),(10,2,"partial"))
    def test_chunk_energy_no_double_count(self):
        from nova_history_test.history_quality import CHUNK_HOURS
        w=parse_window(self.start.isoformat(),(self.start+timedelta(hours=CHUNK_HOURS+2)).isoformat(),self.now+timedelta(days=100))
        pieces=list(split_window(w))
        rows=[self.row(i,sum=i+1) for i in range(-1,CHUNK_HOURS+2)]
        results=[aggregate_hours(rows,p,"energy","kWh","kWh") for p in pieces]
        merged=merge_chunks(results,w,"energy")
        self.assertEqual((merged["value"],merged["coverage"]),(CHUNK_HOURS+2,1))
