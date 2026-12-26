"""Public follow-up to the recovered first exchange. No enrollment or retries."""

import json
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from core.colony_content_resolver35 import ContentScope, resolve_content
from core.colony_fontes44 import ColonyTools, reservation
from core.colony_fontes_result35 import DurablePublicTools, PublicResultJournal
from core.colony_pair35 import Task
from core.colony_postgres_broker import canonical
from general_executor.tools_registry44 import TOOLS
from general_executor.worker35 import ROOT
from scripts import general35_public_task as task
from scripts.general35_resume_lab import read_packet, receipt_digest, verify_db
from scripts.general35_session_lab import MISSION, Stop, inspect_db, require

PRIOR = "5e58e4cf2a183cf15a762ff335c7c4e9811f7eedc5ae50e55ae9d67dccae6b30"


def executable():
    # Under the same private OS boundary as the original step. The task
    # imports only modules already present in the checked WSL installation.
    return (
        """import os,sys
app,role,peer=sys.argv[1:]
if os.geteuid()==0 or os.getgroups() or os.access(peer,os.X_OK):
    raise PermissionError
sys.path.insert(0,app)
"""
        + Path(task.__file__).read_text("utf-8")
        + "\nwork(role)\n"
    )


def snapshot(journal, which, actors, *, allow_failure=False):
    key, name, args = task.request(which)
    # Reopen the journal for every resolution. Its envelope and the approved
    # call must both match before even the normalized public result is used.
    db = PublicResultJournal(journal.path)
    verified = db.recover_for_host(key)
    require(
        verified["actor"] == actors[which]
        and verified["generation"] == 1
        and verified["operation"] == name
        and (verified["operation_succeeded"] or allow_failure)
        and verified["input_sha256"] == task.reference([key, name, args])[7:],
        "journal",
    )
    with closing(db._connect()) as c:
        row = c.execute(
            """SELECT envelope FROM fontes44_autonomy_result_v1 WHERE task=?
            AND state='COMPLETE' AND envelope_sha=? AND length(envelope)<16384""",
            (key, verified["host_record_sha256"]),
        ).fetchone()
    require(row is not None, "envelope")
    record = json.loads(row[0])
    db._verify_envelope(key, actors[which], 1, name, verified["request_sha256"], record)
    require(
        task.reference(record["result"])[7:] == verified["output_sha256"]
        and record["admission"]["subject"] == "fontes44." + key,
        "digest",
    )
    if verified["operation_succeeded"]:
        task.verified(which, record["result"])
    return record


def project(broker, journal, actors, session, actor, messages):
    selected = {}
    for row in messages:
        mid = row["message_id"]
        if mid not in task.ids():
            continue
        which = task.ids().index(mid)
        ref = row["payload"]["ref"]
        require(
            actors[which] == row["sender"]
            and actors[1 - which] == row["recipient"]
            and mid not in selected,
            "message_scope",
        )
        context = ContentScope(actor, session, 1, "read_messages", mid, ref)

        def authorize(scope, context=context):
            return (
                scope == context
                and actor in actors
                and scope.actor == actor
                and scope.session == session
            )

        def lookup(scope, which=which):
            return canonical(snapshot(journal, which, actors)["result"])

        content = resolve_content(context, authorize, lookup)
        selected[mid] = dict(row, record=json.loads(content))
    return selected


def perform(broker, tools, journal, actors, index, session, packet, op, args):
    if index >= 5:
        require(
            op in ("open", "read_memory", "read_messages", "close") and tools is None,
            "read_only",
        )
    checked = broker.prepare(packet)
    me = task.ORDER[index]
    actor = actors[me]
    require(
        checked["actor"] == actor
        and checked["session"] == session
        and checked["action"] == op
        and canonical(checked["args"]) == canonical(args),
        "assignment",
    )
    if index < 2 and op == "put_memory" and args == reservation(*task.request(me)):
        result = tools.run(packet, *task.request(me), expected_actor=actor)
        record = snapshot(journal, me, actors, allow_failure=True)
        require(record["result"] == result["result"], "result_mismatch")
        require(
            record["admission"]["request_sha256"] == checked["request_sha256"]
            and record["admission"]["session_id"] == session,
            "admission",
        )
        return {"receipt": record["admission"], "data": record["result"]}
    r = broker.execute(packet)
    require(not r["receipt"]["repeated"], "repeat")
    if op == "read_memory":
        selected = [
            (k, v, value["ref"])
            for k, v, value in r["data"]
            if k in task.keys_for_city()
        ]
        require(
            len(selected) == len({k for k, _, _ in selected})
            and all(v == 1 for _, v, _ in selected),
            "memory",
        )
        r["data"] = {k: ref for k, _, ref in selected}
    if op == "read_messages":
        r["data"] = project(broker, journal, actors, session, actor, r["data"])
    return r


def interaction(broker, tools, journal, actors, index, channel):
    me = task.ORDER[index]
    session = str(uuid4())
    role = task.ROLES[me]
    plan = task.plan(index, actors)
    data = None
    error = None
    receipts = []
    with channel(role, executable()) as (receive, send):
        send(
            canonical(
                {
                    "actors": actors,
                    "municipality": str(task.city()),
                    "index": index,
                    "session": session,
                    "seal": broker.seal,
                }
            )
            + b"\n"
        )
        for _ in range(12):
            try:
                op, args = plan.send(data)
            except StopIteration:
                require(
                    json.loads(read_packet(receive, 16385, None))
                    == {"state": "COMPLETE"},
                    "final",
                )
                break
            packet = json.loads(read_packet(receive, 16385, op))["request"]
            result = perform(
                broker, tools, journal, actors, index, session, packet, op, args
            )
            r = result["receipt"]
            receipts.append(
                (
                    r["receipt_id"],
                    session,
                    actors[me],
                    op,
                    r["request_sha256"],
                    r["result_sha256"],
                )
            )
            data = result["data"]
            if isinstance(data, dict) and data.get("ok") is False:
                error = data["error"]
            wire = canonical(result)
            require(len(wire) < 16384, "size")
            send(wire + b"\n")
        else:
            raise Stop("limit")
    if error:
        raise Stop(
            "public_get_" + error
            if error
            in (
                "transport_tls",
                "transport_dns",
                "transport_timeout",
                "unexpected_sidra_schema",
                "sidra_dimension_or_unit_mismatch",
                "http_error_429",
                "http_error_503",
                "invalid_geography",
                "content_type_mismatch",
                "unsupported_encoding",
            )
            else "public_get_failed"
        )
    require(len(receipts) == (7, 9, 6, 5, 5, 4, 4)[index], "incomplete")
    return receipts


def verify_outcome(
    conn,
    broker,
    journal,
    actors,
    receipts,
    base=None,
    *,
    recovered=False,
    preflight=False,
):
    total, nsess, nmsg, nack, prior = base or (37, 6, 2, 2, PRIOR)
    expected = total + (0 if preflight else (8 if recovered else 32))
    changes = 0 if recovered else 2
    new_sessions = 0 if preflight else (2 if recovered else 5)
    records = [snapshot(journal, n, actors)["result"] for n in (0, 1)]
    summary = task.lesson(*records)
    retained = task.reference(
        {
            "from": task.reference(summary),
            "benchmark": 100000,
            "difference": 100000 - summary["residents"],
        }
    )
    with inspect_db(conn, broker):
        events = conn.execute("""SELECT receipt_id::text,session_id::text,agent_id,action,request_sha256,result_sha256
        FROM general_colony35.broker_receipt WHERE generation=1 AND NOT repeated ORDER BY recorded_at,receipt_id""").fetchall()
        require(
            len(events) == expected
            and receipt_digest(events[:total]) == prior
            and events[total:] == receipts,
            "event_history",
        )
        require(
            conn.execute("""SELECT (SELECT count(*) FROM general_colony35.session),
                (SELECT count(*) FROM general_colony35.session WHERE closed_at IS NULL),
                (SELECT count(*) FROM general_colony35.broker_receipt),
                (SELECT count(*) FROM general_colony35.message),
                (SELECT count(*) FROM general_colony35.ack)""").fetchone()
            == (nsess + new_sessions, 0, expected, nmsg + changes, nack + changes),
            "totals",
        )
    for i, role in enumerate(("general35_general", "general35_micelio")):
        with conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
            conn.execute("SET LOCAL ROLE " + role)
            rows = conn.execute(
                """SELECT substr(memory_key,66),payload->>'ref' FROM general_colony35.memory
                  WHERE agent_id=%s AND version=1""",
                (actors[i],),
            ).fetchall()
            require(
                len(rows) >= 6
                and set(
                    zip(
                        task.keys_for_city(),
                        (task.reference(records[i]), task.reference(summary), retained),
                        strict=True,
                    )
                ).issubset(set(rows)),
                "retention",
            )
    if preflight:
        return None
    return {
        "state": "PUBLIC35_RECALLED" if recovered else "PUBLIC35_REUSED",
        "generation": 1,
        "receipts": expected,
        "new_sessions": new_sessions,
        "new_messages": changes,
        "new_acks": changes,
        "restored_by": 2,
        "public_gets": changes,
        "provider_calls": 0,
        "receipt_digest": receipt_digest(events),
        "comparison": summary,
        "source_sha256": [x["result"]["evidence"]["raw_sha256"] for x in records],
    }


def mission(conn, broker, pins, channel, filename):
    actors = [pins[r]["actor"] for r in task.ROLES]
    t = Task.load(*actors, MISSION, broker.seal, ROOT)
    require(receipt_digest(verify_db(conn, broker, t, complete=True)) == PRIOR, "prior")
    return collect(conn, broker, actors, channel, filename)


def collect(conn, broker, actors, channel, filename, base=None):
    require(
        not filename.exists()
        and not filename.is_symlink()
        and filename.parent.resolve() == filename.parent,
        "existing_journal",
    )
    with filename.open("xb"):
        pass
    journal = PublicResultJournal(filename)
    tools = DurablePublicTools(
        ColonyTools(
            broker,
            allowed=frozenset(task.OPS),
            approved=frozenset(TOOLS[op][0] for op in task.OPS),
        ),
        journal,
    )
    receipts = []
    for i in range(5):
        try:
            receipts.extend(interaction(broker, tools, journal, actors, i, channel))
        except Stop:
            raise
        except Exception as exc:  # noqa: BLE001 - fixed stage and exception type only
            raise Stop(f"public_step_{i}_{type(exc).__name__}") from None
    return verify_outcome(conn, broker, journal, actors, receipts, base)


ANCHOR = "208888dafe9845e19fb4a2b3a1028169fd8a36b2789a64e47bc7ba2ab1e2d6ee"


def continuity(conn, broker, actors):
    """Only run from a verified generation, with no pending session or duplicate effects."""
    with inspect_db(conn, broker):
        rows = conn.execute("""SELECT receipt_id::text,subject,agent_id,action
          FROM general_colony35.broker_receipt WHERE generation=1 AND NOT repeated
          ORDER BY recorded_at,receipt_id""").fetchall()
        require(len(rows) >= 69 and receipt_digest(rows[:69]) == ANCHOR, "continuity")
        total, sessions, opened, messages, acks = conn.execute("""SELECT
           (SELECT count(*) FROM general_colony35.broker_receipt),
           (SELECT count(*) FROM general_colony35.session),
           (SELECT count(*) FROM general_colony35.session WHERE closed_at IS NULL),
           (SELECT count(*) FROM general_colony35.message),
           (SELECT count(*) FROM general_colony35.ack)""").fetchone()
        require(len(rows) == total and opened == 0 and messages == acks, "unsettled")
        wanted = task.ids()
        reserved = tuple(reservation(*task.request(n))["key"] for n in (0, 1))
        relevant = {*wanted, *reserved, *task.keys_for_city()}
        effects = [(sub, actor, op) for _, sub, actor, op in rows if sub in relevant]
        existing = bool(effects)
        if existing:
            require(
                sorted(effects)
                == sorted(
                    [
                        (key, actor, "put_memory")
                        for i, actor in enumerate(actors)
                        for key in (*task.keys_for_city(), reserved[i])
                    ]
                    + [
                        (wanted[0], actors[0], "send"),
                        (wanted[1], actors[1], "reply"),
                        (wanted[0], actors[1], "ack"),
                        (wanted[1], actors[0], "ack"),
                    ]
                ),
                "incomplete_mission",
            )
        elif task.city() == 5107040:
            raise Stop("missing_first_mission")
    return (total, sessions, messages, acks, receipt_digest(rows)), existing


def authorized(conn, broker, pins, channel, folder, code):
    """One reviewed code per run. A previous completed assignment is read-only."""
    selected = task.validated(code)
    token = task._CITY.set(selected)
    try:
        actors = [pins[r]["actor"] for r in task.ROLES]
        base, existing = continuity(conn, broker, actors)
        filename = folder / (
            "territory35-20261226.sqlite"
            if selected == 5107040
            else f"territory35-census2022-{selected}.sqlite"
        )
        require(
            folder.resolve(strict=True) == folder and not filename.is_symlink(), "path"
        )
        if not existing:
            return collect(conn, broker, actors, channel, filename, base)
        require(
            filename.is_file()
            and filename.resolve() == filename
            and filename.stat().st_nlink == 1,
            "missing_host_journal",
        )
        journal = PublicResultJournal(filename)
        verify_outcome(
            conn, broker, journal, actors, [], base, recovered=True, preflight=True
        )
        receipts = []
        for i in (5, 6):
            receipts.extend(interaction(broker, None, journal, actors, i, channel))
        return verify_outcome(
            conn, broker, journal, actors, receipts, base, recovered=True
        )
    finally:
        task._CITY.reset(token)
