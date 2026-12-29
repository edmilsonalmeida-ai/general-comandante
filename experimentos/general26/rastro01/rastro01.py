"""RASTRO-01, offline accounting contract. No live API or host adapter.

Only accepts caller-supplied disposable SQLite connections and normalized
evidence. A digest here is a reference, never proof of provenance. References
to identities are opaque aliases, never secrets or hashes of credentials.
A single-slot reservation consumes the attempt, even if the process exits.
Nothing in this module dispatches, releases funds or grants authorization.
"""
import hashlib
import json
import re
from contextlib import contextmanager

CAP_MICRO = 10_000
HISTORICAL_MICRO = 957
# Pairs observed in #26 (7565701681, 7565989986), in chronological order.
HISTORY = ((106, 22), (638, 151), (1046, 176))
FLASH = ("deepseek-flash", "DeepSeek-V4.1-Flash-1214")
OLD_FLASH = ("deepseek-flash", "DeepSeek-V4.1-Flash-1017")
# Synthetic request commitment only. Input includes provider formatting.
BODY_SHA256 = hashlib.sha256(
    b'{"max_tokens":1,"messages":[{"content":"1","role":"user"}],'
    b'"model":"deepseek-flash","thinking":{"type":"disabled"}}'
).hexdigest()
DDL = """CREATE TABLE rastro01_lab(
 seq INTEGER PRIMARY KEY CHECK(seq BETWEEN 1 AND 3),
 payload TEXT NOT NULL, digest TEXT NOT NULL)"""
ROOT = hashlib.sha256(b'GENERAL/LAB_ONLY/RASTRO-01/offline/v1').hexdigest()


class Stop(ValueError):
    pass


def require(condition, code="INVALID_EVIDENCE"):
    if not condition:
        raise Stop(code)


def fields(d, names):
    require(type(d) is dict and set(d) == set(names.split()))


def integer(value, minimum=0, maximum=2**63 - 1):
    require(type(value) is int and minimum <= value <= maximum)
    return value


def ref(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value)
            and value != "0" * 64, "INVALID_REFERENCE")
    return value


def estimate(inp, out):
    # Same integer ceiling per request as general_executor/legacy_receipts26.
    return (3 * integer(inp, 1) + 12 * integer(out, 1) + 9) // 10


def balance(row):
    fields(row, "currency total_nusd granted_nusd topped_up_nusd")
    require(row["currency"] == "USD" and integer(row["total_nusd"]) ==
            integer(row["granted_nusd"]) + integer(row["topped_up_nusd"]),
            "BALANCE_INVALID")


def reserve_check(d):
    fields(d, "run binding account project key_ref historical_ledger statement balance "
              "history stages prior_held_micro request_sha256 max_input_tokens bound_evidence utc")
    for key in "run binding account project key_ref historical_ledger statement bound_evidence".split():
        ref(d[key])
    integer(d["utc"], 1)
    require(d["request_sha256"] == BODY_SHA256, "BODY_CHANGED")
    # Bound must include the template. A prompt length estimate is insufficient.
    require(estimate(d["max_input_tokens"], 1) <= CAP_MICRO, "CAP_EXCEEDED")
    balance(d["balance"])
    require(d["balance"]["total_nusd"] >= CAP_MICRO * 1000, "CREDIT_SHORT")
    # prior_held_micro describes open rows only. It is never a release
    # of the independent historical billing block in LabDispatchAuthority.
    require(integer(d["stages"]) == 5 and integer(d["prior_held_micro"]) == 0,
            "HISTORY_UNRESOLVED")
    rows = d["history"]
    require(type(rows) is list and len(rows) == 3, "HISTORY_COUNT")
    ids = set()
    for row, pair in zip(rows, HISTORY):
        fields(row, "provider_ref model input output estimate_micro")
        ids.add(ref(row["provider_ref"]))
        require(row["model"] in OLD_FLASH and (row["input"], row["output"]) == pair
                and integer(row["estimate_micro"]) == estimate(row["input"], row["output"]),
                "HISTORY_CHANGED")
    require(len(ids) == 3 and sum(r["estimate_micro"] for r in rows) == HISTORICAL_MICRO,
            "HISTORY_CHANGED")


def cache(row):
    require(integer(row["hit"]) + integer(row["miss"]) == integer(row["input"], 1),
            "CACHE_MISMATCH")


def outcome_check(d, before):
    if d == {"uncertain": "TIMEOUT"} or d == {"uncertain": "UNKNOWN"}:
        return False
    fields(d, "run binding request_sha256 provider_ref model input output hit miss total "
              "created_utc received_utc raw_sha256")
    require(all(d[k] == before[k] for k in ("run", "binding", "request_sha256")),
            "RECEIPT_SCOPE")
    ref(d["raw_sha256"])
    require(ref(d["provider_ref"]) not in {r["provider_ref"] for r in before["history"]},
            "PROVIDER_REPLAY")
    require(d["model"] in FLASH and
            before["utc"] <= integer(d["created_utc"]) <= integer(d["received_utc"]),
            "RECEIPT_INVALID")
    cache(d)
    integer(d["input"], 1, before["max_input_tokens"])
    integer(d["output"], 1, 1)
    require(integer(d["total"]) == d["input"] + d["output"], "TOTAL_MISMATCH")
    return True


def evidence_check(after, before, receipt):
    fields(after, "statement historical_ledger balance utc rows")
    require(ref(after["statement"]) != before["statement"] and
            ref(after["historical_ledger"]) == before["historical_ledger"] and
            integer(after["utc"]) >= receipt["received_utc"], "SNAPSHOT_MISMATCH")
    balance(after["balance"])
    rows = after["rows"]
    require(type(rows) is list and len(rows) == 4, "INCOMPLETE_STATEMENT")
    expected = {r["provider_ref"]: r for r in before["history"] + [receipt]}
    for row in rows:
        fields(row, "provider_ref account project key_ref model input output hit miss "
                    "debit_nusd granted_nusd topped_up_nusd")
        source = expected.pop(ref(row["provider_ref"]), None)
        require(source is not None, "UNMATCHED_OR_DUPLICATE")
        require(all(row[k] == before[k] for k in ("account", "project", "key_ref")),
                "ATTRIBUTION_MISMATCH")
        cache(row)
        integer(row["output"], 1)
        require(all(row[k] == source[k] for k in ("model", "input", "output")),
                "USAGE_MISMATCH")
        require(integer(row["debit_nusd"]) ==
                integer(row["granted_nusd"]) + integer(row["topped_up_nusd"]),
                "FUNDING_MISMATCH")
        require(row["debit_nusd"] <= estimate(row["input"], row["output"]) * 1000,
                "DEBIT_EXCEEDS_CONSERVATIVE_ESTIMATE")
        if source is receipt:
            require((row["hit"], row["miss"]) == (receipt["hit"], receipt["miss"]),
                    "CACHE_MISMATCH")
            # The interval is isolated. Only the new request affects this delta.
            for k in ("granted_nusd", "topped_up_nusd"):
                require(before["balance"][k] - after["balance"][k] == row[k],
                        "BALANCE_DELTA_UNRESOLVED")
    require(not expected, "INCOMPLETE_STATEMENT")


@contextmanager
def transaction(db, *, write):
    require(not db.in_transaction and
            all(name in ("main", "temp") for _, name, _ in db.execute("PRAGMA database_list")) and
            not db.execute("SELECT 1 FROM temp.sqlite_schema LIMIT 1").fetchone(),
            "CONNECTION_SCOPE")
    require(db.execute("PRAGMA main.synchronous").fetchone()[0] >= 2 and
            db.execute("PRAGMA main.journal_mode").fetchone() == ("delete",),
            "DURABILITY_REQUIRED")
    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        db.commit()
    except BaseException:
        if db.in_transaction:
            db.rollback()
        raise


def install_empty_lab(db):
    """Explicit one-time provisioning for a disposable, empty fixture only."""
    with transaction(db, write=True):
        require(not db.execute("SELECT 1 FROM main.sqlite_schema LIMIT 1").fetchone(),
                "NOT_EMPTY")
        db.execute(DDL)


def canonical(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    require(len(raw) <= 16_384, "OVERSIZE")
    return raw


def digest(previous, raw):
    return hashlib.sha256((previous + "|" + raw).encode("ascii")).hexdigest()


def read_chain(db):
    require(db.execute("SELECT sql FROM main.sqlite_schema LIMIT 2").fetchall() == [(DDL,)],
            "SCHEMA_CHANGED")
    rows, heads = [], [ROOT]
    for seq, raw, head in db.execute(
            "SELECT seq,payload,digest FROM main.rastro01_lab ORDER BY seq LIMIT 4"):
        require(seq == len(heads) <= 3 and type(raw) is str and len(raw) <= 16_384 and
                digest(heads[-1], raw) == head, "JOURNAL_CHANGED")
        item = json.loads(raw)
        require(canonical(item) == raw, "NON_CANONICAL")
        rows.append(item)
        heads.append(head)
    validate(rows)
    return rows, heads


def validate(rows):
    if rows:
        reserve_check(rows[0])
    if len(rows) >= 2:
        has_receipt = outcome_check(rows[1], rows[0])
        if len(rows) == 3:
            require(has_receipt, "UNCERTAIN_FROZEN")
            evidence_check(rows[2], rows[0], rows[1])


def append(db, *, seq, previous, record):
    """1 reserve once, 2 receipt OR uncertainty, 3 complete evidence for review."""
    integer(seq, 1, 3)
    raw = canonical(record)
    with transaction(db, write=True):
        rows, heads = read_chain(db)
        require(len(heads) == seq and heads[-1] == ref(previous), "STALE_OR_ALREADY_USED")
        # Validate the canonical copy before any insert, even an aborted one.
        validate(rows + [json.loads(raw)])
        head = digest(previous, raw)
        db.execute("INSERT INTO main.rastro01_lab VALUES(?,?,?)", (seq, raw, head))
        require(read_chain(db)[1] == heads + [head], "READBACK_MISMATCH")
    return head


def recover(db, *, expected_head):
    """Use a trusted external checkpoint. A local hash chain is not authentication."""
    with transaction(db, write=False):
        rows, heads = read_chain(db)
    require(rows and ref(expected_head) == heads[-1], "CHECKPOINT_MISMATCH")
    state = "RESERVED_FROZEN"
    result = dict(historical_estimate_micro=HISTORICAL_MICRO, held_micro=CAP_MICRO,
                  legacy_billing_block=True, provider_calls=0, live_authorized=False, billing_reconciled=False,
                  source_authenticated=False, retry_allowed=False)
    if len(rows) >= 2:
        if "uncertain" in rows[1]:
            state = "UNCERTAIN_FROZEN"
        else:
            state = "RECEIPT_ONLY"
            result["estimate_micro"] = estimate(rows[1]["input"], rows[1]["output"])
            result["cache_adjusted_peak_nusd"] = (6 * rows[1]["hit"] + 300 * rows[1]["miss"]
                                                  + 1200 * rows[1]["output"])
    if len(rows) == 3:
        state = "MATCHED_CONTENT_ONLY"
        for key in ("debit_nusd", "granted_nusd", "topped_up_nusd"):
            result["reported_" + key] = sum(row[key] for row in rows[2]["rows"])
    return dict(result, state=state)
