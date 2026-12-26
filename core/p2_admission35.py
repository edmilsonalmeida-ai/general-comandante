"""Single real admission of a LAB host job. No agent or broker operation.

C is retained in the B area under a separate fixed filename. Its journal
records the host job's own claim (not a request in the name of any agent).
No repair, retry, writable reopen, deletion, credentials or private logging.
"""
from contextlib import closing
import os
import re
import secrets
import sqlite3

from core import p2_journal35 as j
from core import p2_windows_store35 as nt

ANCHOR_B = "54dc9b81417f7cca65d590f061b3a89878075bd3d8acc956f8d5b6cc231ace4a"
PURPOSE = "GENERAL35_HOST_C1_INTERRUPTION"
HEX = re.compile("[0-9a-f]{64}")


class Stop(PermissionError):
    pass


class AlreadyAdmitted(Stop):
    pass


class Lost(Stop):
    pass


def need(ok):
    if not ok:
        raise Stop("ADMISSION_REFUSED")


def held(lease):
    if lease() is not True:
        raise Lost("LEASE_LOST")


def allocation_guard(area):
    area.check()
    names = set(os.listdir(area.directory))
    if nt.ADMISSION in names:
        raise AlreadyAdmitted("RECOVERY_READ_ONLY")
    need(names == {nt.PROBE})
    for name in (nt.ADMISSION, nt.JOURNAL):
        for suffix in ("", "-wal", "-shm", "-journal"):
            area.api.absent(area.directory / (name + suffix), "TARGET_PRESENT")


def verify(area, fid, rollback=False):
    area.check()
    names = {nt.PROBE, nt.ADMISSION}
    if rollback:
        names.add(nt.ADMISSION + "-journal")
    need(set(os.listdir(area.directory)) == names)
    need(area.file(area.directory / nt.ADMISSION, "database") == fid)
    if rollback:
        other = area.file(area.directory / (nt.ADMISSION + "-journal"), "rollback")
        need(fid != other)


def manifest(run, sha, anchor, fid, fence):
    nt._principal(run, sha)
    need(HEX.fullmatch(anchor) and HEX.fullmatch(fence))
    return {"purpose": PURPOSE, "run": run, "source_sha": sha, "store_proof": anchor,
            "identity": list(fid), "lease_digest": fence}


def claim(db, payload, check_rollback, lease):
    """Commit a real, uncompleted operation in the production journal schema."""
    held(lease)
    db.executescript("BEGIN IMMEDIATE;" + j.SCHEMA)
    check_rollback()
    raw = j.pack(payload)
    mpin = j.sha(raw)
    fence = payload["lease_digest"]
    chain = j.digest(["p2-journal-v1", mpin, fence])
    db.execute("INSERT INTO control VALUES(1,?,?,?,?,?,NULL,NULL,NULL)",
               (raw, mpin, fence, "ACTIVE", chain))
    nonce = secrets.token_hex(24)
    req = {"action": PURPOSE, "nonce": nonce, "request_sha256": j.digest([payload, nonce])}
    record = j.pack({"ordinal": 0, "role": "host_admission", "parameter": req,
                     "challenge": None, "answer": None, "source": None})
    j.persist_claim(db, chain, 0, req, record)
    audit(db, payload)
    check_rollback()
    held(lease)
    db.commit()
    held(lease)


def audit(db, expected):
    m, fence, state, _, issues, rows, pending, _ = j.audit(db)
    need(m == expected and fence == expected["lease_digest"] and state == "ACTIVE"
         and not issues and len(rows) == 1 and rows[0][1] is None and pending)
    row = rows[0][0]
    nonce = row["parameter"]["nonce"]
    need(re.fullmatch("[0-9a-f]{48}", nonce))
    need(row == {"ordinal": 0, "role": "host_admission", "challenge": None,
                 "source": None, "answer": None,
                 "parameter": {"action": PURPOSE, "nonce": nonce,
                               "request_sha256": j.digest([expected, nonce])}})


def write_once(anchor, run, sha, fence, lease):
    with nt.storage() as area:
        allocation_guard(area)
        nt.check_marker(area, anchor=anchor)
        held(lease)
        path = area.directory / nt.ADMISSION
        fid = area.api.create_database(path, area.sid, area.volume)
        verify(area, fid)
        payload = manifest(run, sha, anchor, fid, fence)
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True,
                                     isolation_level=None, timeout=2)) as db:
            nt.settings(db, readonly=False)
            need(nt._runtime(db) == area.runtime)
            verify(area, fid)
            claim(db, payload, lambda: verify(area, fid, True), lease)
        verify(area, fid)
        nt.check_marker(area, anchor=anchor)
        held(lease)
        return nt.admission_pin(area, anchor, fid)


def read_only(anchor, run, sha, fence, pin):
    """Reopen without create/recovery; bind prior file and full byte digest."""
    need(type(pin) is str and HEX.fullmatch(pin))
    with nt.storage() as area:
        path = area.directory / nt.ADMISSION
        fid = area.file(path, "database")
        verify(area, fid)
        need(nt.admission_pin(area, anchor, fid) == pin)
        nt.check_marker(area, anchor=anchor)
        expected = manifest(run, sha, anchor, fid, fence)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True,
                                     isolation_level=None, timeout=2)) as db:
            db.execute("PRAGMA query_only=ON")
            nt.settings(db, readonly=True)
            need(nt._runtime(db) == area.runtime and db.execute("PRAGMA query_only").fetchone() == (1,))
            need(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
            db.execute("BEGIN")
            audit(db, expected)
            db.rollback()
        verify(area, fid)
        try:
            allocation_guard(area)
        except AlreadyAdmitted:
            pass
        else:
            raise Stop("UNEXPECTED_ALLOCATION")
        need(nt.admission_pin(area, anchor, fid) == pin)
        return j.digest(["C1.identity", anchor, fid, pin])
