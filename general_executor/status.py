import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

def status(path):
    uri=Path(path).resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True)) as db:
        db.execute("BEGIN")
        cap=db.execute("SELECT cap FROM config WHERE id=1").fetchone()[0]
        actual,reserved=db.execute("SELECT COALESCE(SUM(actual),0), COALESCE(SUM(CASE WHEN actual IS NULL THEN reserved ELSE 0 END),0) FROM calls").fetchone()
        return {"cap_micro_usd":cap,"spent_micro_usd":actual,"reserved_micro_usd":reserved,"available_micro_usd":cap-actual-reserved}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("ledger")
    print(json.dumps(status(p.parse_args().ledger)))
