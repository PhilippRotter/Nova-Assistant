"""Bounded local statistics; transcript retention explicitly opt-in."""
import time
from homeassistant.helpers.storage import Store
from .const import DOMAIN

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
    def record(self,seconds,routes,success,utterance="",reply=""):
        if not self.days:
            return
        row={"time":int(time.time()),"seconds":round(seconds,3),"routes":list(routes),"success":bool(success)}
        if self.include_text:
            row.update(utterance=utterance[:1000],reply=reply[:1000])
        self.records.append(row)
        self.prune()
        self.store.async_delay_save(lambda:{"records":self.snapshot()},5)
    async def flush(self):
        await self.store.async_save({"records":self.snapshot()})
    async def clear(self):
        self.records=[]
        await self.flush()
    def summary(self):
        rows=self.snapshot()
        return {"requests":len(rows),"successful":sum(r["success"] for r in rows),"mean_seconds":round(sum(r["seconds"] for r in rows)/len(rows),3) if rows else None,"retention_days":self.days,"transcript_enabled":self.include_text}
