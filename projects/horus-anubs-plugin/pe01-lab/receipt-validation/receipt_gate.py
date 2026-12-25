"""HÓRUS #91: inactive LAB metadata receipt verifier; no network or clinical analysis."""
from __future__ import annotations
import argparse
from datetime import datetime
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 12_288
MAX_BATCH = 128
VERSION = "HORUS_RECEIPT_METADATA_V1"
BASE_FIELDS = {"schema", "receipt_id", "observed_at", "tool", "source", "identifier",
               "classification", "limits", "source_response_sha256", "scope",
               "operational_go", "personal_data", "genomic_data", "clinical_claims",
               "synthetic_input", "paid_calls"}
# Exact tool/source/classification combinations only. No arbitrary URLs or free text.
POLICIES = {
    "horus_evidence": (
        "NCBI_PUBMED", "PUBLIC_BIBLIOGRAPHIC_METADATA",
        ("NO_FULL_TEXT_VERIFICATION", "NO_CLINICAL_INTERPRETATION"), False),
    "horus_trials": (
        "CLINICALTRIALS_GOV", "PUBLIC_TRIAL_REGISTRY_METADATA",
        ("NO_ELIGIBILITY_DETERMINATION", "NO_CLINICAL_INTERPRETATION"), False),
    "horus_host": (
        "NCBI_REFSNP", "PUBLIC_REFERENCE_METADATA_SYNTHETIC_QUERY",
        ("SYNTHETIC_IDENTIFIER_ONLY", "NO_GENOMIC_INTERPRETATION"), True),
    "horus_timeline": (
        "LOCAL_SYNTHETIC_FIXTURE", "SYNTHETIC_TIMELINE_STATUS",
        ("NO_PERSONAL_EVENTS", "NO_STORAGE_ATTESTATION"), True),
    "horus_ngs_status": (
        "LOCAL_SYNTHETIC_FIXTURE", "SYNTHETIC_NGS_CAPABILITY_STATUS",
        ("NO_REAL_FILES", "NO_NGS_CONNECTION"), True),
}
RX_ID = re.compile(r"[a-f0-9]{32}\Z", re.ASCII)
RX_SHA = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)
RX_PMID = re.compile(r"PMID:[1-9][0-9]{0,9}\Z", re.ASCII)
RX_DOI = re.compile(r"DOI:10\.[0-9]{4,9}/[A-Za-z0-9._;()+:/-]{1,160}\Z", re.ASCII)
RX_NCT = re.compile(r"NCT[0-9]{8}\Z", re.ASCII)
RX_RS = re.compile(r"rs[1-9][0-9]{0,14}\Z", re.ASCII)
RX_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z", re.ASCII)

class Denied(ValueError):
    pass

def require(ok, code):
    if not ok:
        raise Denied(code)

def matching(rx, val):
    return type(val) is str and rx.fullmatch(val) is not None

def safe_pairs(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "DUPLICATE_FIELD")
        result[k] = v
    return result

def decode(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "SIZE")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=safe_pairs,
                          parse_constant=lambda _: require(False, "NUMBER"))
    except Denied:
        raise
    except (UnicodeError, ValueError, RecursionError):
        raise Denied("JSON") from None

def identifier_allowed(tool, value):
    if tool == "horus_evidence":
        return matching(RX_PMID, value) or matching(RX_DOI, value)
    if tool == "horus_trials":
        return matching(RX_NCT, value)
    if tool == "horus_host":
        return matching(RX_RS, value)
    if tool == "horus_timeline":
        return value == "SYNTHETIC_TIMELINE_NORMALIZED"
    if tool == "horus_ngs_status":
        return value == "SCAFFOLDED_NOT_CONNECTED"
    return False

def validate(raw, expected_sha):
    """Expected SHA is a separately trusted pin, not a field from the receipt."""
    require(matching(RX_SHA, expected_sha), "PIN")
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "SIZE")
    actual = hashlib.sha256(raw).hexdigest()
    require(hmac.compare_digest(actual, expected_sha), "PIN_MISMATCH")
    doc = decode(raw)
    require(type(doc) is dict and set(doc) == BASE_FIELDS, "SCHEMA")
    require(doc["schema"] == VERSION and doc["scope"] == "LAB_ONLY", "SCOPE")
    require(all(doc[k] is False for k in ("operational_go", "personal_data", "genomic_data", "clinical_claims"))
            and type(doc["paid_calls"]) is int and doc["paid_calls"] == 0, "DENIED_SCOPE")
    require(matching(RX_ID, doc["receipt_id"]) and matching(RX_SHA, doc["source_response_sha256"]), "IDENTITY")
    require(matching(RX_TIME, doc["observed_at"]), "TIME")
    try:
        datetime.strptime(doc["observed_at"], "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise Denied("TIME") from None
    tool = doc["tool"]
    require(type(tool) is str and tool in POLICIES, "TOOL")
    source, klass, limits, synth = POLICIES[tool]
    require(doc["source"] == source and doc["classification"] == klass and
            type(doc["limits"]) is list and doc["limits"] == list(limits) and
            doc["synthetic_input"] is synth, "POLICY")
    require(type(doc["identifier"]) is str and identifier_allowed(tool, doc["identifier"]), "IDENTIFIER")
    # Canonical semantic replay discriminator; receipt IDs and bytes also fenced.
    ident = doc["identifier"].lower() if doc["identifier"].startswith("DOI:") else doc["identifier"]
    key = (tool, source, ident, doc["observed_at"])
    return doc, actual, key

class ReceiptSession:
    """In-process replay fence only, no durable ledger or inter-host claims."""
    def __init__(self):
        self.ids = set()
        self.pins = set()
        self.keys = set()

    def verify_batch(self, pairs):
        require(type(pairs) is list and 1 <= len(pairs) <= MAX_BATCH, "BATCH")
        ids, pins, keys = set(self.ids), set(self.pins), set(self.keys)
        out = []
        for raw, expected in pairs:
            doc, actual, key = validate(raw, expected)
            require(doc["receipt_id"] not in ids and actual not in pins and key not in keys, "REPLAY")
            ids.add(doc["receipt_id"]); pins.add(actual); keys.add(key)
            out.append({"receipt_id": doc["receipt_id"], "tool": doc["tool"],
                        "receipt_sha256": actual, "classification": doc["classification"]})
        self.ids, self.pins, self.keys = ids, pins, keys
        return {"status": "METADATA_CONTRACT_VALID", "scope": "LAB_ONLY",
                "operational_go": False, "clinical_interpretation": False,
                "source_authenticated": False, "source_response_verified": False,
                "full_text_verified": False, "replay_scope": "THIS_PROCESS_ONLY",
                "provider_calls": 0, "receipts": out}

def read_regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as fh:
        info = os.fstat(fh.fileno())
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_BYTES, "FILE")
        raw = fh.read(MAX_BYTES + 1)
        require(0 < len(raw) <= MAX_BYTES, "SIZE")
        return raw

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", nargs=2, metavar=("PATH", "EXTERNAL_SHA256"),
                        action="append", required=True)
    args = parser.parse_args(argv)
    try:
        require(len(args.receipt) <= MAX_BATCH, "BATCH")
        pairs = [(read_regular(path), pin) for path, pin in args.receipt]
        report = ReceiptSession().verify_batch(pairs)
    except Denied as e:
        print(json.dumps({"status": "DENIED", "reason": str(e)}), file=sys.stderr)
        return 2
    except (OSError, TypeError, ValueError, RecursionError):
        print('{"status":"DENIED","reason":"UNAVAILABLE_OR_INVALID"}', file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
