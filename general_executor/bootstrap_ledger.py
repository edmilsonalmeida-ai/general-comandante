"""Provision a ledger explicitly on the persistent, trusted host.

Provisioning is not reconciliation. It never overwrites or repairs an existing
database, even if invalid. Only the operator can reconcile the canonical ledger
against previous spending before enabling a live run.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from general_executor.executor import CAP_MICRO_USD
from general_executor.status import status


def _create_atomic(path: Path) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Build privately on the same filesystem. Publish only the fully committed
    # database, with a no-overwrite operation. An unsupported filesystem fails
    # closed; do not fall back to replacing the target or sharing copies.
    with tempfile.TemporaryDirectory(prefix=".general-ledger-", dir=path.parent) as tmp:
        prepared = Path(tmp) / "prepared.db"
        fd = os.open(prepared, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(prepared)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("CREATE TABLE config (id INTEGER PRIMARY KEY CHECK(id=1), cap INTEGER NOT NULL)")
            conn.execute("INSERT INTO config VALUES (1,?)", (CAP_MICRO_USD,))
            conn.execute("CREATE TABLE calls (id TEXT PRIMARY KEY, reserved INTEGER NOT NULL, actual INTEGER, receipt TEXT)")
        try:
            os.link(prepared, path)
            return True
        except FileExistsError:
            return False


def bootstrap(path: Path) -> dict:
    try:
        path = Path(path).resolve()
        created = _create_atomic(path) if not path.exists() else False
        counts = status(path)
    except (OSError, RuntimeError, sqlite3.Error, ValueError):
        return {"ok": False, "error": "ledger_unavailable_or_invalid", "reconciliation_verified": False}
    if counts["cap_micro_usd"] != CAP_MICRO_USD:
        return {"ok": False, "error": "ledger_exists_cap_mismatch", "reconciliation_verified": False}
    return {"ok": True, "created": created, "reconciliation_verified": False, **counts}


def main() -> int:
    if len(sys.argv) != 2:
        print("Uso: python -m general_executor.bootstrap_ledger /caminho/ledger.db", file=sys.stderr)
        return 2
    result = bootstrap(Path(sys.argv[1]))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
