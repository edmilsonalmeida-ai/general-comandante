"""Read the ledger without creating or writing to it."""
import argparse
from contextlib import closing
import json
import sqlite3
from pathlib import Path


def status(path):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        row = db.execute("SELECT cap FROM config WHERE id=1").fetchone()
        if not row or type(row[0]) is not int or row[0] <= 0:
            raise sqlite3.DatabaseError("missing or invalid budget cap")
        cap = row[0]
        actual, reserved = db.execute(
            "SELECT COALESCE(SUM(actual),0), "
            "COALESCE(SUM(CASE WHEN actual IS NULL THEN reserved ELSE 0 END),0) FROM calls"
        ).fetchone()
        return {"cap_micro_usd": cap, "spent_micro_usd": actual, "reserved_micro_usd": reserved,
                "available_micro_usd": cap - actual - reserved}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("ledger")
    print(json.dumps(status(p.parse_args().ledger)))
