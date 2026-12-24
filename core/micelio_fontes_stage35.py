"""Host-only recovery of pinned C2--C5 public observations. GENERAL LAB.

This is not an enrollment mechanism or agent-access API. Only a trusted host
with private stores may call it. It never grants access, sends messages,
promotes a learning stage, calls a provider, or rewrites evidence. Incomplete
staging after interruption is recoverable by safe reexecution.
"""
from contextlib import closing
from pathlib import Path
import os
from core.b1_checkpoint import Checkpoint
from core.colony_private_content35 import PrivateContentStore
from core.micelio_fontes_receipt_verify import PINS, PREFIX, verify_receipt

MAX_RECEIPT_BYTES = 65536
def _require(condition):
    if not condition:
        raise ValueError("Pinned LAB recovery refused")

def _stores(store, checkpoint):
    if type(store) is not PrivateContentStore or type(checkpoint) is not Checkpoint:
        raise TypeError("Trusted host stores required")
    _require(Path(store.path).resolve() != Path(checkpoint.path).resolve()
             and not os.path.samefile(store.path, checkpoint.path))

def _doc(cycle):
    return "micelio-fontes-public-observations-20261224-c" + str(cycle)

def _read_host(store, ref):
    # Do not use resolve_batch/grants: this is host-side verification only.
    with closing(store._connect()) as db:
        row = db.execute(
            "SELECT length(value),value FROM content35 WHERE ref=? AND length(value)>0 AND length(value)<=?",
            (ref, MAX_RECEIPT_BYTES),
        ).fetchone()
    _require(row is not None and type(row[1]) is bytes and row[0] == len(row[1]))
    return row[1]

def stage_all(store, checkpoint, pinned_source_dir):
    """Validate entire immutable candidate before modifying stores; resume idempotently."""
    _stores(store, checkpoint)
    root = Path(pinned_source_dir)
    staged = {}
    for cycle in sorted(PINS):
        path = root / (PREFIX + str(cycle) + ".json")
        with path.open("rb") as f:
            raw = f.read(MAX_RECEIPT_BYTES + 1)
        verify_receipt(cycle, raw)
        staged[cycle] = raw
    for cycle, raw in staged.items():
        digest, count = PINS[cycle]
        ref = "sha256:" + digest
        _require(store.put(raw) == ref and _read_host(store, ref) == raw)
        _require(checkpoint.record_verified(_doc(cycle),digest,1,count,raw) == digest)
    return recover_all(store, checkpoint)

def recover_all(store, checkpoint):
    """Recover solely from reopened private stores; no source files or raw supplied."""
    _stores(store, checkpoint)
    verified = []
    for cycle, (digest,count) in sorted(PINS.items()):
        ref = "sha256:" + digest
        raw = _read_host(store, ref)
        result = verify_receipt(cycle, raw)
        _require(checkpoint.verify_receipt(_doc(cycle),digest,1,count,raw))
        verified.append(dict(result,reference=ref))
    # All or no return; reports content readiness, not agent authorization.
    return {"scope":"GENERAL_LAB_ONLY","receipts":verified,"observation_count":sum(x["observations"] for x in verified),"host_recovery_verified":True,"historical_identity_bound":False,"delivery_verified":False,"learning_verified":False,"provider_calls":0}

