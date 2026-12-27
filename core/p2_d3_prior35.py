"""Read-only D3 entry check on the existing GENERAL LAB host.

Require the already held lease and the original protected stores. No broker
commands, logins, credentials, replay, or authority to run an assessment.
The returned metadata and all SQLite material are private.
"""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import os
import sqlite3
import sys

from core import p2_journal35 as journal, p2_retention35 as retention
from core import p2_retention_carry_host35 as host, p2_retention_carry_journal35 as carry
from core import p2_retention_carry_storage35 as storage, p2_retention_journal35 as d2
from core import p2_retention_inspect35 as inspection, p2_retention_reconcile35 as original
from core import p2_windows_store35 as nt
from core.colony_postgres_broker import Broker
from core.p2_coordinator35 import stable_snapshot
from core.ring9_host_readback import HostReadback
from core.ring9_runtime import Ring, ROLES, check_binding, require

from experimentos.general35.d3_public_scope_candidate.core import p2_d3_carry_anchor35 as anchor

# Prospective pins from read-only run 52102412847, job 161106219510.
FILE = 'f99b8d86601d9f146268b3aa59ac6f141ee273ac73892ca6c3cc205b0bc71e73'
IDENTITY = '631fcfe0768e5e0299cd3e214ec73a390503c722acc4dc049e3d51a06ad31205'
CHAIN = anchor.D2_CHAIN
SNAPSHOT = anchor.CURRENT_PIN


def check_pins(file_hash, identity_hash):
    require(file_hash == FILE and identity_hash == IDENTITY)


@dataclass(frozen=True, repr=False)
class Prior:
    ring: Ring
    old_sessions: frozenset
    old_assessments: frozenset
    lesson_key: str
    legacy: tuple
    last_close: datetime
    snapshot: str
    chain: str
    spaces: tuple


def _verify(cycle, origin, data, identity, current, opaque, spaces):
    """Only for audited journals and an independent PostgreSQL readback."""
    stopped = origin.d2_audit
    require(stopped[2] == 'ACTIVE' and stopped[3] == original.D2_CHAIN
            and len(stopped[5]) == 2 and stopped[6] is True
            and [len(opaque[r]) for r in ROLES] == [2, 2, 0, 0, 0, 0, 0, 0, 0])
    anchor.verify_completed(data, cycle, origin, stopped[0]['before'], current, opaque, identity)
    rows = data[5]
    used = d2.used_ids(cycle, rows)
    require(len(used) == 27)
    return Prior(cycle.ring, frozenset(x['session_id'] for x in current['sessions']),
                 used, cycle.prior.cycle.memory()['key'], tuple(opaque[r] for r in ROLES),
                 carry.timestamp(rows[-1][1]),
                 anchor.CURRENT_PIN, anchor.D2_CHAIN, spaces)


@contextmanager
def _archive(origin, guard):
    base = origin.base
    area = base.directory.parent / storage.AREA
    path = area / storage.FILENAME
    api = base.api
    with api.hold(area, 'DIRECTORY_ACL') as directory, api.hold(path, 'FILE_CHANGE') as handle:
        entry = nt._directory(api, directory, base.sid, base.volume, private=True)
        refs = base.refs[:-1] + [(area, entry, {'private': True})]
        require(len({x[1][0] for x in refs}) == len(refs)
                and entry[0] != base.refs[-1][1][0]
                and nt.acl._effective_directory_access(area, base.sid) is True)
        sibling = nt.Store(api, base.sid, area, refs, base.token, base.integrity)
        try:
            fid = nt.fs.metadata(api.metadata(handle), directory=False, volume=base.volume)
            identity = (fid, tuple(x[1][0] for x in refs))

            def check():
                require(guard() is True and origin.verify_original() is True)
                sibling.check()
                require(set(os.listdir(area)) == {storage.FILENAME}
                        and sibling.file(path, 'database') == fid)
                return inspection.file_hash(path, api, fid, base.volume)

            first = check()
            check_pins(first, journal.sha(journal.pack(identity)))
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True,
                                         isolation_level=None, timeout=5)) as db:
                nt.settings(db, readonly=True)
                require(nt._runtime(db) == base.runtime)
                data = host._read_audit(db, d2.audit)
            require(check() == first)
            yield data, identity
            require(check() == first)
        finally:
            sibling.active = False


def read_prior(connection, broker, *, lease):
    """Verify the *completed* carry. Never dispatch the stopped D2 read again."""
    try:
        require(sys.platform == 'win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
                and type(broker) is Broker)
        guard = host._lease_guard(connection, lease)
        with host.original_scope() as origin, _archive(origin, guard) as (data, ident):
            stopped = origin.d2_audit
            before = stopped[0]['before']
            prior = retention._recover(origin.d1_audit, before, chain=retention.D1_CHAIN,
                                       receipt_set=retention.D1_RECEIPTS,
                                       observed_at=datetime.now(timezone.utc))
            plan = stopped[0]['plan']
            cycle = retention.Retention(prior, plan['nonce'], plan['sessions'])
            require(journal.pack(plan) == journal.pack(d2.plan(cycle)))
            check_binding(broker, cycle.ring)
            reader = HostReadback(connection, broker, cycle.ring)
            current = stable_snapshot(reader())
            opaque = anchor._legacy_pins(connection, broker, cycle, guard)
            spaces = tuple(host._scope_space(broker, cycle, role)[1].removesuffix('/')
                           for role in ROLES)
            verified = _verify(cycle, origin, data, ident, current, opaque, spaces)
            require(guard() is True and journal.pack(stable_snapshot(reader())) == journal.pack(current))
        require(guard() is True)
        return verified
    except Exception:
        raise PermissionError('D3_PRIOR_STOP_PRESERVE_ALL') from None
