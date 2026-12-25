"""HÓRUS #91. Inactive, local, metadata-only receipt replay store.

Not a financial ledger; no broker, network, clinical data, proof of source,
anti-rollback guarantee, cross-host synchronization or authorization.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import sys
from types import ModuleType

SCHEMA = 1
APP_ID = 0x48525331  # HRS1
MAX_BATCH = 128
ID_RX = re.compile(r"[a-f0-9]{32}\Z", re.ASCII)
SHA_RX = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)
META_SQL = """CREATE TABLE store_identity(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 store_id TEXT NOT NULL CHECK(length(store_id)=32),
 scope TEXT NOT NULL CHECK(scope='LAB_ONLY'))"""
ROWS_SQL = """CREATE TABLE receipts(
 receipt_id TEXT NOT NULL PRIMARY KEY CHECK(length(receipt_id)=32),
 pin TEXT NOT NULL UNIQUE CHECK(length(pin)=64),
 key_sha256 TEXT NOT NULL UNIQUE CHECK(length(key_sha256)=64),
 scope TEXT NOT NULL CHECK(scope='LAB_ONLY'))"""
NAME = "receipts.sqlite3"
GATE_SHA = "12dd90d0474b8fce5509bb4954cab1af65aabf2bc99dc610891c3f3de183e215"

class StoreDenied(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise StoreDenied(reason)

def matches(rx, value):
    return type(value) is str and rx.fullmatch(value) is not None

def private_path(p, mode, directory):
    try:
        s = p.lstat()
    except OSError:
        raise StoreDenied("PATH_UNAVAILABLE") from None
    require((stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode))
            and stat.S_IMODE(s.st_mode) == mode and s.st_uid == os.geteuid()
            and (directory or s.st_nlink == 1), "PRIVATE_PATH")
    require(p.resolve(strict=True) == p, "NONCANONICAL")

def root_path(path):
    p = Path(path)
    require(p.is_absolute() and p.name not in ("", ".", "..")
            and ".." not in p.parts, "ABSOLUTE_PRIVATE_PATH")
    return p

def validate_location(root):
    private_path(root, 0o700, True)
    p = root / NAME
    private_path(p, 0o600, False)
    # SQLite's fixed DELETE rollback journal is the only expected sidecar.
    for suffix in ("-wal", "-shm"):
        require(not os.path.lexists(str(p) + suffix), "UNEXPECTED_SIDECAR")
    journal = Path(str(p) + "-journal")
    if os.path.lexists(journal):
        private_path(journal, 0o600, False)
    return p

def connect_rw(root):
    p = validate_location(root)
    try:
        conn = sqlite3.connect(p.as_uri() + "?mode=rw", uri=True, isolation_level=None, timeout=2)
    except sqlite3.Error:
        raise StoreDenied("UNAVAILABLE_OR_CORRUPT") from None
    return conn

def initialize(path):
    """Create one fresh private directory and file, explicitly; never reinitialize."""
    root = root_path(path)
    try:
        require(root.parent.resolve(strict=True) == root.parent, "NONCANONICAL_PARENT")
        root.mkdir(mode=0o700)  # EEXIST is denial, not restore.
        private_path(root, 0o700, True)
        fd = os.open(root / NAME, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        conn = connect_rw(root)
        try:
            conn.execute("PRAGMA journal_mode=DELETE")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(f"PRAGMA application_id={APP_ID}")
            conn.execute(f"PRAGMA user_version={SCHEMA}")
            conn.execute(META_SQL)
            conn.execute(ROWS_SQL)
            identity = secrets.token_hex(16)
            conn.execute("INSERT INTO store_identity VALUES(1,?,'LAB_ONLY')", (identity,))
            conn.commit()
        finally:
            conn.close()
        validate_location(root)
        return identity
    except (sqlite3.Error, OSError):
        # A failed or interrupted init can leave an unusable path; never repair
        # or initialize it implicitly. Owner must investigate separately.
        raise StoreDenied("INIT_DENIED_OR_INCOMPLETE") from None

def key_digest(key):
    return hashlib.sha256(json.dumps(key, ensure_ascii=True, sort_keys=True,
                                     separators=(",", ":")).encode("ascii")).hexdigest()

def verify_database(conn, identity):
    require(conn.execute("PRAGMA application_id").fetchone() == (APP_ID,)
            and conn.execute("PRAGMA user_version").fetchone() == (SCHEMA,), "STORE_VERSION")
    require(conn.execute("PRAGMA journal_mode").fetchone() == ("delete",), "JOURNAL_MODE")
    require(conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "CORRUPT")
    rows = conn.execute("SELECT type,name,sql FROM sqlite_master ORDER BY name").fetchall()
    expected = [("table","receipts",ROWS_SQL),
                ("index","sqlite_autoindex_receipts_1",None),
                ("index","sqlite_autoindex_receipts_2",None),
                ("index","sqlite_autoindex_receipts_3",None),
                ("table","store_identity",META_SQL)]
    require(rows == expected, "SCHEMA_DRIFT")
    require(conn.execute("SELECT singleton,store_id,scope FROM store_identity").fetchall() == [(1,identity,"LAB_ONLY")],
            "STORE_IDENTITY")
    # Check row invariants in addition to SQLite's structural integrity checks.
    for rid, pin, key_sha, scope in conn.execute("SELECT receipt_id,pin,key_sha256,scope FROM receipts"):
        require(matches(ID_RX, rid) and matches(SHA_RX, pin) and matches(SHA_RX,key_sha)
                and scope == "LAB_ONLY", "ROW_CORRUPT")

def load_gate():
    # Load exactly the reviewed source, avoiding another module on sys.path.
    path = Path(__file__).resolve().with_name("receipt_gate.py")
    try:
        fd = os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        with os.fdopen(fd,"rb") as fh:
            info = os.fstat(fh.fileno())
            require(stat.S_ISREG(info.st_mode) and info.st_size <= 16_384,"GATE_SOURCE")
            raw = fh.read(16_385)
        require(hashlib.sha256(raw).hexdigest() == GATE_SHA,"GATE_DRIFT")
        module = ModuleType("horus91_receipt_gate_pinned")
        module.__file__ = str(path)
        exec(compile(raw,str(path),"exec"),module.__dict__)
        return module
    except (OSError,SyntaxError):
        raise StoreDenied("GATE_UNAVAILABLE") from None

def rows_from_receipts(pairs):
    # Existing #91 verifier at pinned parent source is the only object parser.
    gate = load_gate()
    require(type(pairs) is list and 1 <= len(pairs) <= MAX_BATCH, "BATCH")
    rows = []
    try:
        for raw, external_pin in pairs:
            doc, pin, key = gate.validate(raw, external_pin)
            rid = doc["receipt_id"]
            require(matches(ID_RX, rid) and matches(SHA_RX, pin) and doc["scope"] == "LAB_ONLY",
                    "RECEIPT_SCOPE")
            rows.append((rid, pin, key_digest(key), "LAB_ONLY"))
    except gate.Denied:
        raise StoreDenied("RECEIPT_DENIED") from None
    return rows

def record(path, identity, pairs):
    """Validate before opening store; one atomic local transaction; never retry."""
    require(matches(ID_RX, identity), "STORE_IDENTITY")
    rows = rows_from_receipts(pairs)
    root = root_path(path)
    conn = connect_rw(root)
    begun = False
    try:
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("BEGIN IMMEDIATE")
        begun = True
        verify_database(conn, identity)
        for row in rows:
            conn.execute("INSERT INTO receipts VALUES(?,?,?,?)", row)
        conn.commit()
        begun = False
    except (StoreDenied, sqlite3.Error):
        if begun and conn.in_transaction:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
        # Database errors, including ambiguous commit, never authorize a retry.
        raise StoreDenied("STORE_DENIED_OR_UNCERTAIN") from None
    finally:
        conn.close()
    validate_location(root)
    return {"status":"METADATA_GUARD_RECORDED", "scope":"LAB_ONLY", "operational_go":False,
            "source_authenticated":False, "replay_scope":"SAME_LOCAL_STORE_ONLY",
            "anti_rollback_verified":False, "cross_host_verified":False,
            "provider_calls":0, "recorded":len(rows)}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="op",required=True)
    p = sub.add_parser("init")
    p.add_argument("--store",required=True)
    p = sub.add_parser("record")
    p.add_argument("--store",required=True)
    p.add_argument("--store-id",required=True)
    p.add_argument("--receipt",nargs=2,action="append",required=True,metavar=("PATH","EXTERNAL_SHA256"))
    args = parser.parse_args(argv)
    try:
        if args.op == "init":
            result = {"status":"INITIALIZED_NEW_PRIVATE_LAB_STORE","store_id":initialize(args.store),
                      "scope":"LAB_ONLY","operational_go":False}
        else:
            gate = load_gate()
            require(len(args.receipt)<=MAX_BATCH,"BATCH")
            try:
                pairs=[(gate.read_regular(path),pin) for path,pin in args.receipt]
            except (gate.Denied,OSError):
                raise StoreDenied("INPUT_DENIED") from None
            result=record(args.store,args.store_id,pairs)
    except (StoreDenied, OSError, sqlite3.Error, ImportError):
        print('{"status":"DENIED_OR_UNCERTAIN","scope":"LAB_ONLY","operational_go":false}',file=sys.stderr)
        return 2
    print(json.dumps(result,sort_keys=True,separators=(",",":")))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
