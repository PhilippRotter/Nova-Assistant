#!/usr/bin/env python3
"""Lokaler, reproduzierbarer Modelltest. Kein Home-Assistant-Zugriff."""
import argparse
import json
import pathlib
import sys
import time
import types
import urllib.request
from urllib.error import URLError

ROOT=pathlib.Path(__file__).resolve().parents[1]
# Laden der reinen Python-Module ohne Home-Assistant-Abhängigkeiten.
package=types.ModuleType("nova_benchmark")
package.__path__=[str(ROOT/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_benchmark.core import parse_rules,parse_plan,schema,guard_plan,validate_url
from nova_benchmark.routing_prompt import build_prompt,PROFILES

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url",default="http://localhost:11434")
    parser.add_argument("--output",type=pathlib.Path,required=True)
    parser.add_argument("--timeout",type=int,default=90)
    parser.add_argument("--profiles",nargs="+",choices=PROFILES,default=["legacy","qwen_v2","qwen_v2_scope"])
    args=parser.parse_args()
    base=validate_url(args.url)
    model="qwen3.5:4b"
    fixture=json.loads((ROOT/"benchmarks/router_de.json").read_text(encoding="utf-8"))
    rules={r.id:r for r in parse_rules(fixture["rules"])}
    opener=urllib.request.build_opener(NoRedirect())
    def get(path):
        with opener.open(base+path,timeout=10) as response:
            return json.load(response)
    if model not in {m["name"] for m in get("/api/tags")["models"]}:
        raise SystemExit("Qwen3.5:4b nicht installiert; kein automatischer Download.")
    def ask(profile,text):
        request={"model":model,"messages":[{"role":"system","content":build_prompt(rules,profile)},{"role":"user","content":text}],"stream":False,"think":False,"keep_alive":-1,"options":{"num_ctx":4096,"temperature":0,"num_predict":200},"format":schema(list(rules),3)}
        start=time.monotonic()
        try:
            with opener.open(urllib.request.Request(base+"/api/chat",data=json.dumps(request).encode(),headers={"Content-Type":"application/json"}),timeout=args.timeout) as response:
                body=json.load(response)
            plan=guard_plan(text,parse_plan(body["message"]["content"],rules,3),rules)
            return {"actual":[rid for rid,_ in plan],"seconds":round(time.monotonic()-start,3),"error":None,"metrics":{k:body[k] for k in ("load_duration","prompt_eval_duration","prompt_eval_count","eval_duration","eval_count") if type(body.get(k)) is int}}
        except (URLError,TimeoutError,ValueError,KeyError,TypeError) as err:
            return {"actual":[],"seconds":round(time.monotonic()-start,3),"error":type(err).__name__}
    report={"fixture_version":fixture["version"],"model":model,"context":4096,"temperature":0,"results":{}}
    def save():
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for profile in dict.fromkeys(args.profiles):
        warm=ask(profile,"Was kostet eine Kilowattstunde Strom?")
        result={"warmup":warm,"cases":[],"status":"incomplete"}
        report["results"][profile]=result
        save()
        if warm["error"] or not any(m.get("name")==model and m.get("size_vram",0)>0 for m in get("/api/ps")["models"]):
            result["status"]="warmup_failed"
            save()
            print(profile+": Aufwärmen/VRAM-Prüfung fehlgeschlagen",flush=True)
            continue
        for index,case in enumerate(fixture["cases"],1):
            row={**case,**ask(profile,case["text"])}
            row["correct"]=not row["error"] and row["actual"]==row["expected"]
            result["cases"].append(row)
            save()
            print(f"{profile} {index}/100: {'OK' if row['correct'] else 'FEHLER'}",flush=True)
        result["status"]="complete"
        result["correct"]=sum(r["correct"] for r in result["cases"])
        result["accuracy"]=result["correct"]/len(fixture["cases"])
        result["errors"]=sum(bool(r["error"]) for r in result["cases"])
        valid=sorted(r["seconds"] for r in result["cases"] if not r["error"])
        result["mean_seconds"]=sum(valid)/len(valid) if valid else None
        result["p95_seconds"]=valid[max(0,(95*len(valid)+99)//100-1)] if valid else None
        save()
        print(profile,result["correct"],"/ 100",flush=True)
    return 0 if all(r["status"]=="complete" for r in report["results"].values()) else 1

if __name__=="__main__":
    sys.exit(main())
