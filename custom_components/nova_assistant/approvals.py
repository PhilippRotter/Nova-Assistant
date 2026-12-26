"""Phase 3: local approval boundary and deterministic read-target resolution.

This module deliberately does not grant service execution. A catalog import,
registry profile builder and live routing integration are separate steps.
No household catalog belongs in the source tree.
"""
from dataclasses import dataclass
from types import MappingProxyType
from collections.abc import Mapping, Iterable
import re
import unicodedata
from .frigate_scope import parse_frigate_guard

DEVICE_COMMAND_GUARD = "nova_device_commands_v1"
RELAY_COMMAND_GUARD = "nova_reviewed_light_relay_v1"
DEVICE_COMMAND_DOMAINS = frozenset({"switch","media_player","timer","climate","vacuum","todo",
                                    "select","number","time","button","cover"})
NATIVE_GUARDS = frozenset({DEVICE_COMMAND_GUARD,RELAY_COMMAND_GUARD})

SCHEMA = "nova.phase3.approval_draft.v1"
MAX_ENTITIES = 4096
ENTITY_ID = re.compile(r"[a-z_]+\.[a-z0-9_]+\Z")
SCALAR_DOMAINS = frozenset({
    "sensor", "binary_sensor", "light", "switch", "climate", "media_player",
    "number", "input_number", "input_boolean", "input_text", "select",
    "cover", "vacuum", "water_heater", "time",
})
READ_OPS = frozenset({"read", "sum", "balance", "forecast", "list", "events", "frigate_events"})


class ApprovalError(ValueError):
    """Invalid or unauthorized request; do not expose internal identifiers."""


@dataclass(frozen=True)
class Approval:
    area: str
    permission: str
    members: tuple[str, ...] = ()
    guard: str = ""
    primary_measurement: str = ""


@dataclass(frozen=True)
class Catalog:
    status: str
    entries: Mapping[str, Approval]
    require_primary_room_measurements: bool = False

    def read_allowed(self, entity: str) -> bool:
        return self.status == "active" and entity in self.entries

    def missing(self, entities: Iterable[str]) -> tuple[str, ...]:
        """Administrator-only migration preview; never auto-approve dependencies."""
        return tuple(sorted(set(entities) - self.entries.keys()))


def _entity(value):
    return isinstance(value, str) and len(value) <= 255 and ENTITY_ID.fullmatch(value) is not None


def _label(value, limit=120):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ApprovalError("Invalid catalog or selector text")
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def parse_catalog(raw: object) -> Catalog:
    """Validate the local draft shape; a draft is never executable."""
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise ApprovalError("Unknown approval catalog schema")
    status = raw.get("status")
    if status not in ("draft_not_active", "active") or raw.get("default_permission") != "none":
        raise ApprovalError("Invalid catalog status or default")
    require_primary = raw.get("require_primary_room_measurements",False)
    if type(require_primary) is not bool:
        raise ApprovalError("Invalid room measurement policy")
    rows = raw.get("entity_permissions")
    if not isinstance(rows, dict) or len(rows) > MAX_ENTITIES:
        raise ApprovalError("Invalid approval entries")
    result = {}
    primaries = set()
    for entity, item in rows.items():
        if not _entity(entity) or not isinstance(item, dict):
            raise ApprovalError("Invalid approval entry")
        if set(item) - {"area", "permission", "group_members_expected",
                        "group_members_do_not_inherit_permission", "implementation_guard", "primary_measurement"}:
            raise ApprovalError("Unknown approval entry field")
        area = item.get("area")
        _label(area)
        permission = item.get("permission")
        if permission not in ("read", "control"):
            raise ApprovalError("Invalid permission")
        members = item.get("group_members_expected", [])
        if (not isinstance(members, list) or len(members) > MAX_ENTITIES
                or any(not _entity(m) for m in members)
                or len(members) != len(set(members)) or entity in members):
            raise ApprovalError("Invalid group membership")
        if (members or "group_members_do_not_inherit_permission" in item) and item.get("group_members_do_not_inherit_permission") is not True:
            raise ApprovalError("Group permissions must not propagate")
        guard = item.get("implementation_guard", "")
        if not isinstance(guard, str) or len(guard) > 500:
            raise ApprovalError("Invalid implementation guard")
        if guard.startswith("frigate_events:"):
            if not entity.startswith("camera.") or permission!="read" or members or parse_frigate_guard(guard) is None:
                raise ApprovalError("Invalid explicit Frigate metadata scope")
        if guard==DEVICE_COMMAND_GUARD and (
                entity.split(".",1)[0] not in DEVICE_COMMAND_DOMAINS or members):
            raise ApprovalError("Invalid native device command scope")
        if guard==RELAY_COMMAND_GUARD and (not entity.startswith("switch.") or members):
            raise ApprovalError("Invalid individually reviewed lighting relay scope")
        primary = item.get("primary_measurement", "")
        if primary not in ("", "temperature", "humidity", "pressure", "battery"):
            raise ApprovalError("Invalid primary measurement")
        if primary:
            if (not entity.startswith("sensor.") or guard or area.startswith("module:")
                    or (area,primary) in primaries):
                raise ApprovalError("Ambiguous or unsupported primary measurement")
            primaries.add((area,primary))
        result[entity] = Approval(area, permission, tuple(sorted(members)), guard, primary)
    return Catalog(status, MappingProxyType(result),require_primary)


def legacy_read_allowed(raw: object, rule) -> bool:
    """Fail closed for all dependencies, including history and quality sources.

    Phase 3's first increment admits only existing read operations. Writes,
    routines and image access remain blocked. Frigate metadata requires an
    exact additional camera/object guard. The old configuration is handled by the
    caller for compatibility.
    """
    try:
        catalog = parse_catalog(raw)
        if catalog.status != "active" or rule.operation not in READ_OPS:
            return False
        required = tuple(rule.required_entities)
        targets = tuple(rule.entities)
        if not required or not targets or not all(catalog.read_allowed(e) for e in required):
            return False
        for entity in targets:
            entry = catalog.entries[entity]
            domain = entity.split(".", 1)[0]
            if rule.operation == "frigate_events":
                # A generic camera entitlement, including image-only guards, is
                # never a Frigate grant. Camera and object class must both match.
                scope = parse_frigate_guard(entry.guard)
                if (domain != "camera" or getattr(rule,"module","") != "security"
                        or entry.members or entry.permission != "read" or scope is None
                        or scope[0] != rule.camera_name or rule.event_label not in scope[1]):
                    return False
                continue
            if rule.operation == "forecast":
                if domain != "weather":
                    return False
            elif rule.operation == "list":
                if domain != "todo":
                    return False
            elif rule.operation == "events":
                if domain != "calendar":
                    return False
            elif domain not in SCALAR_DOMAINS:
                return False
            if entry.guard.startswith("validate_freshness_and_validity"):
                if not (rule.quality or rule.operand_quality):
                    return False
            elif entry.guard and entry.guard not in NATIVE_GUARDS and rule.operation not in ("events", "list"):
                return False
        return True
    except (ApprovalError, TypeError, AttributeError):
        return False


def device_command_granted(options, rule):
    from .core import DEVICE_COMMAND_OPS, DEVICE_READ_DOMAINS, RELAY_OPS
    if (options["allow_control"] or options["allow_routines"] or options.get("device_commands_enabled") is not True
            or not rule.enabled or rule.operation not in DEVICE_COMMAND_OPS or rule.required_entities!=rule.entities
            or len(rule.entities)!=1):
        return False
    try:
        catalog=parse_catalog(options.get("approval_catalog"))
    except ApprovalError:
        return False
    grant=catalog.entries.get(rule.entities[0])
    guard=RELAY_COMMAND_GUARD if rule.operation in RELAY_OPS | {"relay_status"} else DEVICE_COMMAND_GUARD
    return bool(catalog.status=="active" and grant and (grant.permission=="control" or rule.operation in DEVICE_READ_DOMAINS)
                and not grant.members and grant.guard==guard)


@dataclass(frozen=True)
class Profile:
    """Trusted local registry-derived labels, never constructed by the LLM."""
    entity: str
    area_id: str
    areas: tuple[str, ...]
    floors: tuple[str, ...]
    devices: tuple[str, ...]
    measurements: tuple[str, ...]


def resolve_read(catalog: Catalog, profiles: Iterable[Profile], *,
                 area: str | None = None, floor: str | None = None,
                 device: str | None = None, measurement: str | None = None) -> str:
    """Resolve an exact, uniquely matching local profile, or refuse.

    Include denied profiles in the local ambiguity check. Never expose them
    to the model or silently choose the only approved member of an ambiguous
    match. The returned entity ID is for trusted Python code only.
    """
    if catalog.status != "active" or (device is None and measurement is None):
        raise ApprovalError("Target not available")
    requested = (area, floor, device, measurement)
    if any(v is not None and _entity(v) for v in requested):
        raise ApprovalError("Raw entity selectors forbidden")
    selectors = tuple(_label(v) if v is not None else None for v in requested)
    matches = {}
    room_ids = set()
    for count, profile in enumerate(profiles, 1):
        if count > MAX_ENTITIES or not _entity(profile.entity):
            raise ApprovalError("Invalid or oversized registry profiles")
        labels = (profile.areas, profile.floors, profile.devices, profile.measurements)
        if all(s is None or s in {_label(a) for a in values}
               for s, values in zip(selectors[:2], labels[:2])):
            room_ids.add(profile.area_id)
        if all(s is None or s in {_label(a) for a in values}
               for s, values in zip(selectors, labels)):
            matches.setdefault(profile.entity, set()).add(profile.area_id)
    if area is not None and device is None and measurement is not None:
        if len(room_ids)!=1:
            raise ApprovalError("Missing or ambiguous room")
        room=next(iter(room_ids))
        primaries=[eid for eid,entry in catalog.entries.items()
                   if entry.area==room and entry.primary_measurement==_label(measurement)]
        if primaries:
            # Never substitute another sensor if the chosen source disappears,
            # moves, or changes measurement class.
            if len(primaries)!=1 or matches.get(primaries[0])!={room}:
                raise ApprovalError("Primary measurement unavailable")
            matches={primaries[0]:{room}}
        elif catalog.require_primary_room_measurements and measurement in {"temperature","humidity","pressure"}:
            raise ApprovalError("No primary room measurement configured")
    if len(matches)!=1:
        raise ApprovalError("Missing or ambiguous target")
    entity, areas = next(iter(matches.items()))
    if not catalog.read_allowed(entity):
        raise ApprovalError("Target not available")
    entry = catalog.entries[entity]
    if (areas != {entry.area} or entry.guard
            or (entry.members and not entity.startswith("sensor."))
            or entity.split(".", 1)[0] not in SCALAR_DOMAINS):
        raise ApprovalError("Target requires a dedicated verified profile")
    return entity
