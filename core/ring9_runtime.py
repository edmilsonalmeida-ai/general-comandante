"""GEN2 LAB fixed dialogue contract; no enrollment, key loading, network or plugin calls.

The protected operator supplies a verified Broker and independent, already authenticated
executor channels. This module cannot launch or enroll an executor. Its output is technical
transport proof only, not semantic learning or a model evaluation.
"""
from dataclasses import dataclass
from hashlib import sha256
from types import MappingProxyType
from uuid import UUID, uuid5
import json
import re
from core.colony_postgres_broker import Broker, canonical, sign
from core.micelio_ledger import token

ROLES = ("general", "micelio", "forrageiras", "engenharia", "ciencias", "operacoes", "governanca", "vigia", "conselho")
NAMESPACE = UUID("1e0a8f8a-0d7b-451a-a615-515994032035")
LIMIT = 16384
HASH = re.compile(r"[a-f0-9]{64}\Z")

def require(ok):
    if not ok:
        raise PermissionError("RING9_STOP_RECONCILE")

def digest(obj):
    return sha256(canonical(obj)).hexdigest()

def unique(pairs):
    pairs = list(pairs)
    d = dict(pairs)
    require(len(d) == len(pairs))
    return d

@dataclass(frozen=True)
class Ring:
    seal: str
    actors: dict
    def __post_init__(self):
        require(type(self.seal) is str and HASH.fullmatch(self.seal) and
                type(self.actors) is dict and self.actors.keys() == set(ROLES) and
                len({token(a) for a in self.actors.values()}) == 9)
        object.__setattr__(self, "actors", MappingProxyType(dict(self.actors)))
    @property
    def task(self):
        return "ring35." + digest(["general35-bidirectional-ring9-v2", self.seal, [(r, self.actors[r]) for r in ROLES]])
    def member(self, role):
        require(role in ROLES)
        return self.actors[role]
    def successor(self, role):
        return ROLES[(ROLES.index(role) + 1) % len(ROLES)]
    def predecessor(self, role):
        return ROLES[(ROLES.index(role) - 1) % len(ROLES)]
    def message_id(self, role, kind):
        require(kind in ("question", "reply"))
        return str(uuid5(NAMESPACE, self.task + ":" + self.member(role) + ":" + kind))
    def memory(self, role):
        return {"key": self.task, "version": 1, "value": "sha256:" + digest([self.task, "checkpoint", self.member(role)])}
    def question(self, role):
        return {"peer": self.member(self.successor(role)), "message_id": self.message_id(role, "question"),
                "value": "sha256:" + digest([self.task, "question", self.memory(role)])}
    def reply(self, role):
        pred = self.predecessor(role)
        return {"peer": self.member(pred), "message_id": self.message_id(role, "reply"),
                "reply_to": self.message_id(pred, "question"),
                "value": "sha256:" + digest([self.task, "reply", self.question(pred), self.memory(role)])}
    def steps(self, role, phase):
        require(role in ROLES and type(phase) is int and phase in (1, 2, 3))
        base = [("open", {}), ("read_memory", {})]
        if phase == 1:
            return base + [("put_memory", self.memory(role)), ("send", self.question(role)), ("close", {})]
        if phase == 2:
            return base + [("read_messages", {}), ("ack", {"message_id": self.message_id(self.predecessor(role), "question")}),
                           ("reply", self.reply(role)), ("read_messages", {}), ("close", {})]
        return base + [("read_messages", {}), ("ack", {"message_id": self.message_id(self.successor(role), "reply")}),
                       ("read_messages", {}), ("close", {})]
    def check_memory(self, role, phase, rows):
        require(type(rows) is list and all(type(r) is list and len(r) == 3 for r in rows))
        found = [r for r in rows if r[0] == self.task]
        require(found == ([] if phase == 1 else [[self.task, 1, {"ref": self.memory(role)["value"]}]]))
    def expected_messages(self, role, phase, index):
        require((phase, index) in ((2, 2), (2, 5), (3, 2), (3, 4)))
        earlier = set(ROLES[:ROLES.index(role)])
        question_acked = set(ROLES) if phase == 3 else earlier | ({role} if index == 5 else set())
        replies_sent = set(ROLES) if phase == 3 else earlier | ({role} if index == 5 else set())
        replies_acked = (earlier | ({role} if index == 4 else set())) if phase == 3 else set()
        rows = {}
        for author in ROLES:
            for kind, recipient, data, acked in (
                    ("question", self.successor(author), self.question(author), question_acked),
                    ("reply", self.predecessor(author), self.reply(author), replies_acked)):
                if role not in (author, recipient) or (kind == "reply" and author not in replies_sent):
                    continue
                rows[data["message_id"]] = {"message_id": data["message_id"], "sender": self.member(author),
                    "recipient": self.member(recipient), "reply_to": data.get("reply_to"),
                    "payload": {"ref": data["value"]}, "acknowledged": recipient in acked}
        return rows
    def check_messages(self, role, phase, index, rows):
        require(type(rows) is list and all(type(r) is dict and type(r.get("acknowledged")) is bool for r in rows))
        actual = unique((r.get("message_id"), r) for r in rows)
        require(actual == self.expected_messages(role, phase, index))

def check_result(ring, role, phase, session, index, result):
    require(type(result) is dict and result.keys() == {"receipt", "data"})
    op, args = ring.steps(role, phase)[index]
    r, data = result["receipt"], result["data"]
    require(r["session_id"] == session and r["agent_id"] == ring.member(role) and r["action"] == op and
            type(r["generation"]) is int and r["generation"] == 2 and r["repeated"] is False and
            r["subject"] == args.get("message_id", args.get("key", session)))
    if op in ("open", "close"):
        require(data == session)
    elif op == "read_memory":
        ring.check_memory(role, phase, data)
    elif op == "put_memory":
        require(data == {"key": args["key"], "version": 1})
    elif op in ("send", "reply", "ack"):
        require(data == args["message_id"])
    elif op == "read_messages":
        ring.check_messages(role, phase, index, data)

def worker(ring, role, phase, session, signer, exchange):
    """Only fixed steps. The caller provides its authorized local signing interface."""
    require(str(UUID(session)) == session)
    for index, (op, args) in enumerate(ring.steps(role, phase)):
        signed = sign(signer, ring.seal, ring.member(role), session, op, args)
        result = exchange(signed)
        require(result["receipt"]["request_sha256"] == digest(signed["frame"]))
        check_result(ring, role, phase, session, index, result)
    return "RING_STEP_OK"

def send_frame(send, obj):
    data = canonical(obj)
    require(len(data) < LIMIT)
    send(data + b"\n")

def recv_frame(receive):
    raw = receive(LIMIT + 1)
    require(type(raw) is bytes and len(raw) <= LIMIT and raw.endswith(b"\n"))
    value = json.loads(raw, object_pairs_hook=unique)
    require(canonical(value) + b"\n" == raw)
    return value

def check_binding(broker, ring):
    require(type(broker) is Broker and broker.auth.generation == 2 and broker.seal == ring.seal)
    require(set(ring.actors.values()) == set(broker.bindings) == set(broker.auth.public))
    for role in ROLES:
        actor = ring.member(role)
        bound = broker.bindings[actor]
        entry = broker.registry.get(actor)
        require(entry.role == role and bound.agent_id == actor and bound.role == "general35_" + role and
                entry.runtime_binding == bound.runtime_binding)


def drive(broker, ring, role, phase, session, receive, send):
    """Broker-side verified sequence. No unsigned or arbitrary operation accepted."""
    check_binding(broker, ring)
    actor = ring.member(role)
    send_frame(send, {"seal": ring.seal, "actors": dict(ring.actors), "role": role, "phase": phase, "session": session})
    receipts = []
    for index, (action, args) in enumerate(ring.steps(role, phase)):
        packet = recv_frame(receive)
        require(type(packet) is dict and packet.keys() == {"request"})
        signed = packet["request"]
        p = broker.prepare(signed)
        require(p["actor"] == actor and p["session"] == session and p["generation"] == 2 and
                p["action"] == action and p["args"] == args and p["seal"] == ring.seal)
        result = broker.execute(signed)
        require(result["receipt"]["request_sha256"] == p["request_sha256"])
        check_result(ring, role, phase, session, index, result)
        receipts.append(result["receipt"])
        send_frame(send, result)
    require(recv_frame(receive) == {"state": "RING_STEP_OK"})
    return receipts

EXPECTED = {"sessions": 27, "receipts": 162, "messages": 18, "acks": 18, "memories": 9}


def execute_plan(broker, ring, channel, new_session, readback):
    """Run once under the host's existing exclusive admission lock.

    The caller must establish and hold the authenticated host lease, validate the
    GEN2 registry, and supply channels whose signer processes are independently
    bound and freshly started. Neither the callable nor these fixture tests
    prove that those host-side prerequisites are satisfied. readback must return
    an independently collected snapshot, not echoes of these returned receipts.
    No retry is performed here, including on a lost response or partial result.
    """
    check_binding(broker, ring)
    start = readback()
    require(type(start) is dict and start.keys() == {"seal", "old_receipt_count", "old_receipt_digest", "sessions", "receipts", "messages", "acks", "memories"})
    require(start["seal"] == ring.seal and start["old_receipt_count"] == 77 and
            type(start["old_receipt_digest"]) is str and HASH.fullmatch(start["old_receipt_digest"]) and
            all(start[k] == [] for k in EXPECTED))
    sessions, receipts = [], []
    for phase in (1, 2, 3):
        for role in ROLES:
            sid = new_session()
            require(type(sid) is str and str(UUID(sid)) == sid and sid not in {s[0] for s in sessions})
            with channel(role, phase, sid) as (receive, send):
                out = drive(broker, ring, role, phase, sid, receive, send)
                require(len(out) == len(ring.steps(role, phase)))
            sessions.append((sid, ring.member(role), role, phase))
            receipts.extend(out)
    end = readback()
    require(type(end) is dict and end.keys() == start.keys() and
            all(end[k] == start[k] for k in ("seal", "old_receipt_count", "old_receipt_digest")))
    require(all(type(end[k]) is list and len(end[k]) == n for k,n in EXPECTED.items()))
    require(len(set(r['receipt_id'] for r in receipts)) == EXPECTED['receipts'] and
            all(r['repeated'] is False for r in receipts))
    observed_sessions = unique((r['session_id'],r) for r in end['sessions'])
    require(observed_sessions == {sid: {'session_id':sid,'agent_id':a,'closed':True} for sid,a,_,_ in sessions})
    observed_receipts = unique((r['receipt_id'],r) for r in end['receipts'])
    require(observed_receipts == unique((r['receipt_id'],r) for r in receipts))
    observed_msgs = unique((m['message_id'],m) for m in end['messages'])
    expected_msgs = {}
    for r in ROLES:
        for x in (ring.question(r),ring.reply(r)):
            expected_msgs[x['message_id']] = {'message_id':x['message_id'],'sender':ring.member(r),
                'recipient':x['peer'],'reply_to':x.get('reply_to'),'payload':{'ref':x['value']}}
    require(observed_msgs == expected_msgs)
    observed_acks = unique((r['message_id'],r['recipient']) for r in end['acks'])
    require(observed_acks == {mid:m['recipient'] for mid,m in expected_msgs.items()})
    observed_memory = unique((r['agent_id'],r) for r in end['memories'])
    require(observed_memory == {ring.member(r): {'agent_id':ring.member(r),'key':ring.task,'version':1,
                  'ref':ring.memory(r)['value']} for r in ROLES})
    return {'status':'TECHNICAL_READBACK_MATCH', 'generation':2, **EXPECTED,
            'historical_receipts_preserved':77,'providers_called':0,
            'receipt_set_digest':digest(sorted(receipts,key=lambda r:r['receipt_id'])),
            'semantic_learning_proven':False,'global_homologation':False}
