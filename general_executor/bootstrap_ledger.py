#!/usr/bin/env python3
"""Cria o ledger SQLite canônico UMA vez. Nunca reinicia gasto existente.

Uso (no host persistente, fora do CI):
  python -m general_executor.bootstrap_ledger /caminho/absoluto/general_shared_ledger.db

Depois de conciliar gastos externos (se houver):
  export GENERAL_SHARED_LEDGER=/caminho/absoluto/general_shared_ledger.db
  export GENERAL_LEDGER_RECONCILED=1
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

CAP_MICRO_USD = 2_000_000


def bootstrap(path: Path) -> dict:
    path = path.resolve()
    if path.exists():
        uri = path.as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True) as db:
            cap = db.execute("SELECT cap FROM config WHERE id=1").fetchone()
            if not cap or cap[0] != CAP_MICRO_USD:
                return {"ok": False, "error": "ledger_exists_cap_mismatch", "path": str(path)}
            spent, reserved = db.execute(
                "SELECT COALESCE(SUM(actual),0), "
                "COALESCE(SUM(CASE WHEN actual IS NULL THEN reserved ELSE 0 END),0) FROM calls"
            ).fetchone()
            return {
                "ok": True,
                "created": False,
                "path": str(path),
                "cap_micro_usd": CAP_MICRO_USD,
                "spent_micro_usd": spent,
                "reserved_micro_usd": reserved,
                "available_micro_usd": CAP_MICRO_USD - spent - reserved,
                "message": "Ledger já existe — não reinicializado.",
            }

    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30, isolation_level=None)
    try:
        conn.execute("CREATE TABLE config (id INTEGER PRIMARY KEY CHECK(id=1), cap INTEGER NOT NULL)")
        conn.execute("INSERT INTO config VALUES (1,?)", (CAP_MICRO_USD,))
        conn.execute(
            "CREATE TABLE calls (id TEXT PRIMARY KEY, reserved INTEGER NOT NULL, "
            "actual INTEGER, receipt TEXT)"
        )
    finally:
        conn.close()
    return {
        "ok": True,
        "created": True,
        "path": str(path),
        "cap_micro_usd": CAP_MICRO_USD,
        "spent_micro_usd": 0,
        "reserved_micro_usd": 0,
        "available_micro_usd": CAP_MICRO_USD,
        "message": "Ledger canônico criado. Defina GENERAL_SHARED_LEDGER e, após conciliação, GENERAL_LEDGER_RECONCILED=1.",
    }


def main() -> int:
    if len(sys.argv) != 2:
        print("Uso: python -m general_executor.bootstrap_ledger /caminho/ledger.db", file=sys.stderr)
        return 2
    result = bootstrap(Path(sys.argv[1]))
    print(result)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
