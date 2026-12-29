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

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ROOT = Path(__file__).resolve().parents[2]
WINBRIDGE = Path(__file__).resolve().parent
for p in (str(ROOT), str(WINBRIDGE)):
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

PROD_HOST = "win-desktop-17h2jdj"
PROD_WORKER = "lab-win-producer"
REC_HOST = "cloud-gh-runner"
REC_WORKER = "lab-cloud-recovery"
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


def run_worker_pinned(folder: Path, key_file: Path, *, ctx: dict | None = None, boot: str | None = None) -> None:
    ctx = ctx or h.context(os.environ)
    boot = boot or h.host("producer", os.environ)
    key = load_private_key_file(key_file)
    emit_with_key(folder, "checkpoint", h.checkpoint(ctx, boot), key)
    h.put(folder.parent / (folder.name + ".ready"), b"READY")
    while True:
        time.sleep(1)


def produce_pinned(
    folder: Path,
    key_file: Path,
    *,
    ctx: dict | None = None,
    boot: str | None = None,
) -> dict:
    ctx = ctx or h.context(os.environ)
    boot = boot or h.host("producer", os.environ)
    key = load_private_key_file(key_file)
    expected_pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    folder.mkdir(parents=True, exist_ok=False)

    env = dict(os.environ)
    cmd = [
        sys.executable,
        "-B",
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

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    ready_file = folder.parent / (folder.name + ".ready")
    try:
        deadline = time.monotonic() + 30
        while not (ready_file.exists() and h.get(ready_file, 5) == b"READY"):
            h.check(proc.poll() is None and time.monotonic() < deadline)
            time.sleep(0.1)
        obj, stamp = h.verify(folder, "checkpoint")
        h.validate_checkpoint(obj, ctx, boot)
        h.check(obj["key"] == h.sha(expected_pub))
        h.check(proc.poll() is None)
        proc.kill()
        h.check(proc.wait(timeout=5) != 0)
        h.check(h.get(ready_file, 5) == b"READY")
        ready_file.unlink()
        return {
            "status": "PRODUCER_INTERRUPTED",
            "checkpoint_sha256": stamp,
            "producer_key_sha256": h.sha(expected_pub),
            "producer_public_hex": expected_pub.hex(),
            "effects": 0,
            "provider_calls": 0,
        }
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
    producer_lease_ttl_s: int = 3,
    recovery_lease_ttl_s: int = 60,
    run_meta: dict | None = None,
) -> dict:
    started_at = _utc_now()
    recovery_public = recovery_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    if producer_public == recovery_public:
        raise PermissionError("DISTINCT_KEYS_REQUIRED")

    job = checkpoint_job(folder, handoff_ctx, expected_checkpoint_sha256, producer_public)

    # 1. Submete e simula a posse interrompida do produtor (fence 1), aguardando expiracao real do lease.
    sub = owner_conn.execute(
        "SELECT general_lab_queue.submit(%s,%s,%s)",
        (job["id"], job["request_digest"], job["operation"]),
    ).fetchone()
    if sub != ("queued",):
        raise PermissionError(f"SUBMIT_DENIED:{sub}")

    prod_claim = owner_conn.execute(
        "SELECT * FROM general_lab_queue.claim(%s,%s)",
        (producer_worker, producer_lease_ttl_s),
    ).fetchone()
    if prod_claim is None or prod_claim[:4] != (job["id"], job["request_digest"], job["operation"], 1):
        raise PermissionError("PRODUCER_CLAIM_DENIED")

    # Aguarda expiracao real do lease (sem alterar relogio) e assume no recuperador (fence 2).
    deadline = time.monotonic() + producer_lease_ttl_s + 12
    rec_claim = None
    while time.monotonic() < deadline:
        rec_claim = owner_conn.execute(
            "SELECT * FROM general_lab_queue.claim(%s,%s)",
            (recovery_worker, recovery_lease_ttl_s),
        ).fetchone()
        if rec_claim is not None:
            break
        time.sleep(0.2)
    if rec_claim is None or rec_claim[:4] != (job["id"], job["request_digest"], job["operation"], 2):
        raise PermissionError("RECOVERY_CLAIM_DENIED")

    # 2. Autoridade V2: prova de posse pre-efeito e marcacao dispatched (fence 2).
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
    if recovery_boot == producer_boot:
        raise PermissionError("DISTINCT_BOOT_REQUIRED")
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
    readback = readback_handoff_v2(
        reader_conn,
        job,
        producer_host=producer_host,
        producer_worker=producer_worker,
        producer_public=producer_public,
        recovery_public=recovery_public,
        expected_context=v2_ctx,
    )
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
    p_r.add_argument("--epoch", required=True)
    p_r.add_argument("--seal", required=True)
    p_r.add_argument("--queue-instance", required=True)
    p_r.add_argument("--generation", type=int, required=True)
    p_r.add_argument("--producer-pub", required=True)
    p_r.add_argument("--receipt-out", type=Path, required=True)

    args = parser.parse_args(argv)
    if args.cmd == "worker":
        ctx = json.loads(args.ctx_json) if args.ctx_json else None
        run_worker_pinned(args.folder, args.key_file, ctx=ctx, boot=args.boot)
        return 0
    if args.cmd == "produce":
        res = produce_pinned(args.folder, args.key_file)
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

        owner_conn = psycopg.connect(
            host=pghost,
            dbname="general_lab",
            user="general_lab_owner",
            password=owner_pw,
            sslmode="require",
            autocommit=True,
        )
        reader_conn = psycopg.connect(
            host=pghost,
            dbname="general_lab",
            user="general_lab_v2_reader",
            password=reader_pw,
            sslmode="require",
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
    raise SystemExit(main())
