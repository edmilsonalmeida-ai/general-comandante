"""Read-only reconciliation of sanitized evidence; never authorizes a live run."""
from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

CAP = 2_000_000
SOURCES = ("ledger", "legacy", "provider")

def identifier(value):
    if (not isinstance(value, str) or not value or len(value) > 200
            or value != value.strip() or not value.isprintable()):
        raise ValueError("invalid identifier")
    return value

def amount(value):
    if type(value) is not int or value < 0:
        raise ValueError("invalid amount")
    return value

def _unique_fields(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError("duplicate JSON field")
        record[key] = value
    return record

def snapshot(path):
    with closing(sqlite3.connect(Path(path).resolve(strict=True).as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        if db.execute("SELECT id,cap FROM config").fetchall() != [(1, CAP)]:
            raise ValueError("cap mismatch")
        settled, pending = [], []
        for reserved, actual, raw in db.execute("SELECT reserved, actual, receipt FROM calls"):
            amount(reserved)
            if not reserved:
                raise ValueError("empty reservation")
            if actual is None:
                pending.append(reserved)
                continue
            amount(actual)
            if actual > reserved:
                raise ValueError("settlement exceeds reservation")
            record = json.loads(raw, object_pairs_hook=_unique_fields)
            reply = record["reply"]
            if amount(record["cost_micro_usd"]) != actual:
                raise ValueError("receipt amount mismatch")
            if record.get("cost_basis") != "conservative_token_tariff":
                raise ValueError("ledger contains non-live or unknown evidence")
            settled.append((identifier(record["provider"]), identifier(reply["identifier"]), actual))
        return settled, pending

def read_export(path):
    rows = []
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            record = json.loads(line, object_pairs_hook=_unique_fields)
            if set(record) != {"provider", "provider_id", "cost_micro_usd"}:
                raise ValueError("unexpected export fields")
            rows.append((identifier(record["provider"]), identifier(record["provider_id"]), amount(record["cost_micro_usd"])))
    return rows

def reconcile(ledger, pending, legacy, provider):
    # Internal receipts may both record the same call, but repeated debit
    # lines from a provider must be investigated, not silently deduplicated.
    by_key, duplicates = {}, 0
    for source, rows in zip(SOURCES, (ledger, legacy, provider)):
        for name, receipt, cost in rows:
            entry = by_key.setdefault((name, receipt), {})
            if source in entry:
                duplicates += 1
            entry.setdefault(source, []).append(cost)
    conflicts = sum(len({cost for values in entry.values() for cost in values}) > 1
                    for entry in by_key.values())
    no_provider = sum("provider" not in entry for entry in by_key.values())
    no_local = sum("ledger" not in entry and "legacy" not in entry for entry in by_key.values())
    held = sum(pending)
    provider_debits = sum(row[2] for row in provider)
    consistent = bool(provider) and not (
        conflicts or no_provider or no_local or duplicates or pending or provider_debits > CAP)
    return {"matched_evidence": consistent, "live_authorized": False,
            "unique_receipts": len(by_key), "conflicts": conflicts, "same_source_duplicates": duplicates,
            "missing_provider_receipts": no_provider, "missing_local_receipts": no_local,
            "unsettled_reservations": len(pending), "reserved_micro_usd": held,
            "provider_debits_micro_usd": provider_debits, "cap_micro_usd": CAP}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--legacy", required=True)
    ap.add_argument("--provider", required=True)
    args = ap.parse_args()
    try:
        settled, pending = snapshot(args.ledger)
        output = reconcile(settled, pending, read_export(args.legacy), read_export(args.provider))
    except (OSError, sqlite3.Error, TypeError, ValueError, KeyError, OverflowError):
        output = {"matched_evidence": False, "live_authorized": False, "error": "evidence_unavailable_or_invalid"}
    print(json.dumps(output, sort_keys=True))
    return 0 if output["matched_evidence"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
