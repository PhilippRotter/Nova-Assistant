"""Local staged draft storage; pure tests with an in-memory HA Store substitute."""
import asyncio
import copy
import pathlib
import sys
import types
import unittest

package = types.ModuleType("nova_draft_test")
package.__path__ = [str(pathlib.Path(__file__).parents[1] / "custom_components/nova_assistant")]
sys.modules[package.__name__] = package
from nova_draft_test.approvals import ApprovalError, SCHEMA
from nova_draft_test.approval_drafts import canonical_draft, digest, DraftStore, DraftConflict


def draft():
    return {"schema": SCHEMA, "status": "draft_not_active", "default_permission": "none",
            "entity_permissions": {"sensor.example": {"area": "room", "permission": "read"}},
            "private_note": "not stored"}


class MemoryStore:
    def __init__(self):
        self.data = None
    async def async_load(self):
        return copy.deepcopy(self.data)
    async def async_save(self, data):
        await asyncio.sleep(0)
        self.data = copy.deepcopy(data)
    async def async_remove(self):
        self.data = None


class DraftTests(unittest.IsolatedAsyncioTestCase):
    async def test_roundtrip_no_activation_and_metadata_stripped(self):
        backend = MemoryStore()
        store = DraftStore(backend)
        self.assertEqual(await store.get(), {"revision": None, "catalog": None})
        raw = draft()
        canonical = canonical_draft(raw)
        saved = await store.save(raw, None, digest(canonical))
        self.assertEqual(saved["catalog"], canonical)
        self.assertNotIn("private_note", saved["catalog"])
        self.assertEqual(saved["catalog"]["status"], "draft_not_active")
        self.assertEqual(await DraftStore(backend).get(), saved)
        raw["entity_permissions"]["sensor.example"]["permission"] = "control"
        self.assertEqual((await store.get())["catalog"], canonical)
        raw["status"] = "active"
        with self.assertRaises(ApprovalError):
            await store.save(raw, saved["revision"], digest(raw))
        self.assertEqual(await store.get(), saved)

    async def test_changed_preview_and_stale_revision(self):
        store = DraftStore(MemoryStore())
        raw = draft()
        old_digest = digest(canonical_draft(raw))
        raw["entity_permissions"]["sensor.example"]["permission"] = "control"
        with self.assertRaises(DraftConflict):
            await store.save(raw, None, old_digest)
        sha = digest(canonical_draft(raw))
        first = await store.save(raw, None, sha)
        with self.assertRaises(DraftConflict):
            await store.save(raw, None, sha)
        cleared = await store.clear(first["revision"])
        self.assertIsNone(cleared["catalog"])
        self.assertNotEqual(cleared["revision"], first["revision"])
        with self.assertRaises(DraftConflict):
            await store.save(raw, first["revision"], sha)
        await store.remove()
        self.assertIsNone((await store.get())["catalog"])

    async def test_concurrent_save_has_one_winner(self):
        store = DraftStore(MemoryStore())
        raw = draft()
        sha = digest(canonical_draft(raw))
        results = await asyncio.gather(store.save(raw, None, sha),
                                       store.save(raw, None, sha),
                                       return_exceptions=True)
        self.assertEqual(sum(isinstance(r, DraftConflict) for r in results), 1)
        self.assertEqual(sum(isinstance(r, dict) for r in results), 1)
        self.assertEqual((await store.get())["catalog"], canonical_draft(raw))

    async def test_corrupt_storage_fails_closed(self):
        backend = MemoryStore()
        backend.data = {"revision": "bad", "catalog": draft()}
        with self.assertRaises(ApprovalError):
            await DraftStore(backend).get()
