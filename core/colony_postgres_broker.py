"""GENERAL #35. A private host owns the policy and database transport.

Call Broker.execute with a signed request. No credentials, role names, SQL,
enrollment or arbitrary plugin calls are accepted in an action's arguments.
"""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
import re
from secrets import token_hex
import time
from types import MappingProxyType
from uuid import UUID

from core.colony_registry import ColonyRegistry
from core.learning_authority35 import MAX_TTL, NONCE
from core.micelio_ledger import token


DOMAIN = "general-35-postgres-v1"
CAPABILITY = "broker35"
ACTIONS = {
    "open": (), "close": (), "read_messages": (), "read_memory": (), "read_receipts": (),
    "put_memory": ("key", "version", "value"),
    "send": ("message_id", "peer", "value"),
    "reply": ("message_id", "peer", "value", "reply_to"),
    "ack": ("message_id",),
}
SETUP = (
    "SET TRANSACTION ISOLATION LEVEL READ COMMITTED",
    "SET LOCAL search_path TO pg_catalog, pg_temp",
    "SET LOCAL lock_timeout TO '5s'",
    "SET LOCAL statement_timeout TO '15s'",
    "SET LOCAL ROLE general35_broker",
)
DISPATCH = "SELECT general_colony35.dispatch(%s::jsonb) AS result"


@dataclass(frozen=True)
class Binding:
    agent_id: str
    role: str
    runtime_binding: str


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def _digest(obj):
    return sha256(canonical(obj)).hexdigest()


def _uuid(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("Expected canonical UUID")
    return value


def _check_args(actor, op, args):
    if op not in ACTIONS or type(args) is not dict or set(args) != set(ACTIONS[op]):
        raise ValueError("Invalid action or arguments")
    for key, value in args.items():
        if key in ("message_id", "reply_to"):
            _uuid(value)
        elif key == "version":
            if type(value) is not int or not 1 <= value < 2**63:
                raise ValueError("Invalid memory version")
        else:
            token(value)
    if args.get("peer") == actor:
        raise ValueError("Self delivery denied")


def sign(private_key, seal, actor, session, action, args=None, *, ttl=MAX_TTL):
    """Client-side only. Keep the signing key in its executor, outside the host."""
    args = {} if args is None else args
    _check_args(actor, action, args)
    if type(ttl) is not int or not 1 <= ttl <= MAX_TTL:
        raise ValueError("Invalid lifetime")
    now = int(time.time())
    frame = dict(domain=DOMAIN, seal=seal, actor=token(actor), session=_uuid(str(session)),
                 action=action, args=args, issued=now, expires=now+ttl, nonce=token_hex(24))
    return {"frame": frame, "signature": private_key.sign(canonical(frame)).hex()}


class Authenticator:
    """Explicit public-key pins supplied by the trusted host. No TOFU or fallback."""
    def __init__(self, public_keys, *, audience, epoch, generation, manifest_digest):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        if type(generation) is not int or not 1 <= generation < 2**63:
            raise ValueError("Invalid policy generation")
        if not re.fullmatch("[0-9a-f]{64}", manifest_digest):
            raise ValueError("Invalid manifest pin")
        self.audience, self.epoch = token(audience), token(epoch)
        self.generation, self.manifest_digest = generation, manifest_digest
        public_keys = dict(public_keys)
        if not public_keys or len(set(public_keys.values())) != len(public_keys):
            raise ValueError("Require unique public keys")
        self.public = MappingProxyType({token(a): k.hex() for a, k in public_keys.items()})
        self._keys = MappingProxyType({a: Ed25519PublicKey.from_public_bytes(k)
                                      for a, k in public_keys.items()})

    def verify(self, request, seal):
        from cryptography.exceptions import InvalidSignature
        try:
            if type(request) is not dict or request.keys() != {"frame", "signature"}:
                raise ValueError
            raw = canonical(request["frame"])
            signature = request["signature"]
            if len(raw) > 4096 or not re.fullmatch("[0-9a-f]{128}", signature):
                raise ValueError
            frame = json.loads(raw)
            if type(frame) is not dict or frame.keys() != {
                "domain", "actor", "session", "seal", "action", "args", "issued", "expires", "nonce"
            }:
                raise ValueError
            self._keys[token(frame["actor"])].verify(bytes.fromhex(signature), raw)
            start, end = frame["issued"], frame["expires"]
            if (frame["domain"] != DOMAIN or frame["seal"] != seal
                    or type(start) is not int or type(end) is not int
                    or not 0 < end - start <= MAX_TTL or not start <= int(time.time()) < end
                    or not NONCE.fullmatch(frame["nonce"])):
                raise ValueError
            _uuid(frame["session"])
            _check_args(frame["actor"], frame["action"], frame["args"])
            return frame
        except (InvalidSignature, KeyError, ValueError, TypeError, RecursionError, OverflowError):
            raise PermissionError("Request denied") from None


class Broker:
    def __init__(self, connect, verify, registry, bindings):
        self.connect, self.auth, self.registry = connect, verify, registry
        self.bindings = MappingProxyType(dict(bindings))
        roles = [b.role for b in self.bindings.values()]
        if not roles or len(set(roles)) != len(roles):
            raise ValueError("Missing or shared database role")
        for key, b in self.bindings.items():
            if (key != b.agent_id or not re.fullmatch(r"general35_[a-z0-9_]{1,40}", b.role)
                    or b.role == "general35_broker"):
                raise ValueError("Invalid private binding")

    @property
    def seal(self):
        if (type(self.auth) is not Authenticator or type(self.registry) is not ColonyRegistry
                or self.auth.manifest_digest != self.registry.digest
                or self.auth.public.keys() != self.bindings.keys()):
            raise PermissionError("Missing trusted host configuration")
        for actor, b in self.bindings.items():
            entry = self.registry.get(actor)
            if (entry.status != "BOUND" or entry.runtime_binding != b.runtime_binding
                    or b.role != "general35_" + entry.role or CAPABILITY not in entry.capabilities):
                raise PermissionError("Inactive binding")
        return _digest(dict(domain=DOMAIN, audience=self.auth.audience, epoch=self.auth.epoch,
                            generation=self.auth.generation, manifest=self.auth.manifest_digest,
                            principals={a: [b.role, self.auth.public[a]] for a, b in self.bindings.items()}))

    def prepare(self, request):
        """Host only. A verified parameter is private and still needs DB admission."""
        seal = self.seal
        frame = self.auth.verify(request, seal)
        if "peer" in frame["args"] and frame["args"]["peer"] not in self.bindings:
            raise PermissionError("Inactive recipient")
        entry = self.registry.get(frame["actor"])
        return dict(frame, space=_digest([entry.agent_id, entry.memory_ref]), role=self.bindings[frame["actor"]].role,
                    generation=self.auth.generation, request_sha256=_digest(frame))

    def validate_result(self, parameter, result):
        """Verify PostgreSQL's exact UTF-8 JSONB text before exposing any data."""
        try:
            if type(result) is not dict or result.keys() != {"result_text", "receipt"}:
                raise ValueError
            receipt = result["receipt"]
            self._check_receipt(receipt, parameter["actor"], parameter["generation"])
            op, args, session = parameter["action"], parameter["args"], parameter["session"]
            raw = result["result_text"]
            if (type(raw) is not str or sha256(raw.encode()).hexdigest() != receipt["result_sha256"]
                    or receipt["session_id"] != session or receipt["action"] != op
                    or receipt["subject"] != args.get("message_id", args.get("key", session))
                    or receipt["request_sha256"] != parameter["request_sha256"]):
                raise ValueError
            data = json.loads(raw)
            if op in ("open", "close") and data != session:
                raise ValueError
            if op in ("send", "reply", "ack") and data != args["message_id"]:
                raise ValueError
            if op == "put_memory" and canonical(data) != canonical(
                    {"key": args["key"], "version": args["version"]}):
                raise ValueError
            if op.startswith("read_"):
                if type(data) is not list:
                    raise ValueError
                for row in data:
                    if op == "read_receipts":
                        self._check_receipt(row, parameter["actor"], parameter["generation"])
                    elif op == "read_messages":
                        self._check_message(row, parameter["actor"])
                    else:
                        if (type(row) is not list or len(row) != 3 or type(row[1]) is not int
                                or row[1] < 1 or type(row[2]) is not dict or row[2].keys() != {"ref"}):
                            raise ValueError
                        token(row[0])
                        token(row[2]["ref"])
            return {"receipt": receipt, "data": data}
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
            raise PermissionError("Unexpected broker result") from None

    def _check_message(self, row, actor):
        if (type(row) is not dict or row.keys() != {"message_id", "sender", "recipient",
                "payload", "reply_to", "acknowledged"} or type(row["acknowledged"]) is not bool
                or type(row["payload"]) is not dict or row["payload"].keys() != {"ref"}
                or row["sender"] == row["recipient"] or actor not in (row["sender"], row["recipient"])
                or row["sender"] not in self.bindings or row["recipient"] not in self.bindings):
            raise ValueError
        token(row["payload"]["ref"])
        _uuid(row["message_id"])
        if row["reply_to"] is not None:
            _uuid(row["reply_to"])

    @staticmethod
    def _check_receipt(r, actor, generation):
        if (type(r) is not dict or r.keys() != {"receipt_id", "generation", "agent_id",
                "session_id", "action", "subject", "request_sha256", "result_sha256",
                "repeated", "recorded_at"} or r["agent_id"] != actor
                or type(r["generation"]) is not int or r["generation"] != generation
                or r["action"] not in ACTIONS or type(r["repeated"]) is not bool
                or (r["repeated"] and r["action"] not in ("put_memory", "send", "reply", "ack"))
                or datetime.fromisoformat(r["recorded_at"]).tzinfo is None):
            raise ValueError
        _uuid(r["session_id"])
        _uuid(r["receipt_id"])
        token(r["subject"])
        for k in ("request_sha256", "result_sha256"):
            if not re.fullmatch("[0-9a-f]{64}", r[k]):
                raise ValueError

    def execute(self, request):
        return self._execute(self.prepare(request))

    def _execute(self, parameter):
        conn = self.connect()
        try:
            conn.autocommit = False
            with conn.cursor() as cur:
                for statement in SETUP:
                    cur.execute(statement)
                cur.execute(DISPATCH, (canonical(parameter).decode("ascii"),))
                result = self.validate_result(parameter, cur.fetchone()[0])
            conn.commit()
            return result
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _scoped(self, credential, agent_id, session_id, action, args):
        parameter = self.prepare(credential)
        if ((parameter["actor"], parameter["session"], parameter["action"]) != (
                agent_id, str(session_id), action)
                or canonical(parameter["args"]) != canonical(args)):
            raise PermissionError("Signed scope mismatch")
        return self._execute(parameter)["data"]

    def send(self, credential, agent_id, session_id, recipient, message_id, payload, *, reply_to=None):
        """Compatibility API for reference-only P0 messages and replies."""
        if type(payload) is not dict or payload.keys() != {"ref"}:
            raise ValueError("Expected a single approved reference")
        args = dict(peer=recipient, message_id=str(message_id), value=token(payload["ref"]))
        action = "send"
        if reply_to is not None:
            args["reply_to"] = str(reply_to)
            action = "reply"
        return self._scoped(credential, agent_id, session_id, action, args)

    def acknowledge(self, credential, agent_id, session_id, message_id):
        return self._scoped(credential, agent_id, session_id, "ack", {"message_id": str(message_id)})

    def read_memory(self, credential, agent_id, session_id):
        return [tuple(row) for row in self._scoped(credential, agent_id, session_id, "read_memory", {})]

    def read_messages(self, credential, agent_id, session_id):
        rows = self._scoped(credential, agent_id, session_id, "read_messages", {})
        return [(UUID(row["message_id"]), row["sender"], row["recipient"], row["payload"],
                 UUID(row["reply_to"]) if row["reply_to"] else None) for row in rows]
