"""Reusable semantic primitives: local target matching and bounded proposal selection.

Device classes supply names (including denied names), ignored generic nouns,
typed candidates and live validators. No service, permission or execution
decision is made here; model replies cannot add entities or parameters.
"""
from dataclasses import dataclass
from difflib import SequenceMatcher
import json
import re
from .approvals import ApprovalError
from .followups import normalize

WORDS = re.compile(r"[\w]+", re.UNICODE)

def inflected(a,b):
    # German adjective endings; never reduce a short room qualifier.
    if a==b:
        return True
    endings=("", "e", "en", "er", "es", "em")
    return any(len(stem)>=6 and b in {stem+x for x in endings}
               for suffix in endings if a.endswith(suffix)
               for stem in (a[:-len(suffix)] if suffix else a,))

@dataclass(frozen=True)
class Target:
    entity: str
    label: str
    evidence: str  # exact, spelling, or context
    span: tuple[int, int]

def words(text):
    return WORDS.findall(normalize(text))


def _one_edit(a,b):
    """Bounded single-character typo; short meaningful words remain strict."""
    if a==b:
        return True
    if min(len(a),len(b))<3 or abs(len(a)-len(b))>1:
        return False
    if len(a)==len(b):
        return sum(x!=y for x,y in zip(a,b))<=1
    if len(a)>len(b):
        a,b=b,a
    for i in range(len(b)):
        if b[:i]+b[i+1:]==a:
            return True
    return False


def _token_alignment(parts,window,ignored):
    """Every meaningful token needs evidence, not just a long shared prefix.

    Also accept a split/merged transcribed word. A short room qualifier
    cannot be replaced by an unrelated color, number or command word.
    """
    p=[t for t in parts if t not in ignored]
    w=[t for t in window if t not in ignored]
    if not p or not w:
        return False
    # Match reordered names one-to-one (not a single word counted twice).
    def unordered(a,b):
        if not a:
            return not b
        return any(unordered(a[1:],b[:i]+b[i+1:]) for i,v in enumerate(b)
                   if a[0]==v or inflected(a[0],v))
    if len(p)==len(w) and unordered(p,w):
        return True
    # Ordered token match with limited splitting/merging and one edit per word.
    seen=set()
    def ordered(i,j):
        if i==len(p) or j==len(w):
            return i==len(p) and j==len(w)
        if (i,j) in seen:
            return False
        seen.add((i,j))
        for a,b in ((1,1),(1,2),(1,3),(2,1),(3,1)):
            if i+a>len(p) or j+b>len(w):
                continue
            left,right="".join(p[i:i+a]),"".join(w[j:j+b])
            if (left==right or (a==b==1 and (_one_edit(left,right) or inflected(left,right)))) and ordered(i+a,j+b):
                return True
        return False
    return ordered(0,0)


def identify_target(text, names, *, ignored=frozenset(), exact_only=False, qualified=(), preferred=(), read_primary=(), read_ancillary=(), qualifiers=()):
    """Find one exact span or one conservative spelling/word-order candidate.

    No fuzzy target can cause confirmation-free execution. Contained exact
    matches are discarded only when a longer match identifies the same span.
    """
    tokens = words(text)
    exact, near = [], []
    for eid, aliases in names.items():
        for alias in aliases:
            parts = words(alias)
            if not parts or not set(parts)-ignored:
                continue
            n = len(parts)
            for i in range(len(tokens)-n+1):
                if tokens[i:i+n] == parts:
                    exact.append((eid, alias, i, i+n))
            if exact_only or n > 6 or not any(len(p)>=4 for p in set(parts)-ignored):
                continue
            for width in range(max(1,n-1),min(n+4,len(tokens)+1)):
                for i in range(len(tokens)-width+1):
                    window = tokens[i:i+width]
                    # Require an exact distinctive anchor, except long single
                    # tokens where a one-character typo is enough to ask.
                    common = (set(parts)&set(window))-ignored
                    a,b = "".join(parts),"".join(window)
                    def significant(seq):
                        return [x for x in seq if x not in ignored]
                    p,w=significant(parts),significant(window)
                    same_parts = len(p)>=2 and len(p)==len(w) and all(
                        any(x==y or inflected(x,y) for y in w) for x in p)
                    close = (len(a)>=7 and abs(len(a)-len(b))<=2 and
                             (common or (n==1 and width==1 and len(a)>=8)) and
                             SequenceMatcher(None,a,b,autojunk=False).ratio()>=.88)
                    # Beugung: require full token alignment with at least one unchanged
                    # token (even a generic noun) and no missing qualifier.
                    grammatical=(len(parts)==len(window) and len(parts)>=2
                                 and any(x==y for x,y in zip(parts,window))
                                 and all(x==y or inflected(x,y) for x,y in zip(parts,window)))
                    if grammatical or ((same_parts or close) and _token_alignment(parts,window,ignored)):
                        near.append((eid,alias,i,i+width))
    def outside_qualifiers(hit):
        return not any(a<=hit[2] and hit[3]<=b for a,b in qualifiers)

    strong=[hit for hit in (*exact,*qualified) if outside_qualifiers(hit)]
    near=[hit for hit in near if outside_qualifiers(hit)]
    if read_primary:
        # A device and its telemetry can share a label. Suppress ancillary
        # duplicates at the same spoken span only, never a second mention.
        spans={hit[2:] for hit in strong if hit[0] in read_primary}
        def independent(hit):
            return hit[0] not in read_ancillary or not any(a<=hit[2] and hit[3]<=b for a,b in spans)
        strong=[hit for hit in strong if independent(hit)]
        near=[hit for hit in near if independent(hit)]
    if preferred:
        # A room distinguishes names at the same spoken span only.
        exact_spans={hit[2:] for hit in strong if hit[0] in preferred}
        near_spans={hit[2:] for hit in near if hit[0] in preferred}
        strong=[hit for hit in strong if hit[0] in preferred or hit[2:] not in exact_spans]
        near=[hit for hit in near if hit[0] in preferred or hit[2:] not in near_spans]
    if strong:
        # Distinct uncontained spans are multiple mentions, including denied targets.
        best = [x for x in strong if not any(y[2]<=x[2] and y[3]>=x[3] and
                    (y[2]<x[2] or y[3]>x[3]) for y in strong)]
        if len({x[0] for x in best}) != 1:
            raise ApprovalError("Ambiguous light target")
        hit=max(best,key=lambda x:(x[3]-x[2],x in exact))
        # Do not let a second independently mentioned fuzzy target go unnoticed.
        # A longer fuzzy window may merely include a neighboring politeness
        # particle or article. That is not evidence for a second light.
        # Exact names, distinct spans and extra meaningful tokens still win
        # over a fuzzy guess, regardless of permission or exposure.
        filler={"bitte","please","das","die","der","den","dem","the","on"}
        def conflicts(x):
            if x[0]==hit[0]:
                return False
            if x[3]<=hit[2] or x[2]>=hit[3]:
                return True
            if x[2]<=hit[2] and x[3]>=hit[3]:
                extra=tokens[x[2]:hit[2]]+tokens[hit[3]:x[3]]
                return bool(set(extra)-filler)
            return False
        if any(conflicts(x) for x in near):
            raise ApprovalError("Multiple light targets")
        return Target(hit[0],hit[1],"exact" if hit in exact else "spelling",(hit[2],hit[3]))
    if near:
        if len({x[0] for x in near}) != 1:
            raise ApprovalError("Ambiguous light target")
        hit=max(near,key=lambda x:x[3]-x[2])
        return Target(hit[0],hit[1],"spelling",(hit[2],hit[3]))
    return None


def unique_pairs(items):
    result={}
    for k,v in items:
        if k in result:
            raise ApprovalError("Duplicate semantic field")
        result[k]=v
    return result


@dataclass(frozen=True)
class Choice:
    operation: str
    value: int | str | None
    transition: int | None = None

    def wire(self):
        return {"operation": self.operation, "value": self.value, "transition": self.transition}


def choice_schema(choices):
    if not 1<=len(choices)<=8:
        raise ApprovalError("Invalid proposal catalog")
    return {"type":"object","properties":{"choice":{"type":"string","enum":["unknown",*(str(i+1) for i in range(len(choices)))]}},
            "required":["choice"],"additionalProperties":False}


class ModelSelectionError(ApprovalError):
    """Malformed or out-of-contract model selection."""


def decode_choice(raw,choices):
    choice_schema(choices)
    try:
        if not isinstance(raw,str) or len(raw)>120:
            raise ValueError()
        data=json.loads(raw,object_pairs_hook=unique_pairs)
        if not isinstance(data,dict) or set(data)!={"choice"} or not isinstance(data["choice"],str):
            raise ValueError()
        value=data["choice"]
        if value=="unknown":
            return None
        if value not in {str(i+1) for i in range(len(choices))}:
            raise ValueError()
        return choices[int(value)-1]
    except (ValueError,TypeError) as err:
        raise ModelSelectionError("Invalid proposal selection") from err
