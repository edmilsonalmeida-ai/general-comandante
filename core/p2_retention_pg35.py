"""Private comparison for the specific D2 stop in GENERAL LAB.

This is a reader. No calls to the broker, agent processes or external sources.
The authenticated host opens its existing restricted, dedicated connection and
takes the existing session lock. The only public return is a bounded summary.
"""
import json
from hashlib import sha256

from core import p2_delivery35 as delivery
from core import p2_retention_reconcile35 as proof
from core import p2_retention_inspect35 as inspector
from core import ring9_host_readback as rb
from core.colony_postgres_broker import canonical
from core.ring9_runtime import ROLES, require, unique

# Historical raw row sets, ordered by receipt ID, including nonce. See #35.
RAW_SETS = (
    (0, 77, rb.OLD_RECEIPT_PIN),
    (1, 162, "b5274208372d4f2f60f4ce0631153bf9fc2bceeeadd429137aa1333c0864d25c"),
    (2, 69, "20c7e50af3277b71faa736f91ed2affac223db38596f9fc40639f9e15ae1d857"),
    (3, 2, "444f4fcf8dbb5d849b290512ab2c233c130186e87e2e253aa1fefb6cc3814588"),
)
PAIR_DIGEST = "67b5deff1abd704289b0d5a95876cc02d5fd6b5485d7374693056cdf95fb300e"
EPOCH1 = "31bbd833acb6cf1e273e92fa40f4472cb087d9319c3e6c15409f72d687f4c685"
EPOCH2 = "eaf0c4fdc4d661c91f75aac9b708c8318b93cae23772f395297d2c9fe293a7f9"

HOST = """SELECT pg_backend_pid(), current_user=session_user AND
 session_user='general35_host' AND current_database()='general_lab'
 AND current_setting('transaction_read_only')='on'"""
SETS = """WITH scoped AS (
 SELECT receipt_id, encode(sha256(convert_to(to_jsonb(b)::text,'UTF8')),'hex') AS h,
 CASE WHEN generation=1 THEN 0 WHEN generation<>2 THEN -1
      WHEN recorded_at < '2026-12-27T00:20:20Z'::timestamptz THEN 1
      WHEN recorded_at < '2026-12-27T02:19:30Z'::timestamptz THEN 2
      ELSE 3 END AS batch
 FROM general_colony35.broker_receipt b)
 SELECT batch,count(*),encode(sha256(convert_to(
 string_agg(h,'' ORDER BY receipt_id),'UTF8')),'hex')
 FROM scoped GROUP BY batch ORDER BY batch"""
MEMBERS = """SELECT m.generation,m.agent_id,m.principal,i.authority,m.revoked_at
 FROM general_colony35.broker_member m
 JOIN general_colony35.identity i USING(agent_id,principal)"""
PAIR = """SELECT to_jsonb(b)-'nonce',b.nonce
 FROM general_colony35.broker_receipt b
 WHERE generation=2 AND agent_id=%s AND session_id=%s::uuid
 ORDER BY recorded_at,receipt_id LIMIT 3"""
# Keep historical order and JSONB rendering. Never rebuild the bytes in Python.
RAW = """SELECT jsonb_agg(jsonb_build_array(substr(memory_key,66),version,payload)
 ORDER BY memory_key,version)::text FROM general_colony35.memory
 WHERE agent_id=%s AND starts_with(memory_key,%s)"""
# Independent provenance query, using the original role's RLS. No inference of
# generation from a token string. No caller-provided list of tolerated values.
ORIGIN = """SELECT s.broker_generation,
 jsonb_build_array(substr(m.memory_key,66),m.version,m.payload)
 FROM general_colony35.memory m JOIN general_colony35.session s
 ON (s.agent_id,s.session_id)=(m.agent_id,m.session_id)
 WHERE m.agent_id=%s AND starts_with(m.memory_key,%s)
 AND s.closed_at IS NOT NULL ORDER BY m.memory_key,m.version LIMIT 11"""


def check_lease(conn, pid):
    require(type(pid) is int and pid > 0 and conn.autocommit is True)
    require(conn.execute(HOST).fetchone() == (pid, True))
    require(conn.execute(rb.LOCK_QUERY).fetchone() == (True,))


def _registered(conn, ring):
    require(conn.execute(rb.ROLE_QUERY).fetchone() == (True,))
    epochs = conn.execute("SELECT generation,epoch,seal FROM general_colony35.broker_epoch "
                          "ORDER BY generation").fetchall()
    require(len(epochs) == 2 and epochs[0][:2] == (1, EPOCH1)
            and epochs[1] == (2, EPOCH2, ring.seal))
    require(conn.execute("SELECT count(*) FROM general_colony35.identity").fetchone() == (9,))
    members = conn.execute(MEMBERS).fetchall()
    expected = {(g, ring.member(role), "general35_" + role, "postgres-role")
                for g, roles in ((1, ("general", "micelio")), (2, ROLES)) for role in roles}
    require(len(members) == 11 and {m[:4] for m in members} == expected
            and all(m[4] is None for m in members if m[0] == 2))
    require(tuple(conn.execute(SETS).fetchall()) == RAW_SETS)


def _pair(conn, cycle, original):
    rows = original[5]
    require(len(rows) == 2 and rows[0][1] is not None and rows[1][1] is None)
    role = ROLES[0]
    actor, sid = cycle.ring.member(role), cycle.sessions[role]
    pair = conn.execute(PAIR, (actor, sid)).fetchall()
    require(len(pair) == 2)
    for i, action in enumerate(("open", "read_memory")):
        claim, _ = rows[i]
        q = claim["parameter"]
        rec, nonce = pair[i]
        delivery._scope(cycle, role, q, action, {})
        require(rec["action"] == action and rec["request_sha256"] == q["request_sha256"]
                and q["nonce"] == nonce and rec["repeated"] is False)
    require(canonical(pair[0][0]) == canonical(rows[0][1]["receipt"]))
    require(rows[0][0]["parameter"]["space"] == rows[1][0]["parameter"]["space"])
    return pair[1]


def _memory(conn, actor, space, receipt):
    args = (actor, space + "/")
    raw, = conn.execute(RAW, args).fetchone()
    require(type(raw) is str and 0 < len(raw.encode()) <= 16384
            and sha256(raw.encode()).hexdigest() == receipt["result_sha256"])
    rows = json.loads(raw, object_pairs_hook=unique)
    origin = conn.execute(ORIGIN, args).fetchall()
    require(len(origin) == 10 and canonical(rows) == canonical([row for _, row in origin]))
    require(sum(g == 1 for g, _ in origin) == 6 and sum(g == 2 for g, _ in origin) == 4)
    allowed = set()
    for gen, row in origin:
        ref = row[2]["ref"]
        if not (ref.startswith("sha256:") and proof.HEX.fullmatch(ref[7:])):
            require(gen == 1)
            allowed.add(proof.legacy_pin(row))
    require(len(allowed) == 2)
    return {"receipt": receipt, "data": rows, "result_text": raw}, frozenset(allowed)


def _snapshot(conn, cycle, original):
    ring = cycle.ring
    conn.execute("SET LOCAL ROLE general35_broker")
    _registered(conn, ring)
    read, nonce = _pair(conn, cycle, original)
    current = {k: [row[0] for row in conn.execute(query).fetchall()]
               for k, query in rb.ROWS.items()}
    current.update(seal=ring.seal, old_receipt_count=RAW_SETS[0][1],
                   old_receipt_digest=RAW_SETS[0][2], memories=[])
    for role in ROLES:
        # Only fixed names from the reviewed enum, never a claim or an input.
        conn.execute("SET LOCAL ROLE general35_" + role)
        require(conn.execute("SELECT current_user=%s", ("general35_" + role,)).fetchone() == (True,))
        actor = ring.member(role)
        own = [row[0] for row in conn.execute(rb.MEMORY_NEW).fetchall()]
        require(len(own) == 4 and all(m["agent_id"] == actor for m in own))
        current["memories"].extend(own)
        if role == ROLES[0]:
            result, pins = _memory(conn, actor, original[5][1][0]["parameter"]["space"], read)
    conn.execute("RESET ROLE")
    return current, result, nonce, pins


def _check_local(report):
    expected = {"status": "D2_LOCAL_INSPECTION_ONLY", "journal_state": "ACTIVE",
                "chain_sha256": proof.D2_CHAIN, "file_identity_sha256": proof.D2_ID,
                "journal_sha256": proof.D2_FILE, "claims": 2, "settled": 1,
                "pending": True, "last_settled": "open", "issued": 0,
                "d1_chain_verified": True, "d1_receipt_set_verified": True,
                "d1_unchanged": True, "explicit_acl": True, "writes": 0,
                "pg_readback_verified": False, "recovery_authorized": False}
    require(canonical(report) == canonical(expected))


def compare(conn, pid):
    """Read one stable database snapshot while both private NTFS guards are held."""
    check_lease(conn, pid)
    with inspector._private_snapshot() as (report, cycle, original):
        _check_local(report)
        check_lease(conn, pid)
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            conn.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
            conn.execute("SET LOCAL TIME ZONE 'UTC'")
            conn.execute("SET LOCAL lock_timeout TO '5s'")
            conn.execute("SET LOCAL statement_timeout TO '15s'")
            require(conn.execute("SHOW transaction_isolation").fetchone() == ("repeatable read",))
            check_lease(conn, pid)
            after, result, nonce, pins = _snapshot(conn, cycle, original)
            check_lease(conn, pid)
            summary = proof.reconcile(cycle, original, report["file_identity_sha256"],
                                      report["journal_sha256"], after, result, nonce, pins)
            require(summary["pending_receipt_set_sha256"] == PAIR_DIGEST)
        check_lease(conn, pid)
    check_lease(conn, pid)
    return {**summary, "pg_readback_verified": True, "replay": False, "new_challenges": 0,
            "session_closed": False, "paid_usd": 0, "operational_go": False}
