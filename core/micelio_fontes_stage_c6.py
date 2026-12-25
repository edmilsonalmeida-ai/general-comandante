"""Incremental host-only staging of C6; preserves the pinned C2--C5 set.

No network, credentials, grants, agent enrollment, or provider calls.
"""
from hashlib import sha256
from pathlib import Path
import json
from core.micelio_fontes_stage35 import _doc, _read_host, _require, _stores

MISSION = "GENERAL-FONTES-MICELIO-20261224-C6"
DIGEST = "c320a18d3e9d264264fec14a76eb21b15820eca9ef732bc6827932acd8e2ac4c"
COUNT = 2
SIZE = 2446
REF = "sha256:" + DIGEST


def verify_c6(raw):
    _require(type(raw) is bytes and len(raw) == SIZE
             and sha256(raw).hexdigest() == DIGEST)
    row = json.loads(raw)
    _require(row["mission"] == MISSION and row["scope"] == "GENERAL_LAB_ONLY"
             and row["classification"] == "OBSERVATION_UNVERIFIED_BY_HOST"
             and row["bound"] is False and row["independent_review"] is False
             and type(row["paid_model_calls"]) is int
             and row["paid_model_calls"] == 0
             and len(row["observations"]) == COUNT)
    return {"mission_id": MISSION, "scope": "GENERAL_LAB_ONLY",
            "sha256": DIGEST, "reference": REF, "observations": COUNT,
            "content_integrity": True, "historical_identity_bound": False,
            "delivery_verified": False, "learning_verified": False,
            "independent_review": False, "provider_calls": 0}


def stage_c6(store, checkpoint, receipt_path):
    _stores(store, checkpoint)
    with Path(receipt_path).open("rb") as f:
        raw = f.read(SIZE + 1)
    verify_c6(raw)
    _require(store.put(raw) == REF and _read_host(store, REF) == raw)
    _require(checkpoint.record_verified(_doc(6), DIGEST, 1, COUNT, raw) == DIGEST)
    return recover_c6(store, checkpoint)


def recover_c6(store, checkpoint):
    _stores(store, checkpoint)
    raw = _read_host(store, REF)
    result = verify_c6(raw)
    _require(checkpoint.verify_receipt(_doc(6), DIGEST, 1, COUNT, raw))
    return dict(result, host_recovery_verified=True)
