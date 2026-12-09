#!/usr/bin/env python3
"""
SUPERTEST L4 — MissionExecutor + DeepSeek (casos sintéticos).

Regras:
- Somente dados sintéticos / hipóteses anonimizadas.
- Requer GENERAL_DEEPSEEK_API_KEY.
- Respeita BudgetLedger (teto US$ 2).
- Emite recibo com modelo, IDs, tokens, custos estimados e status.
- Não transmite dados pessoais, escolares ou HÓRUS clínico.
- Não declara execução da missão jurídica #25; apenas valida o pipeline.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# Garante import local
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.adapters.deepseek import DeepSeekAdapter
from core.budget.ledger import BudgetLedger
from core.mission.executor import MissionExecutor, StubAdapter


def privacy_precheck(text: str) -> None:
    low = text.lower()
    for s in ("cpf", "holerite", "hiv", "prontuario", "coordia", "genotipo"):
        if s in low:
            raise SystemExit(f"NO_GO_PRIVACY:{s}")


def main() -> int:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if repo and repo != "edmilsonalmeida-ai/general-comandante":
        print("NO_GO_FOREIGN_REPOSITORY")
        return 3

    if os.environ.get("GITHUB_ACTIONS") == "true":
        runner = os.environ.get("RUNNER_NAME", "")
        # Aceita GENERAL-LAB-WINDOWS ou runners ubuntu oficiais do repo
        if runner and runner not in ("GENERAL-LAB-WINDOWS",) and "ubuntu" not in runner.lower():
            # Em CI cloud generico ainda permitimos se o repo for o correto
            print(f"RUNNER_INFO:{runner}")

    mode = os.environ.get("SUPERTEST_MODE", "offline").lower()
    ceiling = float(os.environ.get("BUDGET_CEILING_USD", "2.0"))

    state_dir = Path(os.environ.get("MISSION_STATE_DIR", "estado/missions"))
    ledger_path = Path(os.environ.get("LEDGER_PATH", "estado/budget/ledger_mission_25.json"))

    ledger = BudgetLedger(ceiling_usd=ceiling, path=ledger_path)
    print("LEDGER_SNAPSHOT", json.dumps(ledger.snapshot(), ensure_ascii=True))

    adapters = {"stub": StubAdapter()}
    if mode == "live":
        key = os.environ.get("GENERAL_DEEPSEEK_API_KEY", "")
        if not key:
            print("NO_GO_MISSING_GENERAL_DEEPSEEK_API_KEY: nenhuma chamada paga realizada")
            return 4
        adapters["deepseek"] = DeepSeekAdapter(api_key=key, model="deepseek-flash")
        # Flash é mais barato para SUPERTEST; Pro fica disponível se necessário

    executor = MissionExecutor(ledger=ledger, adapters=adapters, state_dir=state_dir)

    # Caso sintético — hipóteses anonimizadas, sem pessoa real
    descricao = (
        "SUPERTEST L4 sintético: validar pipeline de agentes para pesquisa normativa "
        "e jurisprudencial com hipóteses anonimizadas (sem dados pessoais)."
    )
    privacy_precheck(descricao)

    state = executor.receber_missao(
        descricao,
        contexto={
            "classification": "SYNTHETIC",
            "hipoteses": [
                "H1: progressão por tempo de serviço exige ato normativo específico",
                "H2: gratificação X depende de regulamentação municipal vigente",
            ],
            "fontes_alvo": ["legislacao_municipal", "TJMT", "STJ", "STF"],
        },
        allow_external=True,
    )
    print("MISSION_STATUS", state.status, "AMBIENTE", state.ambiente)
    print("FASES", list(state.fases.keys()))

    recibos = []

    if mode == "live" and "deepseek" in adapters:
        # Duas chamadas independentes + contestação (padrão L4 mínimo)
        prompts = [
            {
                "name": "pesquisador_normativo",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Você é um pesquisador normativo sintético. "
                            "Responda em JSON com campos: status, findings, gaps, sources_suggested. "
                            "Não invente leis. Não use dados pessoais. Caso sintético de teste de software."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            "Monte um plano de coleta para legislação municipal de servidores "
                            "(progressão, gratificação, férias, 13º) em município hipotético do MT. "
                            "Liste lacunas e fontes oficiais típicas. Não afirme direitos."
                        ),
                    },
                ],
                "max_tokens": 600,
                "max_cost_usd": 0.05,
            },
            {
                "name": "contestador",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Você é um contestador independente. "
                            "Responda em JSON com campos: status, objections, missing_contrary_case_law, verdict. "
                            "Seja cético. Não invente jurisprudência. Caso sintético."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            "Conteste um plano de pesquisa normativa que só lista fontes favoráveis. "
                            "Exija jurisprudência contrária e inteiro teor. Não presuma direito."
                        ),
                    },
                ],
                "max_tokens": 500,
                "max_cost_usd": 0.05,
            },
        ]

        for p in prompts:
            result = executor.chamar_modelo(
                state,
                "deepseek",
                p["messages"],
                max_tokens=p["max_tokens"],
                max_cost_usd=p["max_cost_usd"],
            )
            recibo = {
                "agent": p["name"],
                "ok": result.get("ok"),
                "blocked": result.get("blocked"),
                "call_id": result.get("call_id"),
                "model": result.get("model"),
                "usage": result.get("usage"),
                "cost_usd": result.get("cost_usd"),
                "raw_id": result.get("raw_id"),
                "error": result.get("error"),
                "content_preview": (result.get("content") or "")[:400],
            }
            recibos.append(recibo)
            print("RECIBO_AGENTE", json.dumps(recibo, ensure_ascii=True))

            if not result.get("ok"):
                print("SUPERTEST_PARTIAL_FAIL", p["name"], result.get("error"))
                # Continua o outro agente se possível (independência)
                continue

    final_snapshot = ledger.snapshot()
    receipt = {
        "environment": "GENERAL_ONLY",
        "classification": "SYNTHETIC",
        "mission_id": state.mission_id,
        "mode": mode,
        "mission_status": state.status,
        "agent_calls": len(recibos),
        "recibos": recibos,
        "budget": final_snapshot,
        "real_data_transmitted": False,
        "operational_go": False,
        "mission_25_executed": False,
        "note": "Pipeline L4 validado parcialmente; missão jurídica #25 NÃO executada.",
    }
    print("RECEIPT", json.dumps(receipt, ensure_ascii=True))

    # Código de saída: 0 se offline ok ou live com pelo menos uma chamada ok
    if mode == "offline":
        return 0
    if any(r.get("ok") for r in recibos):
        return 0
    if not recibos:
        return 0  # live sem tentativas (já teria retornado 4)
    return 5


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("NO_GO_EXCEPTION", type(exc).__name__, str(exc)[:300])
        sys.exit(5)
