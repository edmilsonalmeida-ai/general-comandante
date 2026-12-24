"""Trusted host only. Bind an exact, signed #35 reservation to one #44 operation.

No enrollment, private keys, grants, production or automatic retries here.
The normal personal CLI and MCP do not import this module. An admission
receipt attests the reservation, never the result of a subsequent network call.
"""

import json
import re
from hashlib import sha256

from core.colony_postgres_broker import Broker, canonical
from general_executor.fontes44 import VERSION
from general_executor.fontes44.servidor import NAMES, _validate, safe_call
from general_executor.tools_registry44 import TOOLS, ToolRegistry

TASK = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", re.ASCII)


def reservation(task, name, args):
    """For executor signing via broker.sign(..., 'put_memory', reservation(...))."""
    if type(task) is not str or not TASK.fullmatch(task):
        raise ValueError("invalid_task")
    _validate(name, args, None)
    digest = sha256(
        canonical(["general-fontes44", VERSION, task, name, args])
    ).hexdigest()
    return {"key": "fontes44." + task, "version": 1, "value": "call-v2-" + digest}


class ColonyTools:
    """Build once per sealed host generation. Do not expose construction to callers."""

    def __init__(self, broker, *, allowed=frozenset(), approved=frozenset()):
        if (
            type(broker) is not Broker
            or type(allowed) is not frozenset
            or not allowed.issubset(NAMES)
        ):
            raise PermissionError("host_policy_required")
        ToolRegistry(approved=approved)
        self._broker = broker
        self._seal = broker.seal
        self._allowed = allowed
        self._approved = approved

    def run(self, signed, task, name, args):
        # Copy before using the same payload for verification and dispatch.
        if (
            type(name) is not str
            or name not in self._allowed
            or self._broker.seal != self._seal
        ):
            raise PermissionError("tool_or_generation_denied")
        if type(args) is not dict or type(signed) is not dict:
            raise PermissionError("invalid_call")
        frozen = json.loads(canonical(signed))
        operands = json.loads(canonical(args))
        expected = reservation(task, name, operands)
        prepared = self._broker.prepare(frozen)
        if prepared["action"] != "put_memory" or canonical(
            prepared["args"]
        ) != canonical(expected):
            raise PermissionError("wrong_signed_scope")
        self._broker.registry.context(
            "read", prepared["actor"], plugin="fontes44." + name
        )
        if name in TOOLS and TOOLS[name][0] not in self._approved:
            raise PermissionError("live_disabled")
        # The native broker rechecks the signature, expiry, nonce, membership
        # and open session. Only a committed, first admission can reach the tool.
        record = self._broker.execute(frozen)
        receipt = record["receipt"]
        if (
            receipt["repeated"] is not False
            or self._broker.seal != self._seal
            or receipt["request_sha256"] != prepared["request_sha256"]
            or receipt["session_id"] != prepared["session"]
            or receipt["agent_id"] != prepared["actor"]
            or receipt["generation"] != prepared["generation"]
            or receipt["subject"] != expected["key"]
            or receipt["action"] != "put_memory"
            or record["data"] != {"key": expected["key"], "version": 1}
        ):
            raise PermissionError("repeated_or_unverified_reservation")
        result = safe_call(name, operands, approved=self._approved)
        return {
            "admission": receipt,
            "operation": name,
            "result": result,
            "output_sha256": sha256(canonical(result)).hexdigest(),
            "scope": "LAB_admission_only",
        }
