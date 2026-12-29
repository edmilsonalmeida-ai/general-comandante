r"""Provisionamento local de identidades Ed25519 para o P2 V2 (LAB_ONLY).

Uso local pelo titular no Windows (PowerShell/WSL).
- Nao faz rede, nao acessa banco e nao imprime chaves privadas.
- Nao altera ACLs de C:\ nem de C:\actions-runner-general.
- Escopo: LAB_ONLY | OPERATIONAL_GO=false | WRITE_ESCOLAR=NO_GO.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
from pathlib import Path
from secrets import token_hex

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

DEFAULT_PROD_HOST = "win-desktop-17h2jdj"
DEFAULT_PROD_WORKER = "lab-win-producer"
DEFAULT_REC_HOST = "cloud-gh-runner"
DEFAULT_REC_WORKER = "lab-cloud-recovery"
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
IDENT_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
WORKER_RE = re.compile(r"^lab-[a-z0-9][a-z0-9-]{0,59}$")


def default_producer_key_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "GENERAL" / "p2-v2-producer" / "producer.ed25519.key"
    return Path.home() / ".general-lab-p2-v2" / "producer.ed25519.key"


def _write_private_key_exclusive(path: Path, raw_priv: bytes) -> None:
    if len(raw_priv) != 32 or raw_priv == bytes(32):
        raise ValueError("INVALID_PRIVATE_KEY")
    if path.exists():
        raise FileExistsError(f"KEY_ALREADY_EXISTS: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    b64 = base64.b64encode(raw_priv).decode("ascii") + "\n"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(str(path), flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(b64)
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        raise


def generate_keypair_to_file(path: Path) -> dict[str, str]:
    key = Ed25519PrivateKey.generate()
    raw_priv = key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    raw_pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    _write_private_key_exclusive(path, raw_priv)
    return {
        "key_file": str(path),
        "public_key_hex": raw_pub.hex(),
        "public_key_sha256": hashlib.sha256(raw_pub).hexdigest(),
    }


def load_public_from_key_file(path: Path) -> dict[str, str]:
    if not path.is_file() or path.is_symlink():
        raise ValueError("KEY_FILE_INVALID")
    raw_priv = base64.b64decode(path.read_text(encoding="ascii").strip(), validate=True)
    if len(raw_priv) != 32 or raw_priv == bytes(32):
        raise ValueError("INVALID_PRIVATE_KEY")
    key = Ed25519PrivateKey.from_private_bytes(raw_priv)
    raw_pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return {
        "key_file": str(path),
        "public_key_hex": raw_pub.hex(),
        "public_key_sha256": hashlib.sha256(raw_pub).hexdigest(),
    }


def validate_pub_hex(pub_hex: str, label: str) -> bytes:
    if not isinstance(pub_hex, str) or not HEX64_RE.fullmatch(pub_hex):
        raise ValueError(f"INVALID_PUBLIC_KEY_HEX:{label}")
    raw = bytes.fromhex(pub_hex)
    if len(raw) != 32 or raw == bytes(32):
        raise ValueError(f"INVALID_PUBLIC_KEY_ZERO:{label}")
    return raw


def build_pin_sql(
    *,
    producer_pub_hex: str,
    recovery_pub_hex: str,
    epoch: str = "lab-p2-20261229",
    seal: str | None = None,
    queue_instance: str | None = None,
    generation: int = 1,
    producer_host: str = DEFAULT_PROD_HOST,
    producer_worker: str = DEFAULT_PROD_WORKER,
    recovery_host: str = DEFAULT_REC_HOST,
    recovery_worker: str = DEFAULT_REC_WORKER,
) -> dict[str, object]:
    p_raw = validate_pub_hex(producer_pub_hex, "producer")
    r_raw = validate_pub_hex(recovery_pub_hex, "recovery")
    if p_raw == r_raw:
        raise ValueError("DISTINCT_KEYS_REQUIRED")
    for name, val, rx in (
        ("epoch", epoch, IDENT_RE),
        ("producer_host", producer_host, IDENT_RE),
        ("recovery_host", recovery_host, IDENT_RE),
        ("producer_worker", producer_worker, WORKER_RE),
        ("recovery_worker", recovery_worker, WORKER_RE),
    ):
        if not rx.fullmatch(val):
            raise ValueError(f"INVALID_{name.upper()}")
    if (producer_host, producer_worker) == (recovery_host, recovery_worker):
        raise ValueError("DISTINCT_EXECUTORS_REQUIRED")
    if not isinstance(generation, int) or generation < 1:
        raise ValueError("INVALID_GENERATION")

    seal_val = seal or token_hex(32)
    qi_val = queue_instance or token_hex(32)
    if not HEX64_RE.fullmatch(seal_val) or not HEX64_RE.fullmatch(qi_val):
        raise ValueError("INVALID_SEAL_OR_QUEUE_INSTANCE")

    sql = (
        "-- Executar no Neon Console (projeto lucky-night-40104609, branch lab, DB general_lab)\n"
        "-- conectado como general_lab_owner. Apenas chaves PUBLICAS.\n"
        "BEGIN;\n"
        "DO $$ BEGIN\n"
        "    IF current_database() <> 'general_lab' THEN\n"
        "        RAISE EXCEPTION 'GENERAL_LAB_DATABASE_REQUIRED';\n"
        "    END IF;\n"
        "END $$;\n"
        "INSERT INTO general_lab_queue.executor_pin_v2\n"
        "    (host, worker, epoch, seal, queue_instance, generation, public_key, active)\n"
        "VALUES\n"
        f"    ('{producer_host}', '{producer_worker}', '{epoch}', '{seal_val}', '{qi_val}', {generation}, decode('{producer_pub_hex}', 'hex'), TRUE),\n"
        f"    ('{recovery_host}', '{recovery_worker}', '{epoch}', '{seal_val}', '{qi_val}', {generation}, decode('{recovery_pub_hex}', 'hex'), TRUE);\n"
        "COMMIT;\n"
        "-- Conferencia somente leitura:\n"
        "SELECT host, worker, epoch, generation, encode(public_key, 'hex') AS pub_hex, active\n"
        "FROM general_lab_queue.executor_pin_v2 ORDER BY host, worker;\n"
    )
    return {
        "scope": "LAB_ONLY",
        "epoch": epoch,
        "seal": seal_val,
        "queue_instance": qi_val,
        "generation": generation,
        "producer": {
            "host": producer_host,
            "worker": producer_worker,
            "public_key_hex": producer_pub_hex,
            "public_key_sha256": hashlib.sha256(p_raw).hexdigest(),
        },
        "recovery": {
            "host": recovery_host,
            "worker": recovery_worker,
            "public_key_hex": recovery_pub_hex,
            "public_key_sha256": hashlib.sha256(r_raw).hexdigest(),
        },
        "sql": sql,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Provisionamento local Ed25519 para P2 V2 (LAB_ONLY).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prod = sub.add_parser("producer-init", help="Gerar par Ed25519 do produtor Windows.")
    p_prod.add_argument("--key-file", type=Path, default=default_producer_key_path())

    p_show = sub.add_parser("show-pub", help="Mostrar chave publica de um arquivo de chave ja existente.")
    p_show.add_argument("--key-file", type=Path, required=True)

    p_rec = sub.add_parser("recovery-init", help="Gerar par Ed25519 do recuperador da nuvem em arquivo temporario.")
    p_rec.add_argument("--key-file", type=Path, required=True)

    p_sql = sub.add_parser("pin-sql", help="Gerar SQL para pinar as duas chaves publicas em executor_pin_v2.")
    p_sql.add_argument("--producer-pub", required=True)
    p_sql.add_argument("--recovery-pub", required=True)
    p_sql.add_argument("--epoch", default="lab-p2-20261229")
    p_sql.add_argument("--seal", default=None)
    p_sql.add_argument("--queue-instance", default=None)
    p_sql.add_argument("--generation", type=int, default=1)

    args = parser.parse_args(argv)
    if args.cmd in ("producer-init", "recovery-init"):
        info = generate_keypair_to_file(args.key_file)
        print(json.dumps(info, indent=2, ensure_ascii=True))
        return 0
    if args.cmd == "show-pub":
        info = load_public_from_key_file(args.key_file)
        print(json.dumps(info, indent=2, ensure_ascii=True))
        return 0
    if args.cmd == "pin-sql":
        res = build_pin_sql(
            producer_pub_hex=args.producer_pub,
            recovery_pub_hex=args.recovery_pub,
            epoch=args.epoch,
            seal=args.seal,
            queue_instance=args.queue_instance,
            generation=args.generation,
        )
        print(res["sql"])
        print("--- PARAMETROS PARA O WORKFLOW (salve para o dispatch) ---")
        meta = {k: v for k, v in res.items() if k != "sql"}
        print(json.dumps(meta, indent=2, ensure_ascii=True))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
