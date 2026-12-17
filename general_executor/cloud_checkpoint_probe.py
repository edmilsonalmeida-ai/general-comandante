"""Synthetic continuity gate. Uses the real mailbox and never calls providers."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time

from general_executor.lab_transport import canonical, make_server, sign
from general_executor.local_mailbox import Mailbox
from general_executor.shared_request import validate


REQUEST = {
    "id": "GENERAL-LOCAL-L4-901", "operation": "synthetic_roundtrip",
    "origin": "general", "scope": "LAB",
}
IDENT = REQUEST["id"]
DIGEST = validate(REQUEST)
SCHEMA = "general-cloud-checkpoint-v1"


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


@contextmanager
def endpoint(box):
    key = secrets.token_bytes(32)
    with make_server(box, key) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            def rpc(action, payload, *, authorized=True):
                envelope = {"version": 1, "action": action,
                            "expires": int(time.time()) + 15, "payload": payload}
                sig = sign(key if authorized else b"\x00" * 32, envelope)
                conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=4)
                try:
                    conn.request("POST", "/v1/mission", body=canonical(envelope),
                                 headers={"X-General-Signature": sig})
                    response = conn.getresponse()
                    return response.status, json.loads(response.read(4096))
                finally:
                    conn.close()
            yield rpc
        finally:
            server.shutdown()
            thread.join(timeout=5)


def once(box):
    return json.loads(subprocess.check_output(
        [sys.executable, "-B", "-m", "general_executor.local_mailbox",
         str(box.path), "once"], timeout=10
    ))


def file_digest(path):
    return sha256(path.read_bytes()).hexdigest()


def prepare(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    box = Mailbox(path / "mailbox.sqlite3")
    with endpoint(box) as rpc:
        require(rpc("submit", REQUEST, authorized=False)[0] == 403, "authentication_not_required")
        require(box.status(IDENT) is None, "unauthorized_request_persisted")
        require(rpc("submit", REQUEST) == (200, {"state": "PENDING_APPROVAL",
                                                  "request_sha256": DIGEST}),
                "request_not_queued")
        require(rpc("approve", {"id": IDENT, "digest": DIGEST})[0] == 400,
                "remote_approval_unexpectedly_allowed")
        require(once(box) is None, "ran_without_local_approval")
    try:
        box.approve(IDENT, "0" * 64)
    except ValueError:
        pass
    else:
        raise RuntimeError("wrong_digest_approved")
    box.approve(IDENT, DIGEST)
    require(box.status(IDENT) == {"state": "APPROVED", "request_sha256": DIGEST,
                                  "receipt": None}, "approval_missing")
    manifest = {
        "schema": SCHEMA, "run": os.environ.get("GITHUB_RUN_ID", "local-fixture"),
        "job": os.environ.get("GITHUB_JOB", "local-prepare"),
        "request_sha256": DIGEST, "database_sha256": file_digest(box.path),
        "state": "APPROVED",
    }
    (path / "manifest.json").write_bytes(canonical(manifest))
    return {"event": "checkpoint_written", "state": "APPROVED", "request_sha256": DIGEST,
            "unauthenticated_rejected": True, "remote_approval_denied": True,
            "wrong_digest_denied": True, "provider_calls": 0}


def resume(path):
    db = path / "mailbox.sqlite3"
    meta = path / "manifest.json"
    require(not db.is_symlink() and db.is_file() and db.stat().st_size <= 65536,
            "invalid_database_file")
    require(not meta.is_symlink() and meta.is_file() and meta.stat().st_size <= 2048,
            "invalid_manifest_file")
    manifest = json.loads(meta.read_bytes())
    now_job = os.environ.get("GITHUB_JOB", "local-resume")
    require(manifest == {
        "schema": SCHEMA, "run": os.environ.get("GITHUB_RUN_ID", "local-fixture"),
        "job": manifest.get("job"), "request_sha256": DIGEST,
        "database_sha256": file_digest(db), "state": "APPROVED"
    } and manifest["job"] != now_job, "checkpoint_mismatch_or_same_job")
    box = Mailbox(db)
    require(box.status(IDENT) == {"state": "APPROVED", "request_sha256": DIGEST,
                                  "receipt": None}, "approval_not_recovered")
    receipt = once(box)
    require(receipt == {
        "id": IDENT, "request_sha256": DIGEST, "operation": "synthetic_roundtrip",
        "result": "LOCAL_DIAGNOSTIC_OK", "provider_calls": 0, "agent_homologation": False
    }, "receipt_mismatch")
    with endpoint(box) as rpc:
        require(rpc("submit", REQUEST) == (200, {"state": "COMPLETED",
                                                  "request_sha256": DIGEST}), "duplicate_enqueued")
        require(rpc("status", IDENT) == (200, {"status": {"state": "COMPLETED",
                 "request_sha256": DIGEST, "receipt": receipt}}), "readback_failed")
    require(once(box) is None, "duplicate_executed")
    return {
        "event": "checkpoint_recovered", "state": "COMPLETED", "request_sha256": DIGEST,
        "receipt_sha256": sha256(canonical(receipt)).hexdigest(),
        "source_job": manifest["job"], "resume_job": now_job,
        "providers_called": 0, "redispatch_count": 0, "fixture_only": True,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "resume"))
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    fn = {"prepare": prepare, "resume": resume}[args.action]
    print(json.dumps(fn(args.directory.resolve()), sort_keys=True), flush=True)
