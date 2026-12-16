"""Lokale, unveränderliche Prompt-Revisionen. Keine Ausführungsberechtigungen."""
import hashlib
import re
from .core import Invalid
from .routing_prompt import PROFILES, build_prompt

MAX_REVISIONS=100
MAX_INSTRUCTIONS=8000
SLUG=re.compile(r"^[a-z][a-z0-9_]{0,31}$")

def digest(instructions):
    return hashlib.sha256(instructions.encode("utf-8")).hexdigest()

def reference(slug, revision):
    return f"custom:{slug}:{revision}"

def validate_text(text, limit):
    if not isinstance(text,str) or not text.strip() or len(text)>limit or any(ord(c)<32 and c not in "\n\r\t" for c in text):
        raise Invalid("Invalid profile text")
    try:
        text.encode("utf-8")
    except UnicodeError as err:
        raise Invalid("Invalid profile text") from err
    return text

def validate_library(records):
    if not isinstance(records,list) or len(records)>MAX_REVISIONS:
        raise Invalid("Invalid profile library")
    seen=set()
    latest={}
    for row in records:
        if not isinstance(row,dict):
            raise Invalid("Invalid profile revision")
        keys=set(row)
        deleted=keys=={"slug","revision","deleted"} and row.get("deleted") is True
        if not deleted and (not {"slug","revision","name","instructions"}<=keys or keys-{"slug","revision","name","instructions","archived","protected"}):
            raise Invalid("Invalid profile revision")
        if not deleted and (any(type(row[k]) is not bool for k in ("archived","protected") if k in row) or (row.get("archived") and row.get("protected"))):
            raise Invalid("Invalid profile status")
        slug,rev=row["slug"],row["revision"]
        if not isinstance(slug,str) or not SLUG.fullmatch(slug) or type(rev) is not int or not 1<=rev<=MAX_REVISIONS:
            raise Invalid("Invalid profile ID")
        if not deleted:
            validate_text(row["name"],80)
            validate_text(row["instructions"],MAX_INSTRUCTIONS)
        if (slug,rev) in seen or rev!=latest.get(slug,0)+1:
            raise Invalid("Invalid revision history")
        seen.add((slug,rev))
        latest[slug]=rev
    return records

def choices(records):
    return (*PROFILES,*(reference(r["slug"],r["revision"]) for r in validate_library(records) if not r.get("deleted") and not r.get("archived")))

def create_revision(records,slug,name,instructions,expected_revision):
    validate_library(records)
    if not isinstance(slug,str) or not SLUG.fullmatch(slug) or type(expected_revision) is not int:
        raise Invalid("Invalid profile ID")
    latest=max((r["revision"] for r in records if r["slug"]==slug),default=0)
    if latest!=expected_revision:
        raise Invalid("Profile revision conflict")
    row={"slug":slug,"revision":latest+1,"name":validate_text(name,80),"instructions":validate_text(instructions,MAX_INSTRUCTIONS)}
    return validate_library([*records,row]),reference(slug,latest+1)

def catalog(records):
    result=[]
    for profile in PROFILES:
        text=build_prompt({},profile).rsplit("\n",1)[0]
        result.append({"id":profile,"name":profile,"builtin":True,"instructions":text,"sha256":digest(text)})
    for r in validate_library(records):
        if r.get("deleted"):
            continue
        result.append({**r,"id":reference(r["slug"],r["revision"]),"builtin":False,"sha256":digest(r["instructions"])})
    return result

def resolve(records,profile,rules):
    if profile in PROFILES:
        prompt=build_prompt(rules,profile)
        instructions=prompt.rsplit("\n",1)[0]
    else:
        row=next((r for r in validate_library(records) if reference(r["slug"],r["revision"])==profile),None)
        if row is None or row.get("deleted") or row.get("archived"):
            raise Invalid("Unknown or archived prompt profile")
        instructions=row["instructions"]
        # The catalog is generated from authorized rules, never from imported data.
        prompt= instructions+"\n"+build_prompt(rules,"legacy").rsplit("\n",1)[1]
    return prompt,digest(instructions)

def validate_scoped_budget(records,profile,rules,context):
    """The provider sends legacy rules together, or exactly one scoped module."""
    catalogs=[{rid:r for rid,r in rules.items() if not r.module}]
    catalogs.extend({rid:r} for rid,r in rules.items() if r.module)
    if any(len(resolve(records,profile,candidate)[0])>context*3 for candidate in catalogs):
        raise Invalid("Intent catalog exceeds the configured context budget")


def export_profile(records,profile):
    row=next((r for r in catalog(records) if r["id"]==profile),None)
    if row is None:
        raise Invalid("Unknown prompt profile")
    return {"version":1,"slug":row.get("slug",row["id"]),"name":row["name"],"instructions":row["instructions"],"source_revision":row.get("revision",0),"sha256":row["sha256"]}

def import_profile(records,payload,slug,expected_revision):
    if not isinstance(payload,dict) or set(payload)!={"version","slug","name","instructions","source_revision","sha256"} or type(payload["version"]) is not int or payload["version"]!=1:
        raise Invalid("Invalid profile export")
    instructions=validate_text(payload["instructions"],MAX_INSTRUCTIONS)
    if payload["sha256"]!=digest(instructions):
        raise Invalid("Profile checksum mismatch")
    if type(payload["source_revision"]) is not int or not 0<=payload["source_revision"]<=MAX_REVISIONS or not isinstance(payload["slug"],str) or not SLUG.fullmatch(payload["slug"]):
        raise Invalid("Invalid profile export")
    return create_revision(records,slug,payload["name"],instructions,expected_revision)

def revision_heads(records):
    """Retain monotonically increasing IDs even after permanent deletion."""
    heads={}
    for row in validate_library(records):
        heads[row["slug"]]=row["revision"]
    return heads

def change_status(records,profile,active,action,expected_sha,expected_archived,expected_protected,confirm_delete=""):
    """Atomic pure transformation; never edit instructions or remove revision IDs."""
    validate_library(records)
    if action not in {"protect","unprotect","archive","restore","delete"}:
        raise Invalid("Invalid profile status action")
    index=next((i for i,r in enumerate(records) if reference(r["slug"],r["revision"])==profile and not r.get("deleted")),None)
    if index is None:
        raise Invalid("Unknown or built-in prompt profile")
    row=records[index]
    if (digest(row["instructions"])!=expected_sha or
            bool(row.get("archived"))!=expected_archived or
            bool(row.get("protected"))!=expected_protected):
        raise Invalid("Profile revision conflict")
    changed=dict(row)
    if action=="protect":
        if row.get("archived"):
            raise Invalid("Restore before protecting")
        changed["protected"]=True
    elif action=="unprotect":
        changed.pop("protected",None)
    elif action=="archive":
        if profile==active or row.get("protected"):
            raise Invalid("Active or protected profile")
        # Always leave a custom rollback choice if one exists.
        alternatives=[r for r in records if r is not row and not r.get("deleted") and not r.get("archived")
                      and reference(r["slug"],r["revision"])!=active]
        if not alternatives:
            raise Invalid("Keep at least one selectable custom rollback revision")
        changed["archived"]=True
    elif action=="restore":
        changed.pop("archived",None)
    else:
        if profile==active or row.get("protected") or not row.get("archived") or confirm_delete!=profile:
            raise Invalid("Archive and explicitly confirm deletion first")
        changed={"slug":row["slug"],"revision":row["revision"],"deleted":True}
    updated=list(records)
    updated[index]=changed
    return validate_library(updated)
