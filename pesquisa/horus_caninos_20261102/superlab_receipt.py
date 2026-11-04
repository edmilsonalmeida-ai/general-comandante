"""SUPERLAB — gerador de recibo unificado.
Formato JSON estável para qualquer execução (dry-run ou paga).
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

def make_receipt(
    run_type: str,
    branch: str,
    sha: str,
    tests_passed: int,
    paid_calls: int = 0,
    estimated_usd: float = 0.0,
    artifacts: dict | None = None,
    notes: str = "",
) -> dict:
    """Cria recibo padronizado."""
    receipt = {
        "schema": "horus-superlab-receipt-v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "run_type": run_type,          # DRY_RUN | OFFLINE_TESTS | PAID_DEEPSEEK | PRIMARY_FETCH
        "branch": branch,
        "commit_sha": sha,
        "tests_passed": tests_passed,
        "paid_calls": paid_calls,
        "estimated_upper_bound_usd": round(estimated_usd, 5),
        "personal_data": False,
        "scientific_homologation": False,
        "clinical_use": "NO_GO",
        "isolation": "GENERAL_HORUS_ONLY",
        "artifacts": artifacts or {},
        "notes": notes,
    }
    receipt["receipt_sha256"] = hashlib.sha256(
        json.dumps(receipt, sort_keys=True, separators=(',', ':')).encode()
    ).hexdigest()
    return receipt

def save_receipt(receipt: dict, path: str = "recibo_superlab.json") -> str:
    """Salva e retorna o caminho."""
    p = Path(path)
    p.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(p)
