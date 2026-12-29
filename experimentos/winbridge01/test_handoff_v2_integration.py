"""Integrated P2 V2 handoff fixture and full independent-review counter-proofs.

Runs strictly offline against a local disposable Unix-socket PostgreSQL instance
with synthetic Ed25519 keys. NOT Windows/cloud host authentication proof
(host_authenticated remains false until the real Windows<->cloud run).
"""
import copy
import json
import os
from pathlib import Path
from secrets import token_hex
import selectors
import subprocess
import sys
import tempfile
import time
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import general26_handoff_lab as h
from contract import request
from handoff_binding_v2 import (
    build_handoff_evidence,
    checkpoint_job,
    verify_ack,
    verify_handoff_evidence,
)
from fixture_pins_v2 import fixture_pin
from lease_v2_candidate import (
    LeaseAuthority,
    _owner_only,
    readback_handoff_v2,
    verify_proof,
)
from receipt_context_v2 import sign_receipt, verify, digest
import test_broker35_native as native

ROOT = Path(__file__).resolve().parents[2]
CTX = dict(run="123", attempt="1", commit="a" * 40, task=h.TASK)
WIN = h.sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ")
BOOT = h.sha(b"distinct-fixture-boot")
PROD_HOST, PROD_WORKER = "fixture-win", "lab-fixture-win"
REC_HOST, REC_WORKER = "fixture-cloud", "lab-fixture-cloud"

CHILD = r"""
import json,sys,time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import general26_handoff_lab as h
p=Path(sys.argv[1]);ctx=json.loads(sys.argv[2]);key=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sys.argv[4]))
pub=key.public_key().public_bytes_raw()
raw=h.canon(dict(h.checkpoint(ctx,sys.argv[3]),key=h.sha(pub)))
h.put(p/"checkpoint.pub",pub);h.put(p/"checkpoint.json",raw);h.put(p/"checkpoint.sig",key.sign(raw))
obj,stamp=h.verify(p,"checkpoint")
print(json.dumps([stamp,pub.hex()]),flush=True)
while True:time.sleep(1)
"""


def emit_with_pin(folder, stem, obj, key):
    pub = key.public_key().public_bytes_raw()
    raw = h.canon(dict(obj, key=h.sha(pub)))
    h.put(folder / (stem + ".pub"), pub)
    h.put(folder / (stem + ".json"), raw)
    h.put(folder / (stem + ".sig"), key.sign(raw))


def make_handoff_artifacts(tmp_dir, ctx_handoff, producer_key, recovery_key, *, boot=BOOT):
    folder = Path(tmp_dir) / "checkpoint"
    out = Path(tmp_dir) / "ack"
    folder.mkdir()
    out.mkdir()
    emit_with_pin(folder, "checkpoint", h.checkpoint(ctx_handoff, WIN), producer_key)
    _, stamp = h.verify(folder, "checkpoint")
    ack_obj = dict(
        ctx_handoff,
        role="recovery",
        boot=boot,
        producer_boot=WIN,
        checkpoint_sha256=stamp,
        result_sha256=h.sha(h.canon(h.PAYLOAD)),
        effects=1,
        provider_calls=0,
    )
    emit_with_pin(out, "ack", ack_obj, recovery_key)
    return folder, out, stamp


@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"), "disposable PostgreSQL required")
class Integration(native.PostgreSQLTests):
    def check_channel(self, admin, connect):
        import psycopg
        admin.execute((native.ROOT / "sql/general_lab_queue.sql").read_text())
        admin.execute(Path(__file__).with_name("receipt_v2_candidate.sql").read_text())
        producer_key = Ed25519PrivateKey.generate()
        producer = producer_key.public_key().public_bytes_raw()
        key = Ed25519PrivateKey.generate()
        pin = key.public_key().public_bytes_raw()
        scope = dict(epoch="fixture-cross", seal=token_hex(32), instance=token_hex(32), generation=1)
        auth = LeaseAuthority(
            **scope,
            host_pins={(PROD_HOST, PROD_WORKER): producer, (REC_HOST, REC_WORKER): pin},
        )
        with tempfile.TemporaryDirectory(prefix="handoff-v2-fixture-") as tmp:
            folder = Path(tmp) / "checkpoint"
            folder.mkdir()
            out = Path(tmp) / "ack"
            out.mkdir()
            with subprocess.Popen(
                [sys.executable, "-B", "-c", CHILD, str(folder), json.dumps(CTX), WIN,
                 producer_key.private_bytes_raw().hex()],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            ) as child:
                try:
                    with selectors.DefaultSelector() as sel:
                        sel.register(child.stdout, selectors.EVENT_READ)
                        self.assertTrue(sel.select(10))
                    stamp, producer_hex = json.loads(child.stdout.readline())
                    self.assertEqual(bytes.fromhex(producer_hex), producer)
                    job = checkpoint_job(folder, CTX, stamp, producer)
                    self.assertEqual(job["id"], "g26-handoff-" + stamp)
                    with self.assertRaises(PermissionError):
                        checkpoint_job(folder, CTX, stamp, bytes([1]) * 32)
                    with self.assertRaises(PermissionError):
                        checkpoint_job(folder, CTX, "0" * 64, producer)
                    self.assertEqual(
                        admin.execute(
                            "SELECT general_lab_queue.submit(%s,%s,%s)",
                            (job["id"], job["request_digest"], job["operation"]),
                        ).fetchone(),
                        ("queued",),
                    )
                    claim = admin.execute(
                        "SELECT * FROM general_lab_queue.claim(%s,3)", (PROD_WORKER,)
                    ).fetchone()
                    self.assertEqual(claim[:4], (job["id"], job["request_digest"], job["operation"], 1))
                    self.assertIsNone(
                        admin.execute("SELECT * FROM general_lab_queue.claim(%s,60)", (REC_WORKER,)).fetchone()
                    )
                    self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(), (0,))
                    self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (0,))
                    self.assertIsNone(child.poll())
                    child.kill()
                    self.assertEqual(child.wait(timeout=5), -9)
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait(timeout=5)

            # Actual lease expiration, no clock mutation. Stale fence 1 must fail.
            deadline = time.monotonic() + 10
            while True:
                claim = admin.execute(
                    "SELECT * FROM general_lab_queue.claim(%s,60)", (REC_WORKER,)
                ).fetchone()
                if claim:
                    break
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.1)
            self.assertEqual(claim[:4], (job["id"], job["request_digest"], job["operation"], 2))
            self.assertEqual(
                admin.execute(
                    "SELECT general_lab_queue.mark_dispatched(%s,%s,1)", (job["id"], PROD_WORKER)
                ).fetchone(),
                (False,),
            )

            with self.assertRaisesRegex(PermissionError, "PIN_OR_EPOCH_DENIED"):
                auth.reserve_and_mark(admin, job, host=REC_HOST, worker=REC_WORKER, fence=2, prove=key.sign)
            fixture_pin(admin, PROD_HOST, PROD_WORKER, producer, **scope)
            fixture_pin(admin, REC_HOST, REC_WORKER, pin, **scope)
            with self.assertRaisesRegex(PermissionError, "PROOF_DENIED"):
                auth.reserve_and_mark(
                    admin, job, host=REC_HOST, worker=REC_WORKER, fence=2,
                    prove=Ed25519PrivateKey.generate().sign,
                )
            ctx = auth.reserve_and_mark(admin, job, host=REC_HOST, worker=REC_WORKER, fence=2, prove=key.sign)

            obj = dict(
                CTX, role="recovery", boot=BOOT, producer_boot=WIN,
                checkpoint_sha256=stamp, result_sha256=h.sha(h.canon(h.PAYLOAD)),
                effects=1, provider_calls=0,
            )
            emit_with_pin(out, "ack", obj, key)
            ack = verify_ack(folder, out, CTX, stamp, producer, pin, job)
            env = sign_receipt(key, job, ctx)
            evidence = build_handoff_evidence(
                folder, out, CTX, job=job, context=ctx, envelope=env,
                producer_public=producer, recovery_key=key,
            )

            # Generic completion MUST be blocked for g26-handoff-* jobs.
            with self.assertRaisesRegex(PermissionError, "HANDOFF_COMPLETION_REQUIRED"):
                auth.complete(admin, job, env)

            # Atomic typed handoff completion: receipt_v2 + handoff_evidence_v2 + queue.complete.
            self.assertEqual(
                auth.complete_handoff(
                    admin, job, env, evidence,
                    producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                ),
                "V2_HANDOFF_COMMITTED",
            )
            # Replay / duplicate completion denied.
            with self.assertRaises(PermissionError):
                auth.complete_handoff(
                    admin, job, env, evidence,
                    producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                )
            self.assertIsNone(
                admin.execute("SELECT * FROM general_lab_queue.claim(%s,60)", (REC_WORKER,)).fetchone()
            )

            # Independent READ ONLY confirmation readback of both proofs.
            with psycopg.connect(
                host=admin.info.host, port=admin.info.port, dbname="general_lab",
                user="postgres", connect_timeout=5,
            ) as reader:
                rb = readback_handoff_v2(
                    reader, job,
                    producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    producer_public=producer, recovery_public=pin,
                    expected_context=ctx,
                )
                self.assertEqual(rb["state"], "complete")
                self.assertEqual(rb["fence"], 2)
                self.assertEqual(rb["receipt_digest"], digest(env))
                self.assertEqual(rb["ack_sha256"], ack)
                self.assertEqual(rb["checkpoint_sha256"], stamp)
                self.assertEqual(rb["receipt_status"], "V2_CONTEXT_SIGNATURE_MATCH_ONLY")
                self.assertEqual(rb["evidence_status"], "V2_HANDOFF_EVIDENCE_SIGNATURE_MATCH_ONLY")
                self.assertEqual(reader.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(), (1,))
                self.assertEqual(reader.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (1,))

            print(
                "CONVERGENCIA_P2_V2_FIXTURE_PASS child_killed=true real_pg=true fence=2 "
                "receipts=1 replay_denied=true host_authenticated=false "
                "ack_not_db_committed=false provider_calls=0"
            )


@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"), "disposable PostgreSQL required")
class HandoffV2Counterproofs(unittest.TestCase):
    """Offline counter-proofs required by independent reviews #169 8175331727 & 8175570343."""

    def _with_disposable_pg(self, callback):
        import psycopg
        bins = Path(os.environ["GENERAL35_TEST_PG_BIN"]).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="p2-v2-counterproof-") as tmp:
            base = Path(tmp)
            data = base / "db"

            def pg(tool, *args):
                subprocess.run(
                    [str(bins / tool), *map(str, args)],
                    check=True, timeout=35, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )

            def start():
                pg("pg_ctl", "-D", data, "-l", base / "pg.log", "-o",
                   f"-k {base} -c listen_addresses='' -c unix_socket_permissions=0700",
                   "-w", "start")

            def stop():
                pg("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")

            def connect(user="postgres", database="general_lab", autocommit=True):
                return psycopg.connect(
                    host=str(base), port=5432, user=user, dbname=database,
                    autocommit=autocommit, connect_timeout=5,
                )

            pg("initdb", "-D", data, "-U", "postgres", "--auth-local=trust",
               "--auth-host=reject", "--no-locale", "-E", "UTF8")
            start()
            try:
                with connect(database="postgres") as conn:
                    conn.execute("CREATE DATABASE general_lab")
                with connect() as admin:
                    admin.execute((ROOT / "sql/general_lab_queue.sql").read_text())
                    admin.execute(Path(__file__).with_name("receipt_v2_candidate.sql").read_text())
                callback(base, connect, start, stop)
            finally:
                subprocess.run(
                    [str(bins / "pg_ctl"), "-D", str(data), "-m", "immediate", "-w", "stop"],
                    timeout=35, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )

    def _setup_dispatched_handoff(self, admin, tmp_dir, *, run_id="123", commit="a" * 40,
                                  epoch="cp-epoch", producer_key=None, recovery_key=None,
                                  scope=None, pin_producer=True, pin_recovery=True,
                                  boot=BOOT):
        producer_key = producer_key or Ed25519PrivateKey.generate()
        recovery_key = recovery_key or Ed25519PrivateKey.generate()
        prod_pub = producer_key.public_key().public_bytes_raw()
        rec_pub = recovery_key.public_key().public_bytes_raw()
        hctx = dict(run=run_id, attempt="1", commit=commit, task=h.TASK)
        folder, out, stamp = make_handoff_artifacts(tmp_dir, hctx, producer_key, recovery_key, boot=boot)
        job = checkpoint_job(folder, hctx, stamp, prod_pub)
        scope = scope or dict(epoch=epoch, seal=token_hex(32), instance=token_hex(32), generation=1)
        pins = {(PROD_HOST, PROD_WORKER): prod_pub, (REC_HOST, REC_WORKER): rec_pub}
        auth = LeaseAuthority(**scope, host_pins=pins)
        if pin_producer:
            fixture_pin(admin, PROD_HOST, PROD_WORKER, prod_pub, **scope)
        if pin_recovery:
            fixture_pin(admin, REC_HOST, REC_WORKER, rec_pub, **scope)
        admin.execute(
            "SELECT general_lab_queue.submit(%s,%s,%s)",
            (job["id"], job["request_digest"], job["operation"]),
        )
        claim = admin.execute("SELECT * FROM general_lab_queue.claim(%s,60)", (REC_WORKER,)).fetchone()
        fence = claim[3]
        ctx = auth.reserve_and_mark(
            admin, job, host=REC_HOST, worker=REC_WORKER, fence=fence, prove=recovery_key.sign
        )
        env = sign_receipt(recovery_key, job, ctx)
        evidence = build_handoff_evidence(
            folder, out, hctx, job=job, context=ctx, envelope=env,
            producer_public=prod_pub, recovery_key=recovery_key,
        )
        return dict(
            auth=auth, scope=scope, job=job, ctx=ctx, env=env, evidence=evidence,
            hctx=hctx, folder=folder, out=out, stamp=stamp,
            producer_key=producer_key, recovery_key=recovery_key,
            prod_pub=prod_pub, rec_pub=rec_pub,
        )

    def test_bypass_generic_complete_and_non_handoff_complete_handoff_denied(self):
        def run(base, connect, start, stop):
            with connect() as admin, tempfile.TemporaryDirectory() as tmp:
                s = self._setup_dispatched_handoff(admin, tmp)
                with self.assertRaisesRegex(PermissionError, "HANDOFF_COMPLETION_REQUIRED"):
                    s["auth"].complete(admin, s["job"], s["env"])
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(), (0,))
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (0,))
                self.assertEqual(
                    admin.execute("SELECT state FROM general_lab_queue.job WHERE id=%s", (s["job"]["id"],)).fetchone(),
                    ("dispatched",),
                )
                # Non-handoff job must be rejected by complete_handoff
                non_handoff = request("g26-generic-only", "independent_canary")
                with self.assertRaisesRegex(PermissionError, "HANDOFF_JOB_REQUIRED"):
                    s["auth"].complete_handoff(
                        admin, non_handoff, s["env"], s["evidence"],
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    )
        self._with_disposable_pg(run)

    def test_missing_and_swapped_ack_denied(self):
        def run(base, connect, start, stop):
            with connect() as admin, tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
                s = self._setup_dispatched_handoff(admin, tmp1)
                # Missing ACK
                for bad_ev in (None, {}, {k: v for k, v in s["evidence"].items() if k != "ack"}):
                    with self.assertRaises(PermissionError):
                        s["auth"].complete_handoff(
                            admin, s["job"], s["env"], bad_ev,
                            producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                        )
                # Swapped ACK from a different checkpoint/run
                other_hctx = dict(run="999", attempt="1", commit="b" * 40, task=h.TASK)
                _, other_out, _ = make_handoff_artifacts(tmp2, other_hctx, s["producer_key"], s["recovery_key"])
                swapped = copy.deepcopy(s["evidence"])
                swapped["ack"] = {
                    "raw": (other_out / "ack.json").read_bytes().decode("ascii"),
                    "signature": (other_out / "ack.sig").read_bytes().hex(),
                }
                with self.assertRaises(PermissionError):
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], swapped,
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    )
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(), (0,))
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (0,))
        self._with_disposable_pg(run)

    def test_swapped_and_reused_pin_denied(self):
        def run(base, connect, start, stop):
            with connect() as admin, tempfile.TemporaryDirectory() as tmp:
                s = self._setup_dispatched_handoff(admin, tmp)
                # Reused pin: passing recovery host/worker as producer
                with self.assertRaisesRegex(PermissionError, "DISTINCT_PRODUCER_REQUIRED"):
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], s["evidence"],
                        producer_host=REC_HOST, producer_worker=REC_WORKER,
                    )
                # Direct unit check: same key for producer and recovery denied
                with self.assertRaises(PermissionError):
                    verify_handoff_evidence(s["job"], s["ctx"], s["env"], s["evidence"], s["rec_pub"], s["rec_pub"])
                # Swapped pins (recovery as producer, producer as recovery)
                with self.assertRaises(PermissionError):
                    verify_handoff_evidence(s["job"], s["ctx"], s["env"], s["evidence"], s["rec_pub"], s["prod_pub"])
                # Unpinned / third-party producer pin
                third = Ed25519PrivateKey.generate()
                fixture_pin(admin, "fixture-third", "lab-fixture-third",
                            third.public_key().public_bytes_raw(), **s["scope"])
                auth_with_third = LeaseAuthority(
                    **s["scope"],
                    host_pins={
                        (PROD_HOST, PROD_WORKER): s["prod_pub"],
                        (REC_HOST, REC_WORKER): s["rec_pub"],
                        ("fixture-third", "lab-fixture-third"): third.public_key().public_bytes_raw(),
                    },
                )
                with self.assertRaises(PermissionError):
                    auth_with_third.complete_handoff(
                        admin, s["job"], s["env"], s["evidence"],
                        producer_host="fixture-third", producer_worker="lab-fixture-third",
                    )
        self._with_disposable_pg(run)

    def test_tampered_checkpoint_run_commit_denied(self):
        def run(base, connect, start, stop):
            with connect() as admin, tempfile.TemporaryDirectory() as tmp:
                s = self._setup_dispatched_handoff(admin, tmp)
                # Tampered run in handoff_context
                bad_run = copy.deepcopy(s["evidence"])
                bad_run["handoff_context"]["run"] = "999999"
                with self.assertRaises(PermissionError):
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], bad_run,
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    )
                # Tampered commit in handoff_context
                bad_commit = copy.deepcopy(s["evidence"])
                bad_commit["handoff_context"]["commit"] = "b" * 40
                with self.assertRaises(PermissionError):
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], bad_commit,
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    )
                # Tampered checkpoint raw bytes (even re-signed by producer -> digest != job id)
                bad_cp = copy.deepcopy(s["evidence"])
                cp_obj = json.loads(bad_cp["checkpoint"]["raw"])
                cp_obj["run"] = "456"
                new_raw = h.canon(cp_obj)
                bad_cp["checkpoint"]["raw"] = new_raw.decode("ascii")
                bad_cp["checkpoint"]["signature"] = s["producer_key"].sign(new_raw).hex()
                with self.assertRaises(PermissionError):
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], bad_cp,
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    )
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (0,))
        self._with_disposable_pg(run)

    def test_stale_fence_epoch_nonce_denied(self):
        def run(base, connect, start, stop):
            with connect() as admin, tempfile.TemporaryDirectory() as tmp:
                s = self._setup_dispatched_handoff(admin, tmp)
                # Stale epoch in evidence frame (even re-signed by recovery key)
                for field, stale_val in (
                    ("fence", 99),
                    ("epoch", "stale-epoch"),
                    ("lease_nonce", token_hex(32)),
                    ("queue_instance", token_hex(32)),
                ):
                    with self.subTest(field=field):
                        bad = copy.deepcopy(s["evidence"])
                        bad["frame"]["context"][field] = stale_val
                        bad["signature"] = s["recovery_key"].sign(h.canon(bad["frame"])).hex()
                        with self.assertRaises(PermissionError):
                            s["auth"].complete_handoff(
                                admin, s["job"], s["env"], bad,
                                producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                            )
                # Pre-effect lease expiry (fence 1 -> fence 2): stale fence 1 receipt/evidence must fail on fence 2
                hctx2 = dict(run="124", attempt="1", commit="c" * 40, task=h.TASK)
                with tempfile.TemporaryDirectory() as tmp2:
                    f2, o2, st2 = make_handoff_artifacts(tmp2, hctx2, s["producer_key"], s["recovery_key"])
                    job2 = checkpoint_job(f2, hctx2, st2, s["prod_pub"])
                    admin.execute(
                        "SELECT general_lab_queue.submit(%s,%s,%s)",
                        (job2["id"], job2["request_digest"], job2["operation"]),
                    )
                    c1 = admin.execute("SELECT * FROM general_lab_queue.claim(%s,60)", (PROD_WORKER,)).fetchone()
                    self.assertEqual(c1[3], 1)
                    admin.execute(
                        "UPDATE general_lab_queue.job SET lease_until=clock_timestamp()-interval '1 second' WHERE id=%s",
                        (job2["id"],),
                    )
                    c2 = admin.execute("SELECT * FROM general_lab_queue.claim(%s,60)", (REC_WORKER,)).fetchone()
                    self.assertEqual(c2[3], 2)
                    self.assertEqual(
                        admin.execute("SELECT general_lab_queue.mark_dispatched(%s,%s,1)", (job2["id"], PROD_WORKER)).fetchone(),
                        (False,),
                    )
                    ctx2 = s["auth"].reserve_and_mark(
                        admin, job2, host=REC_HOST, worker=REC_WORKER, fence=2, prove=s["recovery_key"].sign
                    )
                    stale_ctx = dict(ctx2, fence=1)
                    stale_env = sign_receipt(s["recovery_key"], job2, stale_ctx)
                    stale_ev = build_handoff_evidence(
                        f2, o2, hctx2, job=job2, context=stale_ctx, envelope=stale_env,
                        producer_public=s["prod_pub"], recovery_key=s["recovery_key"],
                    )
                    with self.assertRaises(PermissionError):
                        s["auth"].complete_handoff(
                            admin, job2, stale_env, stale_ev,
                            producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                        )
                    self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(), (0,))
                    self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (0,))
        self._with_disposable_pg(run)

    def test_duplication_and_replay_denied(self):
        def run(base, connect, start, stop):
            with connect() as admin, tempfile.TemporaryDirectory() as tmp:
                s = self._setup_dispatched_handoff(admin, tmp)
                self.assertEqual(
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], s["evidence"],
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    ),
                    "V2_HANDOFF_COMMITTED",
                )
                # Duplicate completion on same job denied
                with self.assertRaises(PermissionError):
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], s["evidence"],
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    )
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(), (1,))
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (1,))
        self._with_disposable_pg(run)

    def test_injected_rollback_between_receipt_evidence_and_close(self):
        def run(base, connect, start, stop):
            with connect() as admin, tempfile.TemporaryDirectory() as tmp:
                s = self._setup_dispatched_handoff(admin, tmp)
                # 1) Inject failure on handoff_evidence_v2 insert (AFTER receipt_v2 insert)
                admin.execute("""
                    CREATE FUNCTION general_lab_queue._inject_fail_ev() RETURNS trigger LANGUAGE plpgsql AS $$
                    BEGIN RAISE EXCEPTION 'INJECTED_EVIDENCE_ROLLBACK'; END $$;
                    CREATE TRIGGER trg_fail_ev BEFORE INSERT ON general_lab_queue.handoff_evidence_v2
                    FOR EACH ROW EXECUTE FUNCTION general_lab_queue._inject_fail_ev();
                """)
                with self.assertRaises(Exception):
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], s["evidence"],
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    )
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(), (0,))
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (0,))
                self.assertEqual(
                    admin.execute("SELECT state FROM general_lab_queue.job WHERE id=%s", (s["job"]["id"],)).fetchone(),
                    ("dispatched",),
                )
                admin.execute("DROP TRIGGER trg_fail_ev ON general_lab_queue.handoff_evidence_v2")
                admin.execute("DROP FUNCTION general_lab_queue._inject_fail_ev()")

                # 2) Inject failure on job UPDATE inside queue.complete (AFTER receipt_v2 & handoff_evidence_v2 inserts)
                admin.execute("""
                    CREATE FUNCTION general_lab_queue._inject_fail_close() RETURNS trigger LANGUAGE plpgsql AS $$
                    BEGIN RAISE EXCEPTION 'INJECTED_CLOSE_ROLLBACK'; END $$;
                    CREATE TRIGGER trg_fail_close BEFORE UPDATE ON general_lab_queue.job
                    FOR EACH ROW EXECUTE FUNCTION general_lab_queue._inject_fail_close();
                """)
                with self.assertRaises(Exception):
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], s["evidence"],
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    )
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(), (0,))
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (0,))
                self.assertEqual(
                    admin.execute("SELECT state FROM general_lab_queue.job WHERE id=%s", (s["job"]["id"],)).fetchone(),
                    ("dispatched",),
                )
                admin.execute("DROP TRIGGER trg_fail_close ON general_lab_queue.job")
                admin.execute("DROP FUNCTION general_lab_queue._inject_fail_close()")

                # 3) Clean retry after faults removed succeeds atomically
                self.assertEqual(
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], s["evidence"],
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    ),
                    "V2_HANDOFF_COMMITTED",
                )
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(), (1,))
                self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.handoff_evidence_v2").fetchone(), (1,))
        self._with_disposable_pg(run)

    def test_post_commit_crash_restart_readback_only_and_runtime_grant(self):
        def run(base, connect, start, stop):
            import psycopg
            with connect() as admin, tempfile.TemporaryDirectory() as tmp:
                # Apply candidate runtime grant SQL in disposable PG and verify _owner_only STILL passes
                admin.execute(Path(__file__).with_name("grant_v2_runtime_candidate.sql").read_text())
                with admin.transaction():
                    _owner_only(admin)
                role_attrs = admin.execute("""
                    SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
                           rolinherit, rolreplication, rolbypassrls
                      FROM pg_roles WHERE rolname = 'general_lab_v2_reader'
                """).fetchone()
                self.assertEqual(role_attrs, (True, False, False, False, False, False, False))

                s = self._setup_dispatched_handoff(admin, tmp)
                before_restart = admin.execute("SELECT pg_postmaster_start_time()").fetchone()[0]
                self.assertEqual(
                    s["auth"].complete_handoff(
                        admin, s["job"], s["env"], s["evidence"],
                        producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    ),
                    "V2_HANDOFF_COMMITTED",
                )
                job = s["job"]
                ctx = s["ctx"]
                env = s["env"]
                prod_pub = s["prod_pub"]
                rec_pub = s["rec_pub"]
                expected_ack = s["evidence"]["frame"]["ack_sha256"]

            # Simulate post-commit crash + full PostgreSQL restart; NO retry of complete_handoff.
            stop()
            start()

            with connect() as admin:
                after_restart = admin.execute("SELECT pg_postmaster_start_time()").fetchone()[0]
                self.assertNotEqual(before_restart, after_restart)
                self.assertIsNone(
                    admin.execute("SELECT * FROM general_lab_queue.claim(%s,60)", (REC_WORKER,)).fetchone()
                )

            # Readback ONLY using the minimal runtime role general_lab_v2_reader.
            with connect(user="general_lab_v2_reader", autocommit=False) as reader:
                rb = readback_handoff_v2(
                    reader, job,
                    producer_host=PROD_HOST, producer_worker=PROD_WORKER,
                    producer_public=prod_pub, recovery_public=rec_pub,
                    expected_context=ctx,
                )
                self.assertEqual(rb["state"], "complete")
                self.assertEqual(rb["receipt_digest"], digest(env))
                self.assertEqual(rb["ack_sha256"], expected_ack)
                self.assertEqual(rb["receipt_status"], "V2_CONTEXT_SIGNATURE_MATCH_ONLY")
                self.assertEqual(rb["evidence_status"], "V2_HANDOFF_EVIDENCE_SIGNATURE_MATCH_ONLY")
                reader.rollback()

            # Verify general_lab_v2_reader is denied all writes, DDL, and queue procedure EXECUTE.
            with connect(user="general_lab_v2_reader", autocommit=True) as reader:
                for stmt in (
                    "DELETE FROM general_lab_queue.handoff_evidence_v2",
                    "DELETE FROM general_lab_queue.receipt_v2",
                    "DELETE FROM general_lab_queue.lease_v2",
                    "DELETE FROM general_lab_queue.executor_pin_v2",
                    "UPDATE general_lab_queue.job SET state='queued'",
                    "CREATE TABLE general_lab_queue._forged(x int)",
                    "SELECT general_lab_queue.claim('lab-fixture-cloud', 60)",
                    "SELECT general_lab_queue.complete('x', 'lab-fixture-cloud', 1, 'y')",
                ):
                    with self.subTest(stmt=stmt), self.assertRaises(psycopg.Error):
                        reader.execute(stmt)
            print(
                "P2_V2_COUNTERPROOFS_PASS restart_readback_only=true "
                "runtime_grant_minimal=true host_authenticated=false ack_not_db_committed=false"
            )

        self._with_disposable_pg(run)


if __name__ == "__main__":
    unittest.main()
