"""Finish only the attested interruption on the first generation. No new tool calls."""

import json
import time
from hashlib import sha256

from core.colony_fontes44 import ColonyTools
from core.colony_lifecycle_reconcile35 import reconcile_session
from core.colony_pair35 import Link, Task, check_memory, check_messages
from core.colony_pipe35 import drive
from core.colony_postgres_broker import canonical
from general_executor.worker35 import ROOT
from scripts.general35_session_lab import (
    ACTIONS,
    MISSION,
    STEPS,
    Stop,
    inspect_db,
    require,
)

PREFIX = "91e84ce80bbc78e49671be8270399865ea2d0bccf37dd577406458224ee4bd9a"
RESUME = (("read_receipts", "close"), ACTIONS[2], ACTIONS[3], ACTIONS[4])

# Fixed purpose only. Run as the original GENERAL uid. A new signature for each
# action; the host supplies only the session found in the verified prefix.
FINISH = r"""
import os,sys
app,role,peer=sys.argv[1:]
if role!='general' or os.geteuid()==0 or os.getgroups() or os.access(peer,os.X_OK):
    raise PermissionError
sys.path.insert(0,app)
from general_executor.worker35 import _directory,_key,_read,_write
from core.colony_postgres_broker import sign,canonical
from hashlib import sha256
fd=_directory(".")
try:
    actor,key=_key(fd,role,create=False)
finally:
    os.close(fd)
job=_read()
if set(job)!={"actor","seal","session"} or actor!=job["actor"]:
    raise PermissionError
for op in ("read_receipts","close"):
    packet=sign(key,job["seal"],actor,job["session"],op)
    _write({"request":packet})
    receipt=_read()
    if (receipt["action"]!=op or receipt["session_id"]!=job["session"]
        or receipt["agent_id"]!=actor or receipt["repeated"] is not False
        or receipt["request_sha256"]!=sha256(canonical(packet["frame"])).hexdigest()):
        raise PermissionError
_write({"state":"CLOSED"})
"""


def receipt_digest(rows):
    return sha256("".join(sorted(r[0] for r in rows)).encode("ascii")).hexdigest()


def verify_db(conn, broker, task, *, complete=False):
    with inspect_db(conn, broker):
        events = conn.execute("""SELECT receipt_id::text,session_id::text,agent_id,action,subject,
            request_sha256,result_sha256 FROM general_colony35.broker_receipt
            WHERE generation=1 AND NOT repeated ORDER BY recorded_at,receipt_id""").fetchall()
        require(
            len(events) == (37 if complete else 19)
            and receipt_digest(events[:19]) == PREFIX,
            "wrong_prefix",
        )
        require(
            conn.execute(
                "SELECT count(*) FROM general_colony35.broker_receipt"
            ).fetchone()
            == (len(events),),
            "unexpected_receipt",
        )
        sessions = conn.execute("""SELECT session_id::text,agent_id,closed_at IS NULL,broker_generation
                   FROM general_colony35.session ORDER BY opened_at""").fetchall()
        sequence = [ACTIONS[0], ACTIONS[1], ("open", "read_memory")]
        if complete:
            sequence[2] += RESUME[0]
            sequence.extend(RESUME[1:])
        require(len(sessions) == len(sequence), "session_count")
        g, m = task.coordinator, task.reviewer
        identities = (g, m, g, g, m, g)
        offset = 0
        for i, actions in enumerate(sequence):
            session, actor, active, gen = sessions[i]
            require(
                actor == identities[i]
                and gen == 1
                and active == (i == 2 and not complete),
                "session_mismatch",
            )
            subset = events[offset : offset + len(actions)]
            require(
                [r[1:4] for r in subset] == [(session, actor, op) for op in actions],
                "unexpected_action",
            )
            for r in subset:
                if r[3] in ("open", "close"):
                    require(
                        r[4] == session
                        and r[6] == sha256(canonical(session)).hexdigest(),
                        "lifecycle",
                    )
            offset += len(actions)
        msgs = conn.execute("""SELECT message_id::text,sender,recipient,reply_to::text,payload->>'ref',sender_session::text
                FROM general_colony35.message ORDER BY created_at""").fetchall()
        require(
            msgs
            == [
                (task.question, g, m, None, "sha256:" + task.batch, sessions[0][0]),
                (
                    task.answer,
                    m,
                    g,
                    task.question,
                    task.checkpoint["value"],
                    sessions[1][0],
                ),
            ],
            "correlation",
        )
        acks = conn.execute("""SELECT message_id::text,recipient,recipient_session::text
                            FROM general_colony35.ack ORDER BY acknowledged_at""").fetchall()
        target = [(task.question, m, sessions[1][0])]
        if complete:
            target.append((task.answer, g, sessions[3][0]))
        require(acks == target, "ack")
    # Exact private spaces are required before any continuation. Use RLS and
    # verify only this mission, without releasing memory through this channel.
    for i, role in enumerate(("general35_general", "general35_micelio")):
        actor = identities[i]
        e = broker.registry.get(actor)
        prefix = sha256(canonical([actor, e.memory_ref])).hexdigest() + "/"
        with conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
            conn.execute("SET LOCAL ROLE " + role)
            mem = conn.execute(
                """SELECT memory_key,version,payload,session_id::text
                FROM general_colony35.memory WHERE agent_id=%s ORDER BY memory_key""",
                (actor,),
            ).fetchall()
            expect = sorted(
                (prefix + a["key"], 1, {"ref": a["value"]}, sessions[i][0])
                for a in (task.call, task.checkpoint)
            )
            require(mem == expect, "checkpoint")
            digest = conn.execute(
                """SELECT encode(sha256(convert_to(jsonb_agg(jsonb_build_array(
                substr(memory_key,66),version,payload) ORDER BY memory_key,version)::text,'UTF8')),'hex')
                FROM general_colony35.memory WHERE agent_id=%s""",
                (actor,),
            ).fetchone()[0]
            require(
                all(
                    r[6] == digest
                    for r in events[17:]
                    if r[2] == actor and r[3] == "read_memory"
                ),
                "readback",
            )
    return events


def read_packet(receive, limit, expected):
    """Wait briefly for an issued second, never change clocks, frames or TTL."""
    raw = receive(limit)
    require(raw.endswith(b"\n") and len(raw) <= limit, "transport")
    wire = json.loads(raw)
    if expected is None:
        require(set(wire) == {"state"}, "terminal")
        return raw
    require(
        set(wire) == {"request"} and wire["request"]["frame"]["action"] == expected,
        "unexpected_step",
    )
    issued = wire["request"]["frame"]["issued"]
    require(type(issued) is int and issued <= time.time() + 2, "clock")
    delay = issued + 0.08 - time.time()
    if delay > 0:
        time.sleep(delay)
    return raw


def run_recovery(conn, broker, pins, channel):
    t = Task.load(
        pins["general"]["actor"], pins["micelio"]["actor"], MISSION, broker.seal, ROOT
    )
    initial = verify_db(conn, broker, t)
    old = initial[17][1]
    seen = []
    with channel("general", FINISH) as (receive, send):
        send(
            canonical({"actor": t.coordinator, "session": old, "seal": broker.seal})
            + b"\n"
        )
        for op in RESUME[0]:
            packet = json.loads(read_packet(receive, 16385, op))["request"]
            p = broker.prepare(packet)
            require(
                (p["actor"], p["session"], p["action"], p["args"])
                == (t.coordinator, old, op, {}),
                "foreign_request",
            )
            outcome = broker.execute(packet)
            if op == "read_receipts":
                history = outcome["data"]
                require(
                    len(history) == 10
                    and {r["receipt_id"] for r in history}
                    == {r[0] for r in initial if r[2] == t.coordinator},
                    "history",
                )
                opened = reconcile_session(
                    history,
                    actor=t.coordinator,
                    generation=1,
                    session=old,
                    action="open",
                    request_sha256=initial[17][5],
                )
                require(
                    opened and opened["receipt_id"] == initial[17][0], "open_receipt"
                )
            seen.append(outcome["receipt"]["receipt_id"])
            send(canonical(outcome["receipt"]) + b"\n")
        require(
            json.loads(read_packet(receive, 16385, None)) == {"state": "CLOSED"},
            "close",
        )
    # No authorization for any tool here. Even if the private projection has
    # changed, only reads, one correlated ACK, open and close can pass.
    tools = ColonyTools(broker)
    for n in (2, 3, 4):
        role, goal = STEPS[n]
        actor = pins[role]["actor"]
        link = Link(
            broker,
            tools,
            t,
            actor=actor,
            verified_runtime=broker.bindings[actor].runtime_binding,
        )
        replies = []
        with channel(role) as (receive, send):

            def pull(limit, receive=receive, replies=replies, ops=ACTIONS[n]):
                expected = ops[len(replies)] if len(replies) < len(ops) else None
                return read_packet(receive, limit, expected)

            def push(raw, send=send, replies=replies):
                data = json.loads(raw)
                if "receipt" in data:
                    require(data["receipt"]["repeated"] is False, "replayed")
                    seen.append(data["receipt"]["receipt_id"])
                    replies.append(data)
                send(raw)

            try:
                state = drive(link, pull, push)
            except Stop:
                raise
            except Exception as exc:  # noqa: BLE001 - report only stage and type
                raise Stop(
                    f"boundary_{n}_{len(replies)}_{type(exc).__name__}"
                ) from None
            require(state == goal and len(replies) == len(ACTIONS[n]), "state")
        require(
            check_memory(t, replies[1]["data"]) == "restored"
            and check_messages(t, replies[-2]["data"])
            == {t.question: True, t.answer: True},
            "recovery",
        )
    final = verify_db(conn, broker, t, complete=True)
    require(
        initial == final[:19] and [r[0] for r in final[19:]] == seen, "history_changed"
    )
    return {
        "state": "PAIR35_RECOVERED",
        "generation": 1,
        "members": 2,
        "prefix_preserved": 19,
        "sessions_closed": 6,
        "messages": 2,
        "acks": 2,
        "memory_references": 4,
        "memory_restored_by": 2,
        "new_preparations": 0,
        "provider_calls": 0,
        "public_gets": 0,
        "receipts": 37,
        "receipt_digest": receipt_digest(final),
    }
