"""Ground shopping wording in explicit list grammar and literal item spans."""
import re

from .language_fragments import frame

_LIST = r"(?:die |der |den |dem |meine |meinen |meiner |unserer |unsere )?(?:einkaufsliste|einkaufszettel|{name})"
_COURTESY = (
    r"^(?:bitte[, ]+|(?:kannst|könntest|würdest) du (?:bitte )?|"
    r"ich (?:hätte gerne?|möchte) )"
)
_UNSAFE = re.compile(
    r"\b(?:nicht|nie|weder|ohne|kein\w*|alle|alles|komplett|sämtlich\w*|"
    r"oder|wenn|falls|angenommen|zitiere|ignoriere|dann|danach|morgen|später|"
    r"schalte|ausschalten|einschalten|lösche|entferne|streiche|füge|packe|"
    r"setze|schreibe|notiere|abhaken|abhak\w*|markiere)\b"
)
_ITEM = re.compile(r"[\w][\w -]*(?:[.,][0-9][\w -]*)?", re.UNICODE)
_SEPARATOR = re.compile(r",(?=\s)|\s+und\s+")
_PATTERNS = {
    "shopping_add": (
        r"(?:schreib(?:e)?|setz(?:e)?|pack(?:e)?|notier(?:e)?|tu|leg(?:e)?) (.+?) (?:auf|in) {list}",
        r"füg(?:e)? (.+?) (?:zu|zur|auf) {list} hinzu",
        r"(.+?) (?:auf|in) {list} (?:setzen|schreiben|packen|notieren)",
    ),
    "shopping_complete": (
        r"hak(?:e)? (.+?) (?:auf|in) {list} ab",
        r"(?:markier(?:e)?|erledig(?:e)?) (.+?) (?:auf|in) {list}(?: als (?:erledigt|gekauft))?",
        r"(.+?) (?:auf|in) {list} (?:abhaken|als (?:gekauft|erledigt) markieren)",
    ),
    "shopping_remove": (
        r"(?:streich(?:e)?|entfern(?:e)?|lösch(?:e)?) (.+?) (?:vom |(?:von|aus) ){list}",
        r"(.+?) (?:vom |(?:von|aus) ){list} (?:streichen|entfernen|löschen)",
    ),
}
_READ = (
    r"(?:(?:mir sagen[, ]+|mir verraten[, ]+))?(?:was (?:steht|ist) (?:noch )?(?:auf|in)|was (?:fehlt|brauchen wir) (?:noch )?(?:auf|in)|"
    r"(?:zeig(?:e)?|lies|nenn(?:e)?) (?:mir )?(?:die offenen (?:artikel|einkäufe) (?:auf|in) )?)"
    r" ?{list}(?: vor| steht| ist)?"
)


def items(value):
    return value if isinstance(value, tuple) else (value,)


def item_key(value):
    raw = frame(value)
    return re.sub(r"(?<=\d),(?=\d)", ".", raw)


_QUANTITY_PREFIX = re.compile(
    r"^(?:[0-9]+(?:[.,][0-9]+)?|ein(?:e|en|er)?|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|halb(?:e|en)?) "
    r"(?:(?:kg|kilo(?:gramm)?|g|gramm|l|liter|ml|milliliter|stück|packung(?:en)?|dose(?:n)?|"
    r"flasche(?:n)?|beutel|bund)(?: (?:von|mit))? )?"
)


def article_key(value):
    """Compare a product across explicit leading quantities without merging it."""
    key = item_key(value)
    return _QUANTITY_PREFIX.sub("",key) or key


def valid_items(value):
    batch = items(value)
    return (
        1 <= len(batch) <= 8
        and all(isinstance(x, str) and 1 <= len(x) <= 80 and _ITEM.fullmatch(x)
                and not _UNSAFE.search(x) and not re.fullmatch(r"(?:das|den|die|es|sie)(?: da| dort)?",x)
                and re.search(r"[^\W\d_]", x) for x in batch)
        and len({article_key(x) for x in batch}) == len(batch)
    )


def interpret(text, label):
    """Return an exact operation and literal value, or no grounded interpretation."""
    if re.search(r'[;"„“”«»\n]', text):
        return None
    original = frame(text)
    wish = re.match(r"^ich (?:hätte gerne?|möchte) ", original)
    plain = re.sub(_COURTESY, "", original, count=1)
    plain = re.sub(r"[, ]+(?:bitte|gerne?)$", "", plain, count=1)
    list_pattern = _LIST.format(name=re.escape(frame(label)))
    report = r"(?:mir (?:sagen|verraten)[, ]+)?was (?:noch )?(?:auf|in) {list} (?:steht|ist)"
    if any(re.fullmatch(pattern.replace("{list}",list_pattern),plain) for pattern in (_READ,report)):
        return "shopping_status", "items"
    for operation, patterns in _PATTERNS.items():
        if wish and operation=="shopping_add":
            patterns=(*patterns,r"(.+?) (?:auf|in) {list}")
        for pattern in patterns:
            match = re.fullmatch(pattern.replace("{list}", list_pattern), plain)
            if not match:
                continue
            batch = tuple(part.strip() for part in _SEPARATOR.split(match[1]))
            value = batch[0] if len(batch) == 1 else batch
            if not valid_items(value):
                return None
            return operation, value
    return None


def list_only(text):
    """Reserve list edits and readings for list handling when no plan survived."""
    return bool(re.search(r"\b(?:einkaufsliste|einkaufszettel)\b", frame(text)))


def reporting_only(text):
    """Keep existing list-read proposals for unparsed indirect questions."""
    return bool(re.search(r"^(?:was (?:haben wir|steht|ist|brauchen wir|fehlt)|"
                          r"(?:kannst|könntest) du mir (?:sagen|verraten)[, ]+was)\b",frame(text)))
