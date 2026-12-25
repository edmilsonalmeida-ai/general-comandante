"""Incremental host-only staging of C8; preserves the pinned C2--C7 set.

No network, credentials, grants, agent enrollment, or provider calls.
"""
from hashlib import sha256
from pathlib import Path
import json
from core.micelio_fontes_stage35 import _read_host, _require, _stores

MISSION = "GENERAL-FONTES-MICELIO-20261225-C8"
DIGEST = "09d2de209ef1ae00d00f0a67d8802f6eaf0a805ed236ff1c6823e578fd2f3b92"
COUNT = 3
SIZE = 8531
REF = "sha256:" + DIGEST


def verify_c8(raw):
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


def stage_c8(store, checkpoint, receipt_path):
    _stores(store, checkpoint)
    with Path(receipt_path).open("rb") as f:
        raw = f.read(SIZE + 1)
    verify_c8(raw)
    _require(store.put(raw) == REF and _read_host(store, REF) == raw)
    _require(checkpoint.record_verified("micelio-fontes-public-observations-20261225-c8", DIGEST, 1, COUNT, raw) == DIGEST)
    return recover_c8(store, checkpoint)


def recover_c8(store, checkpoint):
    _stores(store, checkpoint)
    raw = _read_host(store, REF)
    result = verify_c8(raw)
    _require(checkpoint.verify_receipt("micelio-fontes-public-observations-20261225-c8", DIGEST, 1, COUNT, raw))
    return dict(result, host_recovery_verified=True)
