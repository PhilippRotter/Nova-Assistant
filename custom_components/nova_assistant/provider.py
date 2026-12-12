"""Ollama adapter; no tool calling and no model-controlled URLs."""
import asyncio
from collections import deque
import time
from .core import schema, parse_plan, validate_url, Invalid, exact_read, guard_plan
from .prompt_profiles import resolve

class Ollama:
    def __init__(self, session, options):
        self.session = session
        self.options = options
        self.url = validate_url(options["url"])
        self.stats = deque(maxlen=200)
        self.diagnostics = None
        from .confirmation import Pending
        self.pending = Pending()
        self.last_metrics = {}

    def record(self,seconds,routes,success,utterance="",reply=""):
        if self.diagnostics is not None:
            try:
                self.diagnostics.record(seconds,routes,success,utterance,reply)
            except Exception:
                # Diagnostics are best effort and must not break a completed request.
                pass
        else:
            self.stats.append({"time":int(time.time()),"seconds":round(seconds,3),"routes":list(routes),"success":success})

    async def models(self):
        async with asyncio.timeout(10):
            async with self.session.get(self.url+"/api/tags", allow_redirects=False) as response:
                response.raise_for_status()
                return [m["name"] for m in (await response.json()).get("models", [])]

    async def _chat(self, model, messages, fmt=None):
        data = {"model":model,"messages":messages,"stream":False,"think":False,
                "keep_alive":self.options["keep_alive"],
                "options":{"num_ctx":self.options["context"],"temperature":0,"num_predict":200 if fmt else 300}}
        if fmt:
            data["format"] = fmt
        async with asyncio.timeout(self.options["timeout"]):
            async with self.session.post(self.url+"/api/chat",json=data,allow_redirects=False) as response:
                response.raise_for_status()
                body = await response.json()
        self.last_metrics.update({key:body[key] for key in ('total_duration','load_duration','prompt_eval_duration','prompt_eval_count','eval_duration','eval_count') if type(body.get(key)) is int and body[key]>=0})
        result = body.get("message",{}).get("content")
        if not isinstance(result,str) or not result.strip():
            raise Invalid("Empty model response")
        return result

    async def running_models(self):
        async with asyncio.timeout(5):
            async with self.session.get(self.url+"/api/ps",allow_redirects=False) as response:
                response.raise_for_status()
                body=await response.json()
        return [{k:m[k] for k in ("name","size","size_vram","context_length","expires_at") if k in m}
                for m in body.get("models",[]) if isinstance(m,dict)]

    async def classify(self, text, rules, history=(), *, force_model=False):
        self.last_metrics={"source":"ollama"}
        if not force_model:
            direct=exact_read(text,rules)
            if direct:
                self.last_metrics={"source":"exact_read"}
                return direct
        profile=self.options.get("router_prompt","legacy")
        prompt,revision_hash=resolve(self.options.get("prompt_profiles",[]),profile,rules)
        self.last_metrics["prompt_sha256"]=revision_hash
        self.last_metrics["prompt_profile"]=profile
        self.last_metrics["prompt_chars"]=len(prompt)
        if len(prompt)+len(text)+sum(len(m["content"]) for m in history)>self.options["context"]*3:
            raise Invalid("Intent catalog exceeds the configured context budget")
        messages=[{"role":"system","content":prompt},*history,{"role":"user","content":text[:2000]}]
        raw=await self._chat(self.options["router_model"],messages,schema(list(rules),self.options["max_routes"]))
        return guard_plan(text,parse_plan(raw,rules,self.options["max_routes"]),rules)

    async def knowledge(self,text,language):
        return (await self._chat(self.options["knowledge_model"],[
            {"role":"system","content":"Answer general knowledge briefly in "+language+
             ". No access to home, live sensors, devices, weather or current prices. Never claim to execute actions or invent live readings."},
            {"role":"user","content":text[:2000]}]))[:1800]
