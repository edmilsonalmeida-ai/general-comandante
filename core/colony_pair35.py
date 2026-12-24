"""A bounded LAB exchange over the existing signed PostgreSQL broker.

One host-side Link per authenticated, serialized connection. The host supplies
the trusted job, runtime and public pins; a worker cannot enroll or choose them.
No listeners, key storage, automatic grants, model calls or remote dispatch.
"""

import json
from dataclasses import dataclass
from hashlib import sha256
from threading import Lock
from time import monotonic
from uuid import UUID, uuid4, uuid5

from core.colony_fontes44 import ColonyTools, reservation
from core.colony_postgres_broker import Broker, canonical
from core.micelio_fontes_receipt_verify import verify_all
from core.micelio_ledger import token

TOOL = "deepseek_preparar"
# Reviewed offline output for {"desafio":"ciencia"} in the pinned #44 adapter.
EXPECTED = "5106d279a08ad0e4b4d31e425f5c88fe9d13ccc6a8eb5a7588ecb17eaecfbe3d"


def _hash(obj):
    return sha256(canonical(obj)).hexdigest()


@dataclass(frozen=True)
class Task:
    coordinator: str
    reviewer: str
    mission: str
    seal: str
    batch: str

    @classmethod
    def load(cls, coordinator, reviewer, mission, seal, root):
        """Run separately on each side using the four pinned public receipts."""
        if (
            token(coordinator) == token(reviewer)
            or str(UUID(mission)) != mission
            or len(seal) != 64
            or any(c not in "0123456789abcdef" for c in seal)
        ):
            raise ValueError("invalid_task")
        verified = verify_all(root)
        if len(verified) != 4 or sum(x["observations"] for x in verified) != 19:
            raise ValueError("unexpected_batch")
        return cls(coordinator, reviewer, mission, seal, _hash(verified))

    @property
    def task_id(self):
        return _hash(
            [
                "colony35-pair-v1",
                self.mission,
                self.seal,
                self.coordinator,
                self.reviewer,
                self.batch,
                TOOL,
                EXPECTED,
            ]
        )

    @property
    def question(self):
        return str(uuid5(UUID(self.mission), "question:" + self.task_id))

    @property
    def answer(self):
        return str(uuid5(UUID(self.mission), "answer:" + self.task_id))

    @property
    def call(self):
        return reservation(self.task_id, TOOL, {"desafio": "ciencia"})

    @property
    def checkpoint(self):
        return {
            "key": "pair35." + self.task_id,
            "version": 1,
            "value": "sha256:" + _hash([self.task_id, self.batch, EXPECTED]),
        }

    def plan(self, actor):
        if actor not in (self.coordinator, self.reviewer):
            raise PermissionError("not_a_participant")
        allowed = {"open": {}, "read_memory": {}, "read_messages": {}, "close": {}}
        if actor == self.coordinator:
            allowed["send"] = {
                "peer": self.reviewer,
                "message_id": self.question,
                "value": "sha256:" + self.batch,
            }
            allowed["ack"] = {"message_id": self.answer}
        else:
            allowed["reply"] = {
                "peer": self.coordinator,
                "message_id": self.answer,
                "reply_to": self.question,
                "value": self.checkpoint["value"],
            }
            allowed["ack"] = {"message_id": self.question}
        return allowed


def check_memory(task, rows):
    actual = {key: (ver, value["ref"]) for key, ver, value in rows}
    expected = {
        item["key"]: (item["version"], item["value"])
        for item in (task.call, task.checkpoint)
    }
    if len(actual) != len(rows) or any(expected.get(k) != v for k, v in actual.items()):
        raise PermissionError("memory_mismatch")
    if actual and actual != expected:
        return "reconcile"
    return "restored" if actual else "empty"


def check_messages(task, rows):
    found = {}
    for row in rows:
        mid = row["message_id"]
        if mid == task.question:
            sender, op = task.coordinator, "send"
        elif mid == task.answer:
            sender, op = task.reviewer, "reply"
        else:
            raise PermissionError("unexpected_message")
        args = task.plan(sender)[op]
        if (
            mid in found
            or row["sender"] != sender
            or row["recipient"] != args["peer"]
            or row["reply_to"] != args.get("reply_to")
            or row["payload"] != {"ref": args["value"]}
            or type(row["acknowledged"]) is not bool
        ):
            raise PermissionError("message_conflict")
        found[mid] = row["acknowledged"]
    if task.answer in found and task.question not in found:
        raise PermissionError("orphan_answer")
    return found


class Link:
    """Pass authenticated runtime evidence from the host, never a worker label.

    Only safe on a private channel with authenticated host and integrity in
    both directions. The session is a fresh, single-use host challenge. The
    broker verifies the worker signature and admits each request separately.
    """

    def __init__(self, broker, tools, task, *, actor, verified_runtime):
        task.plan(actor)
        if (
            type(broker) is not Broker
            or type(tools) is not ColonyTools
            or tools._broker is not broker
            or task.seal != broker.seal
            or broker.bindings[actor].runtime_binding != verified_runtime
            or broker.registry.get(task.coordinator).role != "general"
            or broker.registry.get(task.reviewer).role != "micelio"
        ):
            raise PermissionError("unverified_host_or_runtime")
        for participant in (task.coordinator, task.reviewer):
            broker.registry.context("read", participant, plugin="fontes44." + TOOL)
        self._broker, self._tools, self._task = broker, tools, task
        self._actor = actor
        self.challenge = str(uuid4())
        self._deadline = monotonic() + 120
        self._lock = Lock()
        self._state = "fresh"
        self._memory = None
        self._messages = None
        self._output = False

    def exchange(self, signed):
        with self._lock:
            signed = json.loads(canonical(signed))
            p = self._broker.prepare(signed)
            op, args, t = p["action"], p["args"], self._task
            if (
                self._broker.seal != t.seal
                or p["actor"] != self._actor
                or p["session"] != self.challenge
                or self._state == "closed"
                or (op == "open") != (self._state == "fresh")
                or (op != "close" and monotonic() >= self._deadline)
            ):
                raise PermissionError("wrong_session")
            leader = self._actor == t.coordinator
            received = self._messages is not None and (
                leader or t.question in self._messages
            )
            outgoing = t.question if leader else t.answer
            incoming = t.answer if leader else t.question
            if op == "put_memory" and args == t.call:
                if (
                    not received
                    or self._memory != "empty"
                    or outgoing in self._messages
                ):
                    raise PermissionError("unrequested_or_uncertain")
                self._memory = "reconcile"
                # A committed reservation is not a completed tool execution.
                out = self._tools.run(signed, t.task_id, TOOL, {"desafio": "ciencia"})
                if (
                    out["output_sha256"] != EXPECTED
                    or out["result"]["ok"] is not True
                    or out["result"]["result"]["dados"]["enviado"] is not False
                ):
                    raise PermissionError("unverified_output")
                self._output = True
                return {"receipt": out["admission"], "data": out["output_sha256"]}
            if op == "put_memory":
                if not self._output or args != t.checkpoint:
                    raise PermissionError("no_verified_output")
                self._output = False
            elif t.plan(self._actor).get(op) != args:
                raise PermissionError("outside_task")
            if op in ("send", "reply", "ack"):
                if not received or self._memory != "restored":
                    raise PermissionError("missing_checkpoint")
                if op == "ack" and not (
                    outgoing in self._messages and incoming in self._messages
                ):
                    raise PermissionError("unconfirmed_exchange")
            if op in ("open", "close"):
                self._state = (
                    "closed"  # Any ambiguous lifecycle result consumes this link.
                )
            result = self._broker.execute(signed)
            if op == "open":
                self._state = "active"
            if op == "put_memory":
                self._memory = "restored"
            if op in ("send", "reply"):
                self._messages[outgoing] = False
            if op == "read_memory":
                result["data"] = [
                    r
                    for r in result["data"]
                    if r[0] in (t.call["key"], t.checkpoint["key"])
                ]
                self._memory = check_memory(t, result["data"])
            if op == "read_messages":
                result["data"] = [
                    r
                    for r in result["data"]
                    if r["message_id"] in (t.question, t.answer)
                ]
                self._messages = check_messages(t, result["data"])
            return result
