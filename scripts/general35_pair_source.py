"""Build the immutable public #78 worker distribution, never a private manifest."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATHS = [
    "core/br_science_catalog44.py",
    "core/colony_fontes44.py",
    "core/colony_pair35.py",
    "core/colony_postgres_broker.py",
    "core/colony_registry.py",
    "core/learning_authority35.py",
    "core/learning_journal35.py",
    "core/micelio_fontes_receipt_verify.py",
    "core/micelio_ledger.py",
    "docs/missoes/receipts/GENERAL-FONTES-MICELIO-20261224-C2.json",
    "docs/missoes/receipts/GENERAL-FONTES-MICELIO-20261224-C3.json",
    "docs/missoes/receipts/GENERAL-FONTES-MICELIO-20261224-C4.json",
    "docs/missoes/receipts/GENERAL-FONTES-MICELIO-20261224-C5.json",
    "general_executor/agent_pair35.py",
    "general_executor/connectors_ambiental44.py",
    "general_executor/connectors_biblio44.py",
    "general_executor/connectors_educacao44.py",
    "general_executor/connectors_ibge44.py",
    "general_executor/connectors_legal44.py",
    "general_executor/fontes44/__init__.py",
    "general_executor/fontes44/deepseek.py",
    "general_executor/fontes44/lote.py",
    "general_executor/fontes44/servidor.py",
    "general_executor/public_get44.py",
    "general_executor/tools_registry44.py",
    "general_executor/worker35.py",
]
PIN = "346746b1216e63ba629cc68dba0e987bf4bcea961587aa678ca33d579a28c637"


def build(directory=ROOT):
    files = {}
    for name in PATHS:
        path = directory / name
        if not path.resolve(strict=True).is_relative_to(directory) or path.is_symlink():
            raise ValueError("source_path")
        files[name] = path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
    package = json.dumps(files, sort_keys=True, separators=(",", ":")).encode("ascii")
    if hashlib.sha256(package).hexdigest() != PIN:
        raise ValueError("unreviewed_source")
    return package
