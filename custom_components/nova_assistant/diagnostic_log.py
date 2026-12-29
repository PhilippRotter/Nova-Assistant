"""Bounded local statistics; transcript retention explicitly opt-in."""
import time
import math
from collections import Counter
from uuid import uuid4
from .core import Invalid
from .feedback import OUTCOMES, review_record
from homeassistant.helpers.storage import Store
from .const import DOMAIN

ROUTING_SOURCES=(
    "exact_read","intent_cache","ollama","confirmation","history","dynamic_read",
    "dynamic_history","semantic_measurement","followup_read","followup_history",
    "light_pilot","semantic_light","semantic_light_shadow","device_command",
    "hybrid_local","hybrid_intent","hybrid_cache","clarification","followup_unresolved","unknown",
)


ROUTING_REASONS=frozenset({"collision","category","wrong_room","no_target","unavailable","no_candidates","no_match","policy_denied","clarify_measurement_scope"})


class DiagnosticLog:
    def __init__(self,hass,entry_id,options):
        self.store=Store(hass,1,f"{DOMAIN}.{entry_id}.diagnostics",private=True)
        self.days=options["diagnostic_days"]
        self.include_text=options["diagnostic_text"]
        self.records=[]
    def prune(self):
        cutoff=time.time()-self.days*86400
        self.records=[r for r in self.records if self.days and r["time"]>=cutoff][-500:]
        if not self.include_text:
            self.records=[{k:v for k,v in r.items() if k not in {"utterance","reply"}} for r in self.records]
    async def load(self):
        saved=await self.store.async_load()
        self.records=list((saved or {}).get("records",[]))
        self.prune()
        await self.flush()
    def snapshot(self):
        self.prune()
        return [dict(r) for r in self.records]
    def record(self,seconds,routes,success,utterance="",reply="",timings=None,outcome=None,quality_details=None):
        if not self.days:
            return
        row={"id":uuid4().hex,"outcome":outcome if outcome in OUTCOMES else ("success" if success else "legacy_unknown"),"time":int(time.time()),"seconds":round(seconds,3),"routes":list(routes),"success":bool(success)}
        if timings:
            source=timings.get("source")
            if source in ROUTING_SOURCES:
                row["source"]=source
            reason=timings.get("routing_reason")
            if reason in ROUTING_REASONS:
                row["routing_reason"]=reason
            if timings.get("model_variant") in ("power","full","effect","compound","choice"):
                row["model_variant"]=timings["model_variant"]
            if timings.get("timeout_phase") in ("queue","headers","body"):
                row["timeout_phase"]=timings["timeout_phase"]
            for key in ("queue_seconds","eligibility_seconds","routing_seconds","response_seconds","load_seconds","prompt_eval_seconds","eval_seconds","api_seconds","total_seconds","overhead_seconds"):
                value=timings.get(key)
                if type(value) in {int,float} and math.isfinite(value) and value>=0:
                    row[key]=round(value,6)
        if quality_details:
            row["data_quality"]=quality_details[:15]
        if self.include_text:
            row.update(utterance=utterance[:1000],reply=reply[:1000])
        self.records.append(row)
        self.prune()
        self.store.async_delay_save(lambda:{"records":self.snapshot()},5)
    async def review(self,record_id,verdict,expected_route,valid_read_ids):
        self.prune()
        for i,row in enumerate(self.records):
            if row.get("id")==record_id:
                self.records[i]=review_record(row,verdict,expected_route,valid_read_ids)
                await self.flush()
                return
        raise Invalid("Diagnostic record expired or missing")
    async def flush(self):
        await self.store.async_save({"records":self.snapshot()})
    async def clear(self):
        self.records=[]
        await self.flush()
    def summary(self):
        rows=self.snapshot()
        durations=sorted(r["seconds"] for r in rows)
        def percentile(values,p):
            return values[max(0,math.ceil(p*len(values))-1)] if values else None
        routing=sorted(r["routing_seconds"] for r in rows if "routing_seconds" in r)
        by_source={}
        for source in ROUTING_SOURCES:
            values=sorted(r["routing_seconds"] for r in rows if r.get("source")==source and "routing_seconds" in r)
            if values:
                by_source[source]={"count":len(values),"p50_seconds":percentile(values,.5),"p95_seconds":percentile(values,.95)}
        reasons=Counter(row["routing_reason"] for row in rows if row.get("routing_reason") in ROUTING_REASONS)
        outcomes=Counter(r.get("outcome","legacy_unknown") if r.get("outcome") in OUTCOMES else "legacy_unknown" for r in rows)
        reviews=Counter(r["review"] for r in rows if r.get("review") in {"correct","incorrect","uncertain"})
        quality=Counter(d["status"] for r in rows for d in r.get("data_quality",[]) if d.get("status") in {"ok","fallback","conflict","unavailable","time_skew","history_complete","history_partial","history_unavailable","conflict_unresolved","inconsistent_balance","pv_zero_assumed"})
        return {"data_quality":dict(quality),"outcomes":dict(outcomes),"reviews":dict(reviews),"p50_seconds":percentile(durations,.5),"p95_seconds":percentile(durations,.95),"routing_p50_seconds":percentile(routing,.5),"routing_p95_seconds":percentile(routing,.95),"routing_by_source":by_source,"routing_reasons":dict(reasons),"requests":len(rows),"successful":sum(r["success"] for r in rows),"mean_seconds":round(sum(r["seconds"] for r in rows)/len(rows),3) if rows else None,"retention_days":self.days,"transcript_enabled":self.include_text}
