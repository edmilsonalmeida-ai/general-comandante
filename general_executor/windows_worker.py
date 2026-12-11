"""Durable General LAB worker, using the already-proven Windows L4 program.

No shell, user prompts, external tool use, or arbitrary subprocess arguments
from the request. Local operator approval is mandatory for each digest.
"""
import argparse
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from types import ModuleType

from general_executor.local_mailbox import Mailbox
from general_executor.shared_request import validate

MODEL_OPERATION = "synthetic_l4_models_v1"
L4_SHA = "06dae711aeb62d1cf50e164bf10e84f3a99619a80d1c1bfeea2d914d800d0da0"
L4_NAME = "general_supertest_l4_06dae71.py"


class WorkerBusy(Exception):
    pass


@contextmanager
def exclusive(path):
    """A process-death-released lock; never delete or truncate the lock file."""
    with open(path, "a+b", buffering=0) as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise WorkerBusy from exc
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise WorkerBusy from exc
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)


def run_models(ident, digest):
    if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
        raise RuntimeError("windows_profile_required")
    path = Path(os.environ["LOCALAPPDATA"]) / "GENERAL" / "general-eng-001" / L4_NAME
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 32_768:
        raise RuntimeError("verified_l4_unavailable")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != L4_SHA:
        raise RuntimeError("verified_l4_hash_mismatch")
    # Execute the exact verified bytes, rather than reading the file a second time.
    l4 = ModuleType("verified_general_l4")
    l4.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), l4.__dict__)
    # Unique stable checkpoint namespace in the SAME paid ledger. This leaves
    # the historical manual L4 mission untouched. A reused id cannot reset it.
    l4.MISSION = "GENERAL-ENG-001:approved-queue-l4-v1:" + ident + ":" + digest
    result = l4.main("execute")
    if (result.get("status") != "l4_cinco_etapas_executadas"
            or result.get("etapas_verificadas") != 5
            or result.get("contestacao_validada") is not True):
        raise RuntimeError("turn_needs_reconciliation")
    turns = result["turnos"]
    if len(turns) != 5 or [t.get("transport") for t in turns] != [
        "codex", "deepseek", "codex", "deepseek", "codex"
    ] or any(not re.fullmatch(r"[a-zA-Z0-9_.:\-]{1,200}", str(t.get("id", ""))) for t in turns):
        raise RuntimeError("invalid_verified_receipts")
    return {
        "result": "SYNTHETIC_L4_RECEIPTS_VERIFIED",
        "verified_stages": 5,
        "deepseek_receipts": 2,
        "digest_of_receipts": sha256(l4.dump(turns).encode()).hexdigest(),
        "mission_cost_micro_usd": result["gasto_l4_micro_usd"],
        "ledger_spent_micro_usd": result["gasto_total_general_micro_usd"],
        "operational_homologation": False,
        "independent_review": "not_performed",
    }


def model_once(box, adapter):
    # Use one lock name throughout this profile, including if the worker is
    # restarted under a different PID. The L4 itself also holds gateway_lock.
    with exclusive(box.path.with_name(box.path.name + ".worker.lock")):
        with closing(box.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = next((row for row in db.execute(
                "SELECT id,digest,request FROM lab_mailbox "
                "WHERE state IN ('APPROVED','RUNNING') "
                "ORDER BY CASE state WHEN 'RUNNING' THEN 0 ELSE 1 END, id"
            ) if json.loads(row[2]).get("operation") == MODEL_OPERATION), None)
            if row is None:
                return None
            ident, digest, raw = row
            request = json.loads(raw)
            if validate(request) != digest or request["id"] != ident:
                raise RuntimeError("stored_request_mismatch")
            db.execute("UPDATE lab_mailbox SET state='RUNNING' WHERE id=?", (ident,))
        # Do not hold a DB transaction during provider I/O. If terminated, the
        # ledger checks durable stage reservations before touching a provider.
        try:
            receipt = adapter(ident, digest)
            state = "COMPLETED"
        except Exception:
            # Some failures may have reached a provider. Never retry them
            # automatically and never include raw provider output or secrets.
            receipt = {"result": "HOST_OR_LEDGER_CHECK_REQUIRED",
                       "no_automatic_retry": True}
            state = "NEEDS_RECONCILIATION"
        receipt = dict(receipt, id=ident, request_sha256=digest, operation=MODEL_OPERATION)
        with closing(box.connect()) as db, db:
            count = db.execute(
                "UPDATE lab_mailbox SET state=?,receipt=? "
                "WHERE id=? AND digest=? AND state='RUNNING'",
                (state, json.dumps(receipt, sort_keys=True), ident, digest)
            ).rowcount
            if count != 1:
                raise RuntimeError("mailbox_receipt_not_saved")
        return receipt


def serve(box, allow_models):
    heartbeat = box.path.with_name("worker-heartbeat.json")
    print(json.dumps({"status":"worker_started", "model_operation_enabled":allow_models}), flush=True)
    while True:
        stamp = {"pid": os.getpid(), "checked_epoch": int(time.time()), "models_enabled": allow_models}
        temporary = heartbeat.with_name(heartbeat.name + "." + str(os.getpid()) + ".tmp")
        temporary.write_text(json.dumps(stamp), encoding="utf-8")
        try:
            os.replace(temporary, heartbeat)
        except PermissionError:
            # Windows readers can briefly hold an open file without delete sharing.
            pass
        result = box.step()
        if result is not None:
            print(json.dumps(result), flush=True)
        if allow_models:
            try:
                result = model_once(box, run_models)
            except WorkerBusy:
                result = None
            if result is not None:
                print(json.dumps(result), flush=True)
        time.sleep(2)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("database", type=Path)
    p.add_argument("--allow-approved-models", action="store_true")
    args = p.parse_args()
    if args.allow_approved_models and os.name != "nt":
        p.error("real model operation is restricted to the Windows profile")
    serve(Mailbox(args.database), args.allow_approved_models)


if __name__ == "__main__":
    main()
