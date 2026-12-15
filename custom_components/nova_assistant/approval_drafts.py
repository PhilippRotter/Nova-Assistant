"""Private, explicitly staged approval drafts; never a runtime permission source."""
import asyncio
import hashlib
import json
from uuid import uuid4

from .approvals import ApprovalError, SCHEMA, parse_catalog
from .const import DOMAIN


def canonical_draft(raw):
    """Retain only validated permission data, not arbitrary import metadata."""
    catalog = parse_catalog(raw)
    if catalog.status != "draft_not_active":
        raise ApprovalError("Only inactive drafts may be imported")
    entries = {}
    for eid, approval in sorted(catalog.entries.items()):
        row = {"area": approval.area, "permission": approval.permission}
        if approval.members:
            row.update(group_members_expected=list(approval.members),
                       group_members_do_not_inherit_permission=True)
        if approval.guard:
            row["implementation_guard"] = approval.guard
        if approval.primary_measurement:
            row["primary_measurement"] = approval.primary_measurement
        entries[eid] = row
    result={"schema": SCHEMA, "status": "draft_not_active",
            "default_permission": "none", "entity_permissions": entries}
    if catalog.require_primary_room_measurements:
        result["require_primary_room_measurements"]=True
    return result


def digest(draft):
    return hashlib.sha256(json.dumps(draft, sort_keys=True, ensure_ascii=True,
                                     separators=(",", ":")).encode("ascii")).hexdigest()


class DraftConflict(ApprovalError):
    """A different draft revision was saved since the administrator read it."""


class DraftStore:
    """Serialize writes across panels; revisions are opaque and never reused."""

    def __init__(self, store):
        self.store = store
        self.lock = asyncio.Lock()

    async def _read(self):
        data = await self.store.async_load()
        if data is None:
            return {"revision": None, "catalog": None}
        if (not isinstance(data, dict) or set(data) != {"revision", "catalog"}
                or not isinstance(data["revision"], str)
                or len(data["revision"]) != 32):
            raise ApprovalError("Invalid stored draft")
        return {"revision": data["revision"], "catalog": (
            canonical_draft(data["catalog"]) if data["catalog"] is not None else None)}

    async def get(self):
        async with self.lock:
            return await self._read()

    async def save(self, raw, expected_revision, expected_digest):
        draft = canonical_draft(raw)
        if digest(draft) != expected_digest:
            raise DraftConflict("Preview changed")
        async with self.lock:
            current = await self._read()
            if current["revision"] != expected_revision:
                raise DraftConflict("Draft changed")
            result = {"revision": uuid4().hex, "catalog": draft}
            await self.store.async_save(result)
            return result

    async def clear(self, expected_revision):
        async with self.lock:
            current = await self._read()
            if current["revision"] != expected_revision:
                raise DraftConflict("Draft changed")
            result = {"revision": uuid4().hex, "catalog": None}
            await self.store.async_save(result)
            return result

    async def remove(self):
        async with self.lock:
            await self.store.async_remove()


def draft_store(hass, entry_id):
    """HA-managed private storage; independent from config options and reloads."""
    from homeassistant.helpers.storage import Store
    stores = hass.data.setdefault(f"{DOMAIN}.approval_drafts", {})
    if entry_id not in stores:
        stores[entry_id] = DraftStore(Store(
            hass, 1, f"{DOMAIN}.{entry_id}.approval_draft", private=True))
    return stores[entry_id]
