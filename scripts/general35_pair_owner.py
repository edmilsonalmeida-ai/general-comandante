"""Trusted operator library for first enrollment, never a worker or hosted job.

No CLI, login discovery, background enrollment or production path. The operator
supplies the reviewed pin and an independently authenticated private channel.
Admin connections never cross the channel or become broker connections.
"""

import re
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from time import monotonic

from core.colony_postgres_broker import Authenticator, Binding, Broker
from core.colony_registry import ColonyRegistry
from scripts import general35_pair_review as check

INVENTORY = Path(__file__).resolve().parents[1] / "docs/missoes/role_inventory35.json"
INVENTORY_SHA = "e14b9668f8888f12e28020df6febfa0179a28ac50b154b03e78843173b9bc125"
GUARD = """
SELECT current_database()='general_lab'
 AND current_setting('transaction_isolation')='read committed'
 AND current_user=session_user
 AND EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND (rolsuper OR rolbypassrls))
 AND (SELECT count(*)=10 FROM pg_class WHERE relnamespace='general_colony35'::regnamespace
      AND relkind='r' AND relowner=current_user::regrole AND relrowsecurity AND relforcerowsecurity
      AND relname IN ('identity','session','memory','message','ack','broker_epoch','broker_member',
                      'broker_receipt','rotation_receipt_seal','revocation_quarantine'))
 AND (SELECT count(*)=3 FROM pg_trigger t JOIN pg_proc p ON p.oid=t.tgfoid
      WHERE t.tgenabled='O' AND NOT p.prosecdef AND p.pronamespace='general_colony35'::regnamespace
      AND p.proowner=current_user::regrole AND (t.tgrelid,t.tgname,p.proname) IN
       (('general_colony35.broker_epoch'::regclass,'require_drained_broker_epoch','require_drained_broker_epoch'),
        ('general_colony35.broker_epoch'::regclass,'zz_capture_rotation_receipt_seal','capture_rotation_receipt_seal'),
        ('general_colony35.broker_member'::regclass,'capture_revocation_quarantine','capture_revocation_quarantine')))
 AND EXISTS (SELECT FROM pg_roles WHERE rolname='general35_host' AND rolcanlogin AND NOT
              (rolsuper OR rolbypassrls OR rolinherit OR rolcreaterole OR rolcreatedb OR rolreplication))
 AND (SELECT count(*)=3 FROM pg_roles WHERE rolname IN ('general35_general','general35_micelio','general35_broker')
      AND NOT (rolcanlogin OR rolsuper OR rolbypassrls OR rolinherit OR rolcreaterole OR rolcreatedb OR rolreplication)
      AND pg_has_role('general35_host',oid,'SET'))
 AND NOT EXISTS (SELECT FROM pg_roles r CROSS JOIN pg_class c
      WHERE c.relnamespace='general_colony35'::regnamespace AND left(r.rolname,10)='general35_'
      AND c.relname IN ('identity','broker_member','broker_epoch')
      AND has_any_column_privilege(r.oid,c.oid,'INSERT'))
 AND (SELECT encode(sha256(convert_to(string_agg(concat_ws('|',tablename,policyname,permissive,roles,cmd,qual,with_check),
       chr(10) ORDER BY tablename COLLATE "C",policyname COLLATE "C"),'UTF8')),'hex')
       FROM pg_policies WHERE schemaname='general_colony35' AND tablename IN
       ('identity','session','memory','message','ack','broker_epoch','broker_member','broker_receipt'))
       = 'ee6d3d4c7d232de5e5f761c4ef5b73e04984443ca16a60f5715eeb25a2012b62'
"""
LOCK = """LOCK TABLE general_colony35.broker_epoch, general_colony35.broker_member,
    general_colony35.identity, general_colony35.session, general_colony35.message,
    general_colony35.ack, general_colony35.memory, general_colony35.broker_receipt,
    general_colony35.rotation_receipt_seal, general_colony35.revocation_quarantine
    IN SHARE ROW EXCLUSIVE MODE"""
EMPTY = """
SELECT NOT EXISTS(SELECT FROM general_colony35.identity)
  AND NOT EXISTS(SELECT FROM general_colony35.broker_epoch)
  AND NOT EXISTS(SELECT FROM general_colony35.broker_member)
  AND NOT EXISTS(SELECT FROM general_colony35.broker_receipt)
  AND NOT EXISTS(SELECT FROM general_colony35.session)
  AND NOT EXISTS(SELECT FROM general_colony35.message)
  AND NOT EXISTS(SELECT FROM general_colony35.ack)
  AND NOT EXISTS(SELECT FROM general_colony35.memory)
  AND NOT EXISTS(SELECT FROM general_colony35.rotation_receipt_seal)
  AND NOT EXISTS(SELECT FROM general_colony35.revocation_quarantine)
"""


def require(valid):
    if not valid:
        raise PermissionError("first_enrollment_denied")


def _proposal(pins, accounts, expected):
    require(type(expected) is str and re.fullmatch("[a-f0-9]{64}", expected))
    proposal = check.plan(pins, accounts)
    require(compare_digest(check.digest([check.DOMAIN, proposal]), expected))
    require(
        proposal["generation"] == 1
        and sha256(INVENTORY.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        == INVENTORY_SHA
    )
    registry = ColonyRegistry(proposal["manifest"], inventory_path=INVENTORY)
    keys = {actor: bytes.fromhex(p[1]) for actor, p in proposal["principals"].items()}
    auth = Authenticator(
        keys,
        audience=check.AUDIENCE,
        epoch=check.EPOCH,
        generation=1,
        manifest_digest=registry.digest,
    )
    bindings = {
        e.agent_id: Binding(e.agent_id, "general35_" + e.role, e.runtime_binding)
        for e in registry.list_agents()
    }
    require(
        compare_digest(Broker(None, auth, registry, bindings).seal, proposal["seal"])
    )
    return proposal


def _verify(pin, run_id, read_private, invoke_private):
    pins, users = read_private()
    p = _proposal(pins, users, pin)
    fresh, _ = check.review(pins, users, run_id, invoke_private)
    require(compare_digest(fresh, pin))
    require(_proposal(*read_private(), pin) == p)
    return p


def _matches(conn, p):
    rows = sorted((a, row[0]) for a, row in p["principals"].items())
    require(
        conn.execute(
            "SELECT generation,epoch,seal FROM general_colony35.broker_epoch"
        ).fetchall()
        == [(1, check.EPOCH, p["seal"])]
    )
    require(
        conn.execute(
            'SELECT agent_id,authority,principal FROM general_colony35.identity ORDER BY agent_id COLLATE "C"'
        ).fetchall()
        == [(a, "postgres-role", r) for a, r in rows]
    )
    require(
        conn.execute(
            'SELECT agent_id,principal,generation,revoked_at FROM general_colony35.broker_member ORDER BY agent_id COLLATE "C"'
        ).fetchall()
        == [(a, r, 1, None) for a, r in rows]
    )


def _check_owner(conn):
    conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
    conn.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
    conn.execute("SET LOCAL lock_timeout TO '3s'")
    conn.execute("SET LOCAL statement_timeout TO '10s'")
    # Reject an unrelated login before resolving any private schema objects.
    require(
        conn.execute("""SELECT current_database()='general_lab' AND
        current_user=session_user AND EXISTS(
          SELECT FROM pg_namespace n JOIN pg_roles r ON r.oid=n.nspowner
          WHERE n.nspname='general_colony35' AND r.rolname=current_user
          AND (r.rolsuper OR r.rolbypassrls))""").fetchone()
        == (True,)
    )
    require(conn.execute(GUARD).fetchone() == (True,))


def inspect_first(owner, *, expected_pin, read_private):
    """Read only. Reconcile before considering any uncertain prior result."""
    from psycopg.pq import TransactionStatus

    require(
        owner.autocommit and owner.info.transaction_status == TransactionStatus.IDLE
    )
    with owner.transaction():
        owner.execute("SET TRANSACTION READ ONLY")
        _check_owner(owner)
        p = _proposal(*read_private(), expected_pin)
        _matches(owner, p)
    return {"members_verified": 2, "generation": 1, "sessions_proven": False}


def enroll_first(owner, *, expected_pin, run_id, read_private, invoke_private):
    """Run only in the approved operator process, with an idle dedicated LAB owner.

    The pin is taken independently from the approved WSL review. The two private
    callables must be authenticated out of band. No caller data is executable.
    A lost response after commit must be reconciled via inspect_first, never replayed.
    """
    from psycopg.pq import TransactionStatus

    require(
        owner.autocommit and owner.info.transaction_status == TransactionStatus.IDLE
    )
    with owner.transaction():
        owner.execute("SET TRANSACTION READ ONLY")
        _check_owner(owner)
        require(owner.execute(EMPTY).fetchone() == (True,))
    started = monotonic()
    p = _verify(expected_pin, run_id, read_private, invoke_private)
    with owner.transaction():
        _check_owner(owner)
        owner.execute(LOCK)
        require(
            owner.execute(GUARD).fetchone() == (True,)
            and owner.execute(EMPTY).fetchone() == (True,)
        )
        require(monotonic() - started < 110)
        owner.execute(
            "INSERT INTO general_colony35.broker_epoch(generation,epoch,seal) VALUES (1,%s,%s)",
            (check.EPOCH, p["seal"]),
        )
        for actor, (role, _) in p["principals"].items():
            owner.execute(
                "INSERT INTO general_colony35.identity(agent_id,authority,principal) VALUES (%s,'postgres-role',%s)",
                (actor, role),
            )
            owner.execute(
                "INSERT INTO general_colony35.broker_member(generation,agent_id,principal) VALUES (1,%s,%s)",
                (actor, role),
            )
        _matches(owner, p)
        require(monotonic() - started < 120)
    return inspect_first(owner, expected_pin=expected_pin, read_private=read_private)
