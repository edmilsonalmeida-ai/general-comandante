"""Versioned GENERAL #35 inventory. Only the trusted host can verify a session.

The public role inventory is descriptive. Private BOUND entries are selectors for an
independent host check, never authentication, plugin grants or proof of work.
Loading a revision does not modify mailbox identities, grants or receipts.
"""
from dataclasses import asdict, dataclass, fields
import json
import hashlib
from pathlib import Path
from types import MappingProxyType

from core.learning_journal35 import token


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate JSON field")
        obj[key] = value
    return obj


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_object)


def inventory_roles(path):
    """Read only the public, unbound roles. Never import them as credentials."""
    data = _read(path)
    policy = {"roles_are_not_agents": True, "historical_binding_required": True,
              "automatic_enrollment": False, "all_grants_default_denied": True, "production": False}
    if (not isinstance(data, dict) or data.get("mission") != "GENERAL-APRENDIZADO-2026-001"
            or data.get("scope") != "GENERAL_LAB_ONLY" or data.get("kind") != "role_inventory_not_enrollment"
            or type(data.get("version")) is not int or data["version"] != 1
            or not isinstance(data.get("policy"), dict)
            or any(data["policy"].get(k) is not v for k, v in policy.items())
            or not isinstance(data.get("roles"), list) or not data["roles"]):
        raise ValueError("Invalid LAB role inventory")
    roles = set()
    for item in data["roles"]:
        if not isinstance(item, dict):
            raise ValueError("Invalid role entry")
        role = token(item.get("role"))
        if role in roles or item != dict(role=role, agent_id=None, runtime_binding=None,
                                         memory_ref=None, capabilities=[], status="UNBOUND"):
            raise ValueError("Public roles must be unique and unbound")
        roles.add(role)
    return frozenset(roles)


@dataclass(frozen=True)
class AgentRecord:
    agent_id: str
    role: str
    status: str
    runtime_binding: str | None
    memory_ref: str
    capabilities: tuple[str, ...]


def _record(raw):
    if not isinstance(raw, dict) or raw.keys() != {f.name for f in fields(AgentRecord)}:
        raise ValueError("Unexpected or missing agent fields")
    role, status, binding = raw["role"], raw["status"], raw["runtime_binding"]
    if not isinstance(role, str) or not role.strip() or not role.isprintable():
        raise ValueError("Invalid role")
    if status == "BOUND":
        token(binding)
    elif status not in ("DOCUMENTED", "BLOCKED") or binding is not None:
        raise ValueError("Invalid lifecycle or binding")
    caps = raw["capabilities"]
    if not isinstance(caps, list):
        raise ValueError("Expected capability list")
    caps = tuple(token(cap) for cap in caps)
    if len(set(caps)) != len(caps):
        raise ValueError("Duplicate capability")
    return AgentRecord(token(raw["agent_id"]), role, status, binding, token(raw["memory_ref"]), caps)


class ColonyRegistry:
    def __init__(self, data, *, inventory_path):
        roles = inventory_roles(inventory_path)
        if not isinstance(data, dict) or data.keys() != {"version", "agents"}:
            raise ValueError("Invalid inventory")
        self.version = token(data["version"])
        if not isinstance(data["agents"], list) or not data["agents"]:
            raise ValueError("Expected a non-empty inventory")
        records, memory, bindings = {}, set(), set()
        for raw in data["agents"]:
            entry = _record(raw)
            if entry.role not in roles:
                raise ValueError("Role outside the approved inventory")
            if entry.agent_id in records or entry.memory_ref in memory:
                raise ValueError("Duplicate identity or memory namespace")
            if entry.runtime_binding is not None:
                if entry.runtime_binding in bindings:
                    raise ValueError("Duplicate runtime binding")
                bindings.add(entry.runtime_binding)
            records[entry.agent_id] = entry
            memory.add(entry.memory_ref)
        self._records = MappingProxyType(records)

    @classmethod
    def load_manifest(cls, path, *, inventory_path):
        """Validate the entire private revision against the public roles before use."""
        return cls(_read(path), inventory_path=inventory_path)

    def get(self, agent_id):
        return self._records[token(agent_id)]

    def list_agents(self):
        return tuple(self._records.values())

    def export_manifest(self):
        return {"version": self.version, "agents": [
            {**asdict(r), "capabilities": list(r.capabilities)} for r in self.list_agents()
        ]}

    @property
    def digest(self):
        snapshot = self.export_manifest()
        snapshot["agents"].sort(key=lambda entry: entry["agent_id"])
        for entry in snapshot["agents"]:
            entry["capabilities"].sort()
        return hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                                         ensure_ascii=True).encode("ascii")).hexdigest()

    def _bound(self, subject):
        entry = self._records.get(subject)
        if entry is None or entry.status != "BOUND":
            raise PermissionError("Subject has no active inventory binding")
        return entry

    def context(self, action, subject, *, plugin=None, recipient=None):
        """Derive additional claims for the host. Never authorize a session here."""
        claims = {"manifest_version": self.version, "manifest_digest": self.digest}
        if action == "revoke":
            return claims  # The host must be able to revoke even a retired ID.
        if action not in ("register", "grant", "enqueue", "read", "acknowledge", "reply"):
            raise PermissionError("Unknown mailbox action")
        entry = self._bound(subject)
        claims.update(runtime_binding=entry.runtime_binding, memory_ref=entry.memory_ref)
        if action in ("grant", "read", "acknowledge", "reply") and plugin not in entry.capabilities:
            raise PermissionError("Plugin absent from subject capabilities")
        if action in ("enqueue", "reply"):
            peer = self._bound(recipient)
            if peer == entry or plugin not in peer.capabilities:
                raise PermissionError("Invalid recipient or capability")
            claims["recipient_binding"] = peer.runtime_binding
        return claims
