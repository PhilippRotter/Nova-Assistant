"""Opt-in export to locally reviewed Telegram notify entities."""
import asyncio
from dataclasses import dataclass
from html import escape
import re

from .approval_activation import binding, current_policy_matches
from .approval_drafts import digest
from .approvals import ApprovalError, legacy_read_allowed
from .const import DEFAULTS
from .core import parse_rules
from .device_types import shopping_items
from .executor import allowed
from .language_fragments import frame

KEY = "shopping_telegram"
_LIST = r"(?:(?:die|den|meine|meinen|unsere|unseren) )?(?:ein ?kaufs ?liste|ein ?kaufs ?zettel)"
_ADDRESS = rf"(?:mir (?:bitte |mal )?{_LIST}|{_LIST} an (?P<alias>.+?))"
_COMMAND = re.compile(rf"(?:bitte )?(?:(?:schick(?:e|t)?|send(?:e|et)?) (?:bitte |mal )?{_ADDRESS})(?: rüber)?(?: bitte)?")
_POLITE_COMMAND = re.compile(rf"(?:kannst|könntest|würdest) du (?:bitte )?{_ADDRESS} (?:schicken|senden)")
_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_ALIAS = re.compile(r"[^\W\d_]+(?:[ -][^\W\d_]+){0,4}")
_MARKDOWN = re.compile(r"([\\_\*\[\]`])")
_MARKDOWN_V2 = re.compile(r"([\\_\*\[\]\(\)~`>#+\-=|{}.!])")


class ExportReadError(ApprovalError):
    """No reliable list snapshot was available for export."""


@dataclass(frozen=True)
class Export:
    entity: str
    alias: str
    fingerprint: str
    policy: str


def request(text):
    if re.search(r'[;:"„“”«»\n]', text):
        return None
    phrase = frame(text)
    match = _COMMAND.fullmatch(phrase) or _POLITE_COMMAND.fullmatch(phrase)
    if not match:
        return None
    alias = match["alias"]
    return "mir" if alias in {None,"mich","mir"} else alias


def _human(user):
    return user is not None and user.is_active and not getattr(user, "system_generated", False)


def _notify_binding(hass, eid, group):
    from homeassistant.helpers import entity_registry as er

    row = er.async_get(hass).async_get(eid)
    if not row or row.platform != "telegram_bot" or row.disabled_by is not None:
        raise ApprovalError("Telegram endpoint unavailable")
    config = hass.config_entries.async_get_entry(row.config_entry_id)
    subentry_id = getattr(row, "config_subentry_id", None)
    if not config or config.domain != "telegram_bot" or getattr(config.state, "value", None) != "loaded":
        raise ApprovalError("Telegram integration unavailable")
    subentry = config.subentries.get(subentry_id)
    chat_id = subentry.data.get("chat_id") if subentry else None
    mode = config.options.get("parse_mode")
    identity = binding(hass, eid)
    if (type(chat_id) is not int or chat_id == 0 or (chat_id < 0) != group or not identity
            or mode not in {"plain_text", "html", "markdown", "markdownv2"}):
        raise ApprovalError("Telegram endpoint identity unavailable")
    return digest([identity, subentry_id, chat_id, mode]), digest(chat_id), mode


def _list_rule(hass, options, rule_id):
    from homeassistant.helpers import entity_registry as er

    rules = [r for r in parse_rules(options["rules"]) if r.id == rule_id and r.enabled
             and r.operation == "list" and len(r.entities) == 1 and r.required_entities == r.entities]
    if len(rules) != 1:
        raise ApprovalError("Shopping list rule unavailable")
    rule = rules[0]
    row = er.async_get(hass).async_get(rule.entities[0])
    if (not row or row.platform != "shopping_list" or row.disabled_by is not None
            or not legacy_read_allowed(options.get("approval_catalog"), rule)
            or not current_policy_matches(hass, options, rule)):
        raise ApprovalError("Shopping list binding unavailable")
    return rule


async def review(hass, entry, admin, config):
    """Validate the private three-target configuration and bind it to current policy."""
    if not _human(admin) or not admin.is_admin:
        raise ApprovalError("Active administrator required")
    options = {**DEFAULTS, **entry.data, **entry.options}
    if config is None:
        return digest([admin.id, entry.entry_id, options, None]), None
    if type(config) is not dict or set(config) != {"list_rule", "recipients"}:
        raise ApprovalError("Invalid Telegram configuration")
    rule = _list_rule(hass, options, config["list_rule"])
    raw = config["recipients"]
    if type(raw) is not list or len(raw) != 3:
        raise ApprovalError("Three Telegram recipients required")

    approved = {}
    chats = set()
    owners = set()
    subjects = set()
    for row in raw:
        if type(row) is not dict or set(row) != {"alias", "entity_id", "owner", "senders"}:
            raise ApprovalError("Invalid Telegram recipient")
        alias, eid, owner, senders = (row[k] for k in ("alias", "entity_id", "owner", "senders"))
        if (not isinstance(alias, str) or len(alias) > 64 or frame(alias) != alias
                or not _ALIAS.fullmatch(alias) or alias in {*approved, "mir"}
                or not isinstance(eid, str) or not re.fullmatch(r"notify\.[a-z0-9_]{1,180}", eid)
                or (owner is not None and (not isinstance(owner, str) or not _ID.fullmatch(owner)))
                or type(senders) is not list or not 1 <= len(senders) <= 8
                or any(not isinstance(uid, str) or not _ID.fullmatch(uid) for uid in senders)
                or len(set(senders)) != len(senders) or (owner is not None and owner not in senders)):
            raise ApprovalError("Invalid Telegram recipient")
        seal, chat, _ = _notify_binding(hass, eid, owner is None)
        if chat in chats or (owner is not None and owner in owners):
            raise ApprovalError("Duplicate Telegram recipient")
        chats.add(chat)
        if owner is not None:
            owners.add(owner)
        subjects.update(senders)
        approved[alias] = {**row, "binding": seal}
    if len(owners) != 2:
        raise ApprovalError("Two personal recipients and one explicitly reviewed group required")

    users = {uid: await hass.auth.async_get_user(uid) for uid in sorted(subjects | {admin.id})}
    if (options != {**DEFAULTS, **entry.data, **entry.options}
            or not all(_human(u) and u.id == uid for uid,u in users.items())
            or not users[admin.id].is_admin):
        raise ApprovalError("Telegram review changed")
    _list_rule(hass, options, rule.id)
    for row in approved.values():
        if _notify_binding(hass, row["entity_id"], row["owner"] is None)[0] != row["binding"]:
            raise ApprovalError("Telegram endpoint changed")
        for uid in row["senders"]:
            user = users[uid]
            if (rule.users and uid not in rule.users
                    or not user.permissions.check_entity(rule.entities[0], "read")
                    or not user.permissions.check_entity(row["entity_id"], "control")):
                raise ApprovalError("Telegram sender lacks permission")
    result = {"list_rule": rule.id, "recipients": approved}
    return digest([admin.id, entry.entry_id, options, result]), result


async def resolve(hass, context, options, target):
    config = options.get(KEY)
    if not isinstance(config, dict) or not context or not context.user_id:
        raise ApprovalError("Telegram export unavailable")
    user = await hass.auth.async_get_user(context.user_id)
    if not _human(user) or user.id != context.user_id:
        raise ApprovalError("Telegram sender unavailable")
    recipients = config["recipients"]
    if target == "mir":
        aliases = [alias for alias, row in recipients.items() if row["owner"] == user.id]
        if len(aliases) != 1:
            raise ApprovalError("Telegram self-recipient unclear")
        target = aliases[0]
    row = recipients.get(target)
    if not row or user.id not in row["senders"]:
        raise ApprovalError("Telegram recipient unavailable")
    eid = row["entity_id"]
    rule = _list_rule(hass, options, config["list_rule"])
    if not await allowed(hass, context, rule, options):
        raise ApprovalError("Shopping list read not permitted")
    seal, _, mode = _notify_binding(hass, eid, row["owner"] is None)
    state = hass.states.get(eid)
    if (not state or state.state == "unavailable" or seal != row["binding"]
            or not user.permissions.check_entity(eid, "control")):
        raise ApprovalError("Telegram recipient unavailable")
    return rule, Export(eid, target, seal, digest(options)), mode, row["owner"] == user.id


def format_message(rows, mode):
    def format_line(summary):
        text = summary[:200] + ("…" if len(summary) > 200 else "")
        if mode == "html":
            return escape(text)
        if mode == "markdown":
            return _MARKDOWN.sub(lambda m: "\\" + m[0], text)
        if mode == "markdownv2":
            return _MARKDOWN_V2.sub(lambda m: "\\" + m[0], text)
        return text

    lines = ["Einkaufsliste"]
    for _, summary in rows:
        line = "• " + format_line(summary)
        if sum(map(len, lines)) + len(lines) + len(line) > 3000:
            lines.append(f"Weitere offene Einträge: {len(rows) - len(lines) + 1}")
            break
        lines.append(line)
    if not rows:
        lines.append("Keine offenen Einträge")
    return "\n".join(lines)


async def send(hass, context, options, rule, export, *, current):
    # Read only after recipient authorization. Recheck recipient and read permission after I/O.
    try:
        rows = await shopping_items(hass, context, rule.entities[0])
    except ApprovalError:
        raise ExportReadError("Shopping list unavailable") from None
    current_rule, current_export, mode, _ = await resolve(hass, context, options, export.alias)
    if (rule != current_rule or export != current_export or not current()
            or not hass.services.has_service("notify", "send_message")):
        raise ApprovalError("Telegram export changed")
    async with asyncio.timeout(8):
        await hass.services.async_call("notify", "send_message",
            {"entity_id": export.entity, "message": format_message(rows, mode)},
            blocking=True, context=context)
