"""
BudgetLedger — controle de orçamento agregado para missões GENERAL.
Teto padrão: US$ 2.00 para a missão #25 (incluindo testes pagos).

Regras:
- Reserva prévia de custo máximo por chamada.
- Bloqueio se preço ou consumo desconhecido.
- Idempotência por call_id.
- Ledger persistente em JSON (sem dados pessoais).
- Nenhuma chamada real sem saldo reservado e confirmado.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_CEILING_USD = 2.00
LEDGER_DIR = Path("estado") / "budget"
LEDGER_FILE = LEDGER_DIR / "ledger_mission_25.json"


@dataclass
class Reservation:
    call_id: str
    provider: str
    model: str
    max_cost_usd: float
    estimated_tokens_in: int
    estimated_tokens_out: int
    created_at: str
    status: str = "reserved"  # reserved | consumed | released | blocked
    actual_cost_usd: Optional[float] = None
    actual_tokens_in: Optional[int] = None
    actual_tokens_out: Optional[int] = None
    notes: str = ""


@dataclass
class LedgerState:
    mission_id: str = "GENERAL-FUNCIONAL-001"
    ceiling_usd: float = DEFAULT_CEILING_USD
    spent_usd: float = 0.0
    reserved_usd: float = 0.0
    reservations: List[Dict[str, Any]] = field(default_factory=list)
    history: List[Dict[str, Any]] = field(default_factory=list)
    updated_at: str = ""

    def available(self) -> float:
        return max(0.0, self.ceiling_usd - self.spent_usd - self.reserved_usd)


class BudgetLedger:
    """Ledger thread-safe com persistência local."""

    def __init__(
        self,
        ceiling_usd: float = DEFAULT_CEILING_USD,
        path: Optional[Path] = None,
        mission_id: str = "GENERAL-FUNCIONAL-001",
    ):
        self.path = path or LEDGER_FILE
        self._lock = threading.RLock()
        self.state = LedgerState(mission_id=mission_id, ceiling_usd=ceiling_usd)
        self._load()

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _load(self) -> None:
        with self._lock:
            if self.path.exists():
                try:
                    data = json.loads(self.path.read_text(encoding="utf-8"))
                    self.state = LedgerState(
                        mission_id=data.get("mission_id", self.state.mission_id),
                        ceiling_usd=float(data.get("ceiling_usd", DEFAULT_CEILING_USD)),
                        spent_usd=float(data.get("spent_usd", 0.0)),
                        reserved_usd=float(data.get("reserved_usd", 0.0)),
                        reservations=data.get("reservations", []),
                        history=data.get("history", []),
                        updated_at=data.get("updated_at", ""),
                    )
                except (json.JSONDecodeError, OSError, ValueError):
                    # Ledger corrompido → inicia limpo e registra
                    self._append_history("load_failed", {"reason": "corrupt_or_unreadable"})

    def _save(self) -> None:
        with self._lock:
            self.state.updated_at = self._now()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(asdict(self.state), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp.replace(self.path)

    def _append_history(self, event: str, detail: Dict[str, Any]) -> None:
        self.state.history.append(
            {"event": event, "at": self._now(), "detail": detail}
        )

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "mission_id": self.state.mission_id,
                "ceiling_usd": self.state.ceiling_usd,
                "spent_usd": round(self.state.spent_usd, 6),
                "reserved_usd": round(self.state.reserved_usd, 6),
                "available_usd": round(self.state.available(), 6),
                "open_reservations": len(
                    [r for r in self.state.reservations if r.get("status") == "reserved"]
                ),
                "updated_at": self.state.updated_at,
            }

    def reserve(
        self,
        provider: str,
        model: str,
        max_cost_usd: float,
        estimated_tokens_in: int = 0,
        estimated_tokens_out: int = 0,
        call_id: Optional[str] = None,
        notes: str = "",
    ) -> Dict[str, Any]:
        """Reserva custo máximo. Bloqueia se desconhecido ou insuficiente."""
        with self._lock:
            if max_cost_usd is None or max_cost_usd <= 0:
                return {
                    "ok": False,
                    "reason": "max_cost_unknown_or_invalid",
                    "message": "Bloqueado: preço máximo desconhecido ou inválido.",
                }
            if max_cost_usd > self.state.available():
                return {
                    "ok": False,
                    "reason": "insufficient_budget",
                    "available": self.state.available(),
                    "requested": max_cost_usd,
                    "message": "Bloqueado: saldo insuficiente para reserva.",
                }

            cid = call_id or str(uuid.uuid4())
            # Idempotência: se já existe reserva ativa com mesmo call_id, devolve
            for r in self.state.reservations:
                if r.get("call_id") == cid and r.get("status") == "reserved":
                    return {"ok": True, "call_id": cid, "idempotent": True, "reservation": r}

            res = Reservation(
                call_id=cid,
                provider=provider,
                model=model,
                max_cost_usd=float(max_cost_usd),
                estimated_tokens_in=int(estimated_tokens_in),
                estimated_tokens_out=int(estimated_tokens_out),
                created_at=self._now(),
                notes=notes,
            )
            self.state.reservations.append(asdict(res))
            self.state.reserved_usd += float(max_cost_usd)
            self._append_history("reserve", {"call_id": cid, "max_cost_usd": max_cost_usd})
            self._save()
            return {"ok": True, "call_id": cid, "reservation": asdict(res)}

    def consume(
        self,
        call_id: str,
        actual_cost_usd: float,
        actual_tokens_in: Optional[int] = None,
        actual_tokens_out: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Consome a reserva com o custo real."""
        with self._lock:
            for r in self.state.reservations:
                if r.get("call_id") == call_id and r.get("status") == "reserved":
                    max_c = float(r["max_cost_usd"])
                    actual = float(actual_cost_usd)
                    if actual > max_c + 1e-9:
                        # Estouro: ainda registra, mas marca anomalia
                        r["notes"] = (r.get("notes") or "") + " | OVER_MAX"
                    r["status"] = "consumed"
                    r["actual_cost_usd"] = actual
                    r["actual_tokens_in"] = actual_tokens_in
                    r["actual_tokens_out"] = actual_tokens_out
                    self.state.reserved_usd = max(0.0, self.state.reserved_usd - max_c)
                    self.state.spent_usd += actual
                    self._append_history(
                        "consume",
                        {"call_id": call_id, "actual_cost_usd": actual},
                    )
                    self._save()
                    return {"ok": True, "call_id": call_id, "spent": actual}
            return {"ok": False, "reason": "reservation_not_found", "call_id": call_id}

    def release(self, call_id: str, reason: str = "cancelled") -> Dict[str, Any]:
        """Libera reserva não utilizada."""
        with self._lock:
            for r in self.state.reservations:
                if r.get("call_id") == call_id and r.get("status") == "reserved":
                    max_c = float(r["max_cost_usd"])
                    r["status"] = "released"
                    r["notes"] = (r.get("notes") or "") + f" | {reason}"
                    self.state.reserved_usd = max(0.0, self.state.reserved_usd - max_c)
                    self._append_history("release", {"call_id": call_id, "reason": reason})
                    self._save()
                    return {"ok": True, "call_id": call_id}
            return {"ok": False, "reason": "reservation_not_found", "call_id": call_id}

    def can_afford(self, max_cost_usd: float) -> bool:
        with self._lock:
            return max_cost_usd > 0 and max_cost_usd <= self.state.available()
