"""Synthetic tests only: no household identifiers or voice samples."""
import pathlib
import sys
import types
import unittest
from types import SimpleNamespace

package = types.ModuleType("nova_approval_test")
package.__path__ = [str(pathlib.Path(__file__).parents[1] / "custom_components/nova_assistant")]
sys.modules[package.__name__] = package
from nova_approval_test.approvals import (
    ApprovalError, Profile, SCHEMA, legacy_read_allowed, parse_catalog, resolve_read,
)


def raw(entries=None, status="active"):
    return {"schema": SCHEMA, "status": status, "default_permission": "none",
            "entity_permissions": entries if entries is not None else {
                "sensor.demo_temp": {"area": "demo", "permission": "read"},
                "light.demo": {"area": "demo", "permission": "control"},
            }}


def rule(target="sensor.demo_temp", op="read", dependencies=(), quality=None):
    return SimpleNamespace(entities=(target,), operation=op,
                           required_entities=(target, *dependencies),
                           quality=quality, operand_quality=())


def profile(entity="sensor.demo_temp", area_id="demo", area="Example", floor="First",
            device="Thermometer", measurement="Temperature"):
    return Profile(entity, area_id, (area,), (floor,), (device,), (measurement,))


class ApprovalTest(unittest.TestCase):
    def test_explicit_default_deny_and_draft(self):
        c = parse_catalog(raw())
        self.assertTrue(c.read_allowed("sensor.demo_temp"))
        self.assertTrue(c.read_allowed("light.demo"))
        self.assertFalse(c.read_allowed("sensor.unknown"))
        self.assertFalse(parse_catalog(raw(status="draft_not_active")).read_allowed("sensor.demo_temp"))
        self.assertFalse(legacy_read_allowed(raw(status="draft_not_active"), rule()))
        self.assertFalse(legacy_read_allowed(None, rule()))
        self.assertFalse(legacy_read_allowed({}, rule()))

    def test_invalid_entries_fail_closed(self):
        for entries in (
            {"sensor.demo_temp": {"area": "demo", "permission": "all"}},
            {"sensor.demo_temp": {"area": "demo", "permission": "read", "service": "anything"}},
            {"*": {"area": "demo", "permission": "read"}},
            {"light.demo": {"area": "demo", "permission": "control", "group_members_expected": ["light.member"]}},
            {"light.demo": {"area": "demo", "permission": "control", "group_members_expected": ["light.demo"], "group_members_do_not_inherit_permission": True}},
        ):
            with self.subTest(entries=entries), self.assertRaises(ApprovalError):
                parse_catalog(raw(entries))

    def test_no_group_inheritance(self):
        c = parse_catalog(raw({"light.demo": {"area": "demo", "permission": "control",
            "group_members_expected": ["light.member"], "group_members_do_not_inherit_permission": True}}))
        self.assertTrue(c.read_allowed("light.demo"))
        self.assertFalse(c.read_allowed("light.member"))
        self.assertFalse(legacy_read_allowed(raw({"light.demo": {"area": "demo", "permission": "control"}}), rule("light.demo", "on")))

    def test_migration_dependencies(self):
        c = parse_catalog(raw())
        self.assertEqual(c.missing(["sensor.demo_temp", "sensor.missing", "sensor.missing"]), ("sensor.missing",))
        self.assertTrue(legacy_read_allowed(raw(), rule()))
        for op in ("read", "balance", "sum"):
            self.assertFalse(legacy_read_allowed(raw(), rule(op=op, dependencies=("sensor.missing",))))
        self.assertFalse(legacy_read_allowed(raw(), rule("light.demo", "on")))
        self.assertFalse(legacy_read_allowed(raw(), rule("light.demo", "routine")))

    def test_scope_and_guard(self):
        entries = {
            "sensor.demo_temp": {"area": "demo", "permission": "read", "implementation_guard": "validate_freshness_and_validity"},
            "camera.demo": {"area": "demo", "permission": "read"},
            "todo.demo": {"area": "demo", "permission": "control"},
            "calendar.demo": {"area": "demo", "permission": "read"},
        }
        self.assertFalse(legacy_read_allowed(raw(entries), rule()))
        self.assertTrue(legacy_read_allowed(raw(entries), rule(quality=object())))
        self.assertFalse(legacy_read_allowed(raw(entries), rule("camera.demo")))
        self.assertTrue(legacy_read_allowed(raw(entries), rule("todo.demo", "list")))
        self.assertTrue(legacy_read_allowed(raw(entries), rule("calendar.demo", "events")))
        self.assertFalse(legacy_read_allowed(raw(entries), rule("todo.demo", "todo_add")))

    def test_parameter_resolution(self):
        c = parse_catalog(raw())
        self.assertEqual(resolve_read(c, [profile()], area=" EXAMPLE ", floor="first",
                                      device="THERMOMETER", measurement="temperature"), "sensor.demo_temp")
        for kwargs in ({}, {"measurement": "unknown"}, {"device": "sensor.demo_temp"},
                       {"area": "wrong", "measurement": "temperature"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ApprovalError):
                resolve_read(c, [profile()], **kwargs)

    def test_denied_ambiguity_and_changed_area(self):
        c = parse_catalog(raw())
        with self.assertRaises(ApprovalError):
            resolve_read(c, [profile(), profile("sensor.denied")], measurement="temperature")
        with self.assertRaises(ApprovalError):
            resolve_read(c, [profile("sensor.denied")], measurement="temperature")
        with self.assertRaises(ApprovalError):
            resolve_read(c, [profile(area_id="moved")], measurement="temperature")

    def test_large_catalog_and_ambiguous_measurements(self):
        entries = {f"sensor.example_{i}": {"area": f"area_{i}", "permission": "read"} for i in range(600)}
        c = parse_catalog(raw(entries))
        profiles = [profile(f"sensor.example_{i}", f"area_{i}", f"Room {i}") for i in range(600)]
        self.assertEqual(resolve_read(c, profiles, area="Room 599", measurement="Temperature"), "sensor.example_599")
        with self.assertRaises(ApprovalError):
            resolve_read(c, profiles, measurement="Temperature")

    def test_primary_requires_explicit_choice_and_unique_area(self):
        entries={"sensor.demo_temp":{"area":"demo","permission":"read","primary_measurement":"temperature"}}
        c=parse_catalog(raw(entries))
        self.assertEqual(resolve_read(c,[profile(),profile("sensor.denied")],area="Example",measurement="temperature"),"sensor.demo_temp")
        with self.assertRaises(ApprovalError):
            resolve_read(c,[profile(),profile("sensor.denied",area_id="other")],area="Example",measurement="temperature")
        with self.assertRaises(ApprovalError):
            resolve_read(c,[profile(),profile("sensor.denied")],area="Example",device="Thermometer",measurement="temperature")
        with self.assertRaises(ApprovalError):
            parse_catalog(raw({**entries,"sensor.second":{"area":"demo","permission":"read","primary_measurement":"temperature"}}))

    def test_primary_missing_never_falls_back_to_other_approved_sensor(self):
        entries={"sensor.demo_temp":{"area":"demo","permission":"read","primary_measurement":"temperature"},
                 "sensor.other":{"area":"demo","permission":"read"}}
        c=parse_catalog(raw(entries))
        with self.assertRaises(ApprovalError):
            resolve_read(c,[profile("sensor.other")],area="Example",measurement="temperature")
        with self.assertRaises(ApprovalError):
            resolve_read(c,[profile("sensor.other"),profile(measurement="humidity")],area="Example",measurement="temperature")
        self.assertEqual(resolve_read(c,[profile("sensor.other",device="Other")],area="Example",device="Other",measurement="temperature"),"sensor.other")
        strict=parse_catalog({**raw({"sensor.other":{"area":"demo","permission":"read"}}),
                              "require_primary_room_measurements":True})
        with self.assertRaises(ApprovalError):
            resolve_read(strict,[profile("sensor.other")],area="Example",measurement="temperature")
        self.assertEqual(resolve_read(strict,[profile("sensor.other")],area="Example",device="Thermometer",measurement="temperature"),"sensor.other")

    def test_explicit_sensor_aggregate_resolves_only_group(self):
        entries={"sensor.demo_temp":{"area":"demo","permission":"read",
                 "group_members_expected":["sensor.member"],
                 "primary_measurement":"temperature",
                 "group_members_do_not_inherit_permission":True}}
        c=parse_catalog(raw(entries))
        self.assertEqual(resolve_read(c,[profile()],area="Example",measurement="temperature"),"sensor.demo_temp")
        self.assertFalse(c.read_allowed("sensor.member"))

    def test_no_guarded_generic_dynamic_reads(self):
        entries = {"sensor.demo_temp": {"area": "demo", "permission": "read", "implementation_guard": "requires validation"}}
        with self.assertRaises(ApprovalError):
            resolve_read(parse_catalog(raw(entries)), [profile()], measurement="temperature")
