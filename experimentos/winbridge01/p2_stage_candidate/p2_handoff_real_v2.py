"""Executor real de recuperacao distribuida P2 V2 Windows->nuvem (LAB_ONLY).

Reaproveita integralmente:
- scripts/general26_handoff_lab.py (formato checkpoint/ACK)
- experimentos/winbridge01/handoff_binding_v2.py (vinculo de chaves pinadas e evidencia)
- experimentos/winbridge01/lease_v2_candidate.py (LeaseAuthority + readback_handoff_v2)
- experimentos/winbridge01/receipt_context_v2.py (envelope V2 assinado)
- contracts/missao-recibo-v1/validar.py (validacao do recibo general.recibo.v1)

Escopo: LAB_ONLY | OPERATIONAL_GO=false | WRITE_ESCOLAR=NO_GO | custo = US$ 0.
Nunca grava nem imprime senhas, chaves privadas ou connection strings.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

if sys.platform == "win32" and sys.flags.no_site:
    # Fixed operator venv, without running startup hooks or processing .pth files.
    venv = Path(os.environ["LOCALAPPDATA"]) / "GENERAL" / "operador-venv"
    if not sys.flags.isolated or Path(sys.executable) != venv / "Scripts" / "python.exe":
        raise PermissionError("ISOLATED_OPERATOR_REQUIRED")
    sys.path.append(str(venv / "Lib" / "site-packages"))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

CANDIDATE = Path(__file__).resolve().parent
WINBRIDGE = CANDIDATE.parent if CANDIDATE.name == 'p2_stage_candidate' else CANDIDATE
ROOT = WINBRIDGE.parents[1]
for p in (str(ROOT), str(WINBRIDGE), str(CANDIDATE)):
    if p not in sys.path:
        sys.path.insert(0, p)

from scripts import general26_handoff_lab as h
from handoff_binding_v2 import (
    build_handoff_evidence,
    checkpoint_job,
    verify_ack,
)
from lease_v2_candidate import LeaseAuthority, readback_handoff_v2
from receipt_context_v2 import digest as receipt_digest, sign_receipt

from diagnostic import Stage, StageStop, WorkerStop, PrivatePipe, emit, emit_failure, safe_report
import producer_lease_v2 as first
from producer_lease_v2 import PROD_HOST, PROD_WORKER, REC_HOST, REC_WORKER

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_private_key_from_b64(b64_text: str) -> Ed25519PrivateKey:
    raw = base64.b64decode(b64_text.strip(), validate=True)
    if len(raw) != 32 or raw == bytes(32):
        raise PermissionError("INVALID_PRIVATE_KEY")
    return Ed25519PrivateKey.from_private_bytes(raw)


def load_private_key_file(path: Path) -> Ed25519PrivateKey:
    if not path.is_file() or path.is_symlink():
        raise PermissionError("PRODUCER_KEY_FILE_REQUIRED")
    return load_private_key_from_b64(path.read_text(encoding="ascii"))


def emit_with_key(folder: Path, stem: str, obj: dict, key: Ed25519PrivateKey) -> tuple[dict, str, bytes]:
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    raw = h.canon(dict(obj, key=h.sha(pub)))
    h.put(folder / (stem + ".pub"), pub)
    h.put(folder / (stem + ".json"), raw)
    h.put(folder / (stem + ".sig"), key.sign(raw))
    verified_obj, stamp = h.verify(folder, stem)
    return verified_obj, stamp, pub


def run_worker_pinned(folder: Path, key_file: Path, *, ctx: dict | None = None, boot: str | None = None, stage=lambda _: None) -> None:
    stage(Stage.BOOT)
    stage(Stage.CONTEXT)
    ctx = ctx or h.context(os.environ)
    boot = boot or h.host("producer", os.environ)
    stage(Stage.KEY_SCOPE)
    if sys.platform == "win32":
        from scripts.general26_p2_producer_key import private_target
        h.check(ctx == h.context(os.environ) and boot == h.host("producer", os.environ))
        h.check(key_file.is_file())
        with private_target() as (target, exists, hold_key):
            h.check(exists and target == key_file)
            hold_key()
            stage(Stage.KEY_READ)
            key = load_private_key_file(target)
    else:
        stage(Stage.KEY_READ)
        key = load_private_key_file(key_file)
    stage(Stage.CHECKPOINT)
    _, stamp, public = emit_with_key(folder, "checkpoint", h.checkpoint(ctx, boot), key)
    stage(Stage.JOB_BIND)
    job = checkpoint_job(folder, ctx, stamp, public)
    digest = first.reserve(job, key, public, stage)
    # The parent can only observe readiness after the reservation COMMIT and disconnect.
    ready = folder.parent / (folder.name + ".ready")
    pending = ready.with_suffix(".pending")
    h.put(pending, digest.encode("ascii"))
    stage(Stage.READY)
    pending.rename(ready)
    while True:
        time.sleep(1)


def produce_pinned(
    folder: Path,
    key_file: Path,
    *,
    ctx: dict | None = None,
    boot: str | None = None,
    parent_stage=lambda _: None,
) -> dict:
    parent_stage('PARENT_PREFLIGHT')
    ctx = ctx or h.context(os.environ)
    boot = boot or h.host("producer", os.environ)
    expected_pub = bytes.fromhex(os.environ["P2_PRODUCER_PUBLIC"])
    h.check(len(expected_pub) == 32 and expected_pub != bytes(32))
    folder.mkdir(parents=True, exist_ok=False)

    allowed = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "USERPROFILE", "LOCALAPPDATA", "TEMP",
               "TMP", "USERNAME", "COMPUTERNAME", "RUNNER_NAME", "RUNNER_ENVIRONMENT",
               "GITHUB_REPOSITORY", "GITHUB_REF", "GITHUB_EVENT_NAME", "GITHUB_RUN_ATTEMPT",
               "GITHUB_ACTOR", "GITHUB_RUN_ID", "GITHUB_SHA", "GENERAL_LAB_PGHOST",
               "GENERAL_LAB_P2_ONCE_PASSWORD", "P2_PRODUCER_PUBLIC", "P2_EPOCH", "P2_SEAL",
               "P2_QUEUE_INSTANCE", "P2_GENERATION"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    if sys.platform == "win32":
        env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32")
    cmd = [
        sys.executable, "-I", "-B",
        *(["-S"] if sys.platform == "win32" else []),
        str(Path(__file__).resolve()),
        "worker",
        "--folder",
        str(folder.resolve()),
        "--key-file",
        str(key_file.resolve()),
    ]
    if ctx is not None:
        cmd += ["--ctx-json", json.dumps(ctx, sort_keys=True)]
    if boot is not None:
        cmd += ["--boot", boot]

    ready_file = folder.parent / (folder.name + ".ready")
    h.check(not ready_file.exists() and not ready_file.is_symlink())
    current_phase='PARENT_SPAWN'
    parent_stage(current_phase)
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        env=env,
    )
    pipe = PrivatePipe(proc.stdout)
    killed=False
    try:
        current_phase='PARENT_WAIT'
        parent_stage(current_phase)
        deadline = time.monotonic() + 30
        while not ready_file.exists():
            if proc.poll() is not None or time.monotonic() >= deadline:
                kind='EXITED'
                if proc.poll() is None:
                    kind='KILLED_TIMEOUT'
                    proc.kill()
                    proc.wait(timeout=5)
                detail=pipe.details()
                raise WorkerStop(detail[0],proc.returncode,kind,detail)
            time.sleep(0.1)
        current_phase='PARENT_READY_CHECK'
        parent_stage(current_phase)
        lease_digest = h.get(ready_file, 64).decode("ascii")
        h.check(HEX64_RE.fullmatch(lease_digest))
        obj, stamp = h.verify(folder, "checkpoint")
        h.validate_checkpoint(obj, ctx, boot)
        h.check(obj["key"] == h.sha(expected_pub))
        h.check(proc.poll() is None)
        current_phase='PARENT_KILL'
        parent_stage(current_phase)
        proc.kill()
        killed=True
        h.check(proc.wait(timeout=5) != 0)
        detail=pipe.details()
        if detail != ('WORKER_READY','UNKNOWN','UNKNOWN'):
            raise WorkerStop('WORKER_READY_UNPROVEN',proc.returncode,'KILLED_AFTER_FAILURE',detail)
        current_phase='PARENT_READBACK'
        parent_stage(current_phase)
        h.check(h.get(ready_file, 64).decode("ascii") == lease_digest)
        ready_file.unlink()
        return {
            "status": "PRODUCER_INTERRUPTED",
            "checkpoint_sha256": stamp,
            "producer_lease_sha256": lease_digest,
            "producer_key_sha256": h.sha(expected_pub),
            "producer_public_hex": expected_pub.hex(),
            "effects": 0,
            "provider_calls": 0,
        }
    except WorkerStop:
        raise
    except Exception:
        kind='KILLED_AFTER_FAILURE' if killed else 'EXITED'
        if proc.poll() is None:
            kind='KILLED_AFTER_FAILURE'
            proc.kill()
            proc.wait(timeout=5)
        raise WorkerStop(current_phase,proc.returncode,kind,pipe.details()) from None
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def recover_commit_and_readback(
    *,
    owner_conn,
    reader_conn,
    folder: Path,
    out: Path,
    handoff_ctx: dict,
    expected_checkpoint_sha256: str,
    expected_lease_sha256: str,
    recovery_boot: str,
    producer_public: bytes,
    recovery_key: Ed25519PrivateKey,
    epoch: str,
    seal: str,
    queue_instance: str,
    generation: int,
    producer_host: str = PROD_HOST,
    producer_worker: str = PROD_WORKER,
    recovery_host: str = REC_HOST,
    recovery_worker: str = REC_WORKER,
    run_meta: dict | None = None,
) -> dict:
    started_at = _utc_now()
    recovery_public = recovery_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    if producer_public == recovery_public:
        raise PermissionError("DISTINCT_KEYS_REQUIRED")

    job = checkpoint_job(folder, handoff_ctx, expected_checkpoint_sha256, producer_public)

    # 1. Never create the first lease in the cloud.
    if (producer_host, producer_worker, recovery_host, recovery_worker) != (
            PROD_HOST, PROD_WORKER, REC_HOST, REC_WORKER):
        raise PermissionError("HOST_SCOPE_DENIED")
    if recovery_boot == h.sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ"):
        raise PermissionError("DISTINCT_BOOT_REQUIRED")
    auth = LeaseAuthority(
        epoch=epoch,
        seal=seal,
        instance=queue_instance,
        generation=generation,
        host_pins={
            (producer_host, producer_worker): producer_public,
            (recovery_host, recovery_worker): recovery_public,
        },
    )
    first.take_over(owner_conn, job, auth, expected_lease_sha256)

    # 2. Prove possession of the recovery key before the synthetic effect.
    v2_ctx = auth.reserve_and_mark(
        owner_conn,
        job,
        host=recovery_host,
        worker=recovery_worker,
        fence=2,
        prove=recovery_key.sign,
    )

    # 3. Emite ACK assinado pela chave pinada do recuperador e constroi evidencia V2.
    out.mkdir(parents=True, exist_ok=False)
    producer_boot = h.sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ")
    result_sha = h.sha(h.canon(h.PAYLOAD))
    ack_obj = dict(
        handoff_ctx,
        role="recovery",
        boot=recovery_boot,
        producer_boot=producer_boot,
        checkpoint_sha256=expected_checkpoint_sha256,
        result_sha256=result_sha,
        effects=1,
        provider_calls=0,
    )
    emit_with_key(out, "ack", ack_obj, recovery_key)
    ack_sha = verify_ack(
        folder, out, handoff_ctx, expected_checkpoint_sha256, producer_public, recovery_public, job
    )
    envelope = sign_receipt(recovery_key, job, v2_ctx)
    env_sha = receipt_digest(envelope)
    evidence = build_handoff_evidence(
        folder,
        out,
        handoff_ctx,
        job=job,
        context=v2_ctx,
        envelope=envelope,
        producer_public=producer_public,
        recovery_key=recovery_key,
    )

    # 4. Commit atomico unico (receipt_v2 + handoff_evidence_v2 + queue.complete).
    commit_status = auth.complete_handoff(
        owner_conn,
        job,
        envelope,
        evidence,
        producer_host=producer_host,
        producer_worker=producer_worker,
    )
    if commit_status != "V2_HANDOFF_COMMITTED":
        raise PermissionError(f"UNEXPECTED_COMMIT_STATUS:{commit_status}")

    # 5. Readback independente READ ONLY como general_lab_v2_reader.
    with reader_conn.transaction():
        readback = readback_handoff_v2(
            reader_conn,
            job,
            producer_host=producer_host,
            producer_worker=producer_worker,
            producer_public=producer_public,
            recovery_public=recovery_public,
            expected_context=v2_ctx,
        )
        first.verify_first(reader_conn, job, auth, expected_lease_sha256)
    readback_sha = hashlib.sha256(
        json.dumps(readback, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).hexdigest()

    finished_at = _utc_now()
    rm = run_meta or {}
    run_id_val = rm.get("run_id")
    run_url_val = (
        f"https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/{run_id_val}"
        if isinstance(run_id_val, int) and run_id_val > 0
        else None
    )

    inputs_payload = {
        "epoch": epoch,
        "seal": seal,
        "queue_instance": queue_instance,
        "generation": generation,
        "checkpoint_sha256": expected_checkpoint_sha256,
        "producer_key_sha256": h.sha(producer_public),
        "recovery_key_sha256": h.sha(recovery_public),
    }
    inputs_sha = hashlib.sha256(
        json.dumps(inputs_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).hexdigest()

    recibo = {
        "schema_version": "general.recibo.v1",
        "receipt_id": f"GENERAL-P2-V2-HANDOFF-{expected_checkpoint_sha256[:16]}",
        "mission_id": f"GEN-22-P2-V2-{epoch}",
        "member": "operacoes",
        "members_completed": ["operacoes"],
        "scope": "LAB_ONLY",
        "gates": {
            "OPERATIONAL_GO": False,
            "WRITE_ESCOLAR": "NO_GO",
            "actor_plugin_grant": False,
            "semantic_learning_proven": False,
        },
        "verdict": "PASS",
        "stop_reason": None,
        "inputs_sha256": inputs_sha,
        "budget": {
            "currency": "USD",
            "paid_usd": 0,
            "provider_calls": 0,
            "cost_micro_usd": 0,
        },
        "timestamps": {
            "started_at_utc": started_at,
            "finished_at_utc": finished_at,
            "recorded_at_utc": finished_at,
        },
        "run": {
            "run_url": run_url_val,
            "run_id": run_id_val,
            "job_id": None,
            "attempt": 1,
            "commit_sha": rm.get("commit_sha") or handoff_ctx["commit"],
            "runner": rm.get("runner") or "windows-to-ubuntu-24.04",
        },
        "evidence_digests": {
            "checkpoint_sha256": expected_checkpoint_sha256,
            "producer_lease_sha256": expected_lease_sha256,
            "ack_sha256": ack_sha,
            "result_sha256": result_sha,
            "envelope_sha256": env_sha,
            "producer_key_sha256": h.sha(producer_public),
            "recovery_key_sha256": h.sha(recovery_public),
            "readback_sha256": readback_sha,
        },
        "reviewer": {
            "reviewed": False,
            "independent": False,
            "reviewer_id": None,
            "review_ref": None,
            "review_sha256": None,
        },
        "source_format": "native_v1",
        "summary": (
            "Recuperacao distribuida P2 V2 Windows->nuvem concluida com chaves Ed25519 pinadas, "
            "commit atomico unico (receipt_v2 + handoff_evidence_v2) e readback READ ONLY confirmado."
        ),
    }

    # Valida contra o contrato unico antes de retornar/emitir.
    from importlib.util import module_from_spec, spec_from_file_location
    val_path = ROOT / "contracts" / "missao-recibo-v1" / "validar.py"
    spec = spec_from_file_location("general_validar_v1", val_path)
    mod = module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    errors = mod.validate_recibo(recibo)
    if errors:
        raise ValueError(f"RECIBO_V1_INVALID:{errors}")

    return recibo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P2 V2 handoff real Windows->nuvem (LAB_ONLY).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_w = sub.add_parser("worker")
    p_w.add_argument("--folder", type=Path, required=True)
    p_w.add_argument("--key-file", type=Path, required=True)
    p_w.add_argument("--ctx-json", default=None)
    p_w.add_argument("--boot", default=None)

    p_p = sub.add_parser("produce")
    p_p.add_argument("--folder", type=Path, required=True)
    p_p.add_argument("--key-file", type=Path, required=True)

    p_r = sub.add_parser("recover-and-commit")
    p_r.add_argument("--folder", type=Path, required=True)
    p_r.add_argument("--out", type=Path, required=True)
    p_r.add_argument("--expected", required=True)
    p_r.add_argument("--lease-sha", required=True)
    p_r.add_argument("--epoch", required=True)
    p_r.add_argument("--seal", required=True)
    p_r.add_argument("--queue-instance", required=True)
    p_r.add_argument("--generation", type=int, required=True)
    p_r.add_argument("--producer-pub", required=True)
    p_r.add_argument("--receipt-out", type=Path, required=True)

    args = parser.parse_args(argv)
    # Inactive candidate: only tests may exercise functions directly.
    raise PermissionError("CANDIDATE_INACTIVE")
    if args.cmd == "worker":
        ctx = json.loads(args.ctx_json) if args.ctx_json else None
        # Worker stdout is a private fixed-marker pipe, not the Actions log.
        try:
            run_worker_pinned(args.folder, args.key_file, ctx=ctx, boot=args.boot,
                              stage=lambda s: emit(s, sys.stdout.buffer))
        except BaseException as exc:
            emit_failure(exc,sys.stdout.buffer)
            return 1
        return 0
    if args.cmd == "produce":
        parent_stage = 'PARENT_CONTEXT'
        def mark(value):
            nonlocal parent_stage
            parent_stage = value
        try:
            with first.signed_client(mark):
                mark('PARENT_WORKER')
                res = produce_pinned(args.folder, args.key_file, parent_stage=mark)
        except StageStop:
            raise
        except Exception:
            raise StageStop(parent_stage) from None
        print(json.dumps(res, sort_keys=True, ensure_ascii=True))
        return 0
    if args.cmd == "recover-and-commit":
        import psycopg

        if not HEX64_RE.fullmatch(args.producer_pub):
            raise PermissionError("INVALID_PRODUCER_PUB")
        producer_public = bytes.fromhex(args.producer_pub)
        rec_b64 = os.environ.pop("GENERAL_LAB_P2_RECOVERY_PRIVKEY_B64", "")
        pghost = os.environ.pop("GENERAL_LAB_PGHOST", "")
        owner_pw = os.environ.pop("GENERAL_LAB_OWNER_PASSWORD", "")
        reader_pw = os.environ.pop("GENERAL_LAB_V2_READER_PASSWORD", "")
        if not (rec_b64 and pghost and owner_pw and reader_pw):
            raise PermissionError("REQUIRED_LAB_SECRETS_MISSING")

        recovery_key = load_private_key_from_b64(rec_b64)
        handoff_ctx = h.context(os.environ)
        recovery_boot = h.host("recovery", os.environ)
        run_id_env = os.environ.get("GITHUB_RUN_ID", "")
        run_meta = {
            "run_id": int(run_id_env) if run_id_env.isdigit() else None,
            "commit_sha": os.environ.get("GITHUB_SHA"),
            "runner": "GENERAL-LAB-WINDOWS->ubuntu-24.04",
        }

        if (not re.fullmatch(r"[a-z0-9.-]+\.neon\.tech", pghost)
                or h.sha(pghost.encode("ascii")) != "4ab4a64906db1c640582e0beb77d6f1f2d8681c6992fb746d9a1b6af36bf8e69"):
            raise PermissionError("LAB_HOST_DENIED")
        owner_conn = psycopg.connect(
            host=pghost,
            dbname="general_lab",
            user="general_lab_owner",
            password=owner_pw,
            sslmode="verify-full", sslrootcert="/etc/ssl/certs/ca-certificates.crt",
            channel_binding="require", connect_timeout=15,
            autocommit=True,
        )
        reader_conn = psycopg.connect(
            host=pghost,
            dbname="general_lab",
            user="general_lab_v2_reader",
            password=reader_pw,
            sslmode="verify-full", sslrootcert="/etc/ssl/certs/ca-certificates.crt",
            channel_binding="require", connect_timeout=15,
            autocommit=True,
        )
        try:
            recibo = recover_commit_and_readback(
                owner_conn=owner_conn,
                reader_conn=reader_conn,
                folder=args.folder,
                out=args.out,
                handoff_ctx=handoff_ctx,
                expected_checkpoint_sha256=args.expected,
                expected_lease_sha256=args.lease_sha,
                recovery_boot=recovery_boot,
                producer_public=producer_public,
                recovery_key=recovery_key,
                epoch=args.epoch,
                seal=args.seal,
                queue_instance=args.queue_instance,
                generation=args.generation,
                run_meta=run_meta,
            )
        finally:
            owner_conn.close()
            reader_conn.close()

        args.receipt_out.parent.mkdir(parents=True, exist_ok=True)
        args.receipt_out.write_text(json.dumps(recibo, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        print(json.dumps(recibo, indent=2, ensure_ascii=True))
        return 0
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        # Never log server text, DSNs, paths, or a credential-bearing exception.
        print("P2_LAB_STOP", safe_report(exc))
        raise SystemExit(1) from None
