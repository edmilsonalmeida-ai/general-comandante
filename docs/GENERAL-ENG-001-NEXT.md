# GENERAL-ENG-001 — Continuação (autorização 2026-12-09)

## Entregue nesta rodada
- Adaptadores reais: `core/adapters/deepseek.py`, `core/adapters/openai_compat.py`
- Runner: `scripts/run_supertest_l4.py` (`--offline` | `--dry-run` | `--live`)
- Workflow: `.github/workflows/general-mission-supertest-l4.yml` (somente `workflow_dispatch`)
- Preços DeepSeek peak oficiais usados na reserva (conservador)

## Como homologar
1. Rodar offline localmente:
   ```bash
   python -m unittest tests.test_mission_executor_offline -v
   python scripts/run_supertest_l4.py --mode offline
   python scripts/run_supertest_l4.py --mode dry-run
   ```
2. No GitHub Actions: disparar `GENERAL Mission SUPERTEST L4` com mode=offline, depois dry-run.
3. Só então mode=live (1–2 chamadas, teto 0.05 USD/chamada no runner de teste).
4. Conferir artefato `ledger-snapshot` e recibos (call_id, cost_usd, model, raw_id).
5. Registrar parecer de homologação na issue #26.

## Execução da #25
Somente após homologação explícita. Usar casos anonimizados, inventário de fontes e lacunas, sem holerites no repositório.
