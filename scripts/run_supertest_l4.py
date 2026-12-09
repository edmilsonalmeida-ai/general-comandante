#!/usr/bin/env python3
"""
SUPERTEST L4 — runner controlado para GENERAL-ENG-001 / #25.

Modos:
  --offline   : apenas StubAdapter + testes de ledger/executor (custo 0)
  --dry-run   : monta missão e reservas, NÃO chama API
  --live      : chamadas reais (exige secrets + saldo). Usa deepseek-flash por padrão.

Casos 100% sintéticos. Zero dados pessoais / escolares / clínicos.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Garante import do pacote core a partir da raiz do repo
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.adapters.deepseek import DeepSeekAdapter
from core.adapters.openai_compat import OpenAICompatAdapter
from core.budget.ledger import BudgetLedger
from core.mission.executor import MissionExecutor, StubAdapter


SYNTHETIC_PROMPT_A = (
    "Você é um agente de pesquisa normativa sintético. "
    "Responda em JSON com chaves: resumo, fontes_sugeridas, lacunas, confianca. "
    "Tema hipotético: regras genéricas de progressão funcional em serviço público municipal brasileiro. "
    "Não cite pessoa real, não invente número de lei específica sem marcar como hipótese."
)

SYNTHETIC_PROMPT_B = (
    "Você é o agente contestador. Recebeu o texto abaixo. "
    "Aponte 3 possíveis falhas ou omissões e proponha 1 pergunta de verificação. "
    "Responda em JSON: falhas, pergunta, confianca.\n\nTEXTO:\n"
)


def build_executor(mode: str, ledger_path: Path) -> MissionExecutor:
    ledger = BudgetLedger(ceiling_usd=2.0, path=ledger_path, mission_id="GENERAL-FUNCIONAL-001")
    adapters = {"stub": StubAdapter()}
    if mode in ("dry-run", "live"):
        adapters["deepseek"] = DeepSeekAdapter(model="deepseek-flash")
        adapters["openai"] = OpenAICompatAdapter(model="gpt-4o-mini")
    return MissionExecutor(
        ledger=ledger,
        adapters=adapters,
        state_dir=Path("estado") / "missions",
    )


def run_offline(ex: MissionExecutor) -> dict:
    state = ex.receber_missao(
        "SUPERTEST L4 offline — missão sintética de validação de pipeline",
        contexto={"caso": "sintetico-L4-001"},
        allow_external=False,
    )
    return {
        "mode": "offline",
        "mission_id": state.mission_id,
        "status": state.status,
        "budget": ex.ledger.snapshot(),
        "fases": list(state.fases.keys()),
        "bloqueios": state.bloqueios,
    }


def run_dry(ex: MissionExecutor) -> dict:
    state = ex.receber_missao(
        "Investigação jurídica sintética — dry-run",
        contexto={"caso": "sintetico-L4-dry"},
        allow_external=True,
    )
    # Tenta reservar sem chamar
    est = ex.adapters["deepseek"].estimate_max_cost(800, 400)
    res = ex.ledger.reserve("deepseek", "deepseek-flash", est or 0.01, notes="dry-run-only")
    if res.get("ok"):
        ex.ledger.release(res["call_id"], reason="dry-run")
    return {
        "mode": "dry-run",
        "mission_id": state.mission_id,
        "status": state.status,
        "ambiente": state.ambiente,
        "estimate_max_cost_usd": est,
        "reserve_ok": res.get("ok"),
        "budget": ex.ledger.snapshot(),
    }


def run_live(ex: MissionExecutor, max_calls: int = 2) -> dict:
    """Chamadas reais limitadas. Contesta reciprocamente."""
    if not os.environ.get("GENERAL_DEEPSEEK_API_KEY") and not os.environ.get("DEEPSEEK_API_KEY"):
        return {
            "mode": "live",
            "ok": False,
            "error": "GENERAL_DEEPSEEK_API_KEY missing — abort before any spend",
            "budget": ex.ledger.snapshot(),
        }

    state = ex.receber_missao(
        "Investigação jurídica sintética — SUPERTEST L4 live",
        contexto={"caso": "sintetico-L4-live"},
        allow_external=True,
    )

    recibos = []
    # Agente A
    r1 = ex.chamar_modelo(
        state,
        "deepseek",
        [
            {"role": "system", "content": SYNTHETIC_PROMPT_A},
            {"role": "user", "content": "Elabore o parecer sintético em JSON."},
        ],
        max_tokens=400,
        max_cost_usd=0.05,  # teto duro por chamada no SUPERTEST
    )
    recibos.append({"agent": "A", **{k: r1.get(k) for k in ("ok", "call_id", "cost_usd", "raw_id", "error", "model")}})

    content_a = r1.get("content") or ""
    # Agente B contesta
    r2 = {"ok": False, "error": "skipped_no_content_a"}
    if r1.get("ok") and content_a and max_calls >= 2:
        r2 = ex.chamar_modelo(
            state,
            "deepseek",
            [
                {"role": "system", "content": SYNTHETIC_PROMPT_B + content_a[:2000]},
                {"role": "user", "content": "Conteste."},
            ],
            max_tokens=350,
            max_cost_usd=0.05,
        )
        recibos.append({"agent": "B", **{k: r2.get(k) for k in ("ok", "call_id", "cost_usd", "raw_id", "error", "model")}})

    return {
        "mode": "live",
        "mission_id": state.mission_id,
        "status": state.status,
        "recibos": recibos,
        "bloqueios": state.bloqueios,
        "budget": ex.ledger.snapshot(),
        "ok": all(r.get("ok") for r in recibos) if recibos else False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["offline", "dry-run", "live"], default="offline")
    parser.add_argument("--max-calls", type=int, default=2)
    args = parser.parse_args()

    ledger_path = Path("estado") / "budget" / "ledger_mission_25.json"
    ex = build_executor(args.mode, ledger_path)

    if args.mode == "offline":
        result = run_offline(ex)
    elif args.mode == "dry-run":
        result = run_dry(ex)
    else:
        result = run_live(ex, max_calls=args.max_calls)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    # Exit codes: 0 ok estrutural; 2 bloqueio esperado; 1 falha
    if args.mode == "live" and not result.get("ok"):
        return 2 if result.get("error") or result.get("bloqueios") else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
