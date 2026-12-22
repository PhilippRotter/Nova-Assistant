"""Reusable, locale-aware quantity normalization, independent of any device.

Only clearly unit-bound/grouped values are normalized. No intent recognition,
unit conversion, range clamping, decimal rounding or device selection.
"""
import re
from .followups import normalize

_NUMBERS = {"null":0,"ein":1,"eins":1,"eine":1,"one":1,"zwei":2,"two":2,"drei":3,"three":3,"vier":4,"four":4,"fünf":5,"five":5,"sechs":6,"six":6,"sieben":7,"seven":7,"acht":8,"eight":8,"neun":9,"nine":9,"zehn":10,"ten":10,"elf":11,"zwölf":12,"dreizehn":13,"vierzehn":14,"fünfzehn":15,"sechzehn":16,"siebzehn":17,"achtzehn":18,"neunzehn":19,"zwanzig":20,"dreißig":30,"dreissig":30,"vierzig":40,"fünfzig":50,"sechzig":60,"siebzig":70,"achtzig":80,"neunzig":90,"hundert":100,"einhundert":100,"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90,"half":50,"halb":50,"halbe":50}


def number(token):
    token=token.casefold()
    if token.isascii() and token.isdigit() and len(token)<=5:
        return int(token)
    if token in _NUMBERS:
        return _NUMBERS[token]
    a, sep, b=token.partition("und")
    if sep and 1<=_NUMBERS.get(a,0)<=9 and 20<=_NUMBERS.get(b,0)<=90 and _NUMBERS[b]%10==0:
        return _NUMBERS[a]+_NUMBERS[b]
    for scale,base in (("tausend",1000),("hundert",100)):
        a,sep,b=token.partition(scale)
        if sep:
            left=number(a) if a else 1
            right=number(b) if b else 0
            if left is not None and right is not None and 1<=left<=9 and 0<=right<base:
                return left*base+right
    return None


def normalize_quantities(text, units):
    """Normalize German thousands separators immediately before known units.

    Units are supplied by the calling domain. Unbound tokens, decimals,
    signed values, arbitrary IDs and malformed groups are left unchanged.
    E.g. 3.000 / 3 000 Kelvin -> 3000 Kelvin; 3,5 Kelvin stays 3,5.
    The original request must remain available for independent validation.
    """
    phrase=normalize(text)
    if not units:
        return phrase
    tail="(?:"+ "|".join(re.escape(x) for x in sorted(units,key=lambda x:(-len(x),x))) +r")(?!\w)"
    pat=r"(?<![\w.,+\-])([1-9][0-9]{0,2}(?:(?:\.[0-9]{3})+|(?: [0-9]{3})+))(?=\s*"+tail+")"
    phrase=re.sub(pat,lambda m:m[1].replace(".","").replace(" ",""),phrase)
    # A few structurally defined split German number forms (not sentence aliases).
    # Only join a valid compound adjacent to a recognized unit.
    pat=r"(?<!\w)([a-zäöüß]+(?:\s+[a-zäöüß]+){1,4})(?=\s+"+tail+")"
    def join(m):
        parts=m[1].split()
        for i in range(len(parts)-1):
            tail_parts=parts[i:]
            joined="".join(tail_parts)
            if ("tausend" in joined or "hundert" in joined or "und" in joined) and number(joined) is not None:
                return " ".join(parts[:i]+[str(number(joined))])
        return m[1]
    return re.sub(pat,join,phrase)


def unit_integers(text, units):
    """Collect exact adjacent integer values; None means missing/invalid value.

    Preserve punctuation when checking numeric tokens: a fractional value
    like 3,5 must never accidentally be accepted as the integer 5.
    """
    if not units:
        return []
    tail="(?:"+ "|".join(re.escape(x) for x in sorted(units,key=lambda x:(-len(x),x))) +r")(?!\w)"
    values=[]
    for match in re.finditer(r"(?<![a-zäöüß_])"+tail,text):
        prefix=text[:match.start()].rstrip()
        # A unit may follow a number directly (e.g. 30% or 3000kelvin).
        found=re.search(r"(?<![\w.,+\-])([0-9]{1,5}|[a-zäöüß]+)$",prefix)
        values.append(number(found[1]) if found else None)
    if "%" in units:
        # Word-number adjacent to percent is another supported transcription.
        for match in re.finditer(r"(?<=[a-zäöüß])%",text):
            prefix=text[:match.start()]
            found=re.search(r"(?<![\w.,+\-])([a-zäöüß]+)$",prefix)
            values.append(number(found[1]) if found else None)
    return values
