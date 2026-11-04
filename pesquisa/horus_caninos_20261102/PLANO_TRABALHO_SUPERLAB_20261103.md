# Plano de Trabalho — Conclusão do SUPERLAB L4
**Data:** 2026-11-03 | Branch: `lab/horus-caninos-supertest-l4-20261102` | Isolamento GENERAL/HÓRUS.

## Objetivo
Concluir as melhorias incrementais do SUPERLAB, elevando modularidade, rastreabilidade, robustez e reusabilidade, sem abrir chamadas pagas, sem misturar dados e sem alterar `main`.

## Itens concluídos (baseline)
- Documentação operacional consolidada (`SUPERLAB.md`).
- Módulo de privacidade extraído e integrado (`superlab_privacy.py`).
- Gerador de recibo unificado (`superlab_receipt.py`).
- Testes de robustez ampliados (`test_superlab_robustness.py`) — **PASS local**.
- **Cache local funcional** (`superlab_cache.py` + `test_superlab_cache.py`) — **PASS local** (SHA corrigido).
- Recibo de exemplo offline commitado.
- Anotações de melhoria futura no gate primário.

## Plano de execução (prioridade)

### 1. Cache local real de JATS (alta) — **CONCLUÍDO**
- `superlab_cache.py` expandido com `store_cache` / `load_cache`.
- Teste unitário de round-trip adicionado e **validado localmente (PASS)**.
- Documentado no SUPERLAB.md.

### 2. Observabilidade de event type (média) — PENDENTE
- Criar helper ou nota nos workflows existentes para logar explicitamente `github.event_name`.
- Atualizar recibo para incluir `event_type` quando disponível.

### 3. Integração de recibo (média/baixa) — PARCIAL
- Recibo de exemplo offline commitado (`recibo_exemplo_offline_20261103.json`).
- Flag `--receipt` nos scripts principais ainda não adicionada (próximo passo fino).

### 4. Validação final — **CONCLUÍDA (local)**
- Suite de novos testes (cache + robustez) rodada localmente: **7/7 PASS**.
- Documentação atualizada.
- Recibo de encerramento da fase pode ser gerado a qualquer momento.

## Critérios de conclusão
- Todos os itens 1-3 implementados ou explicitamente documentados como "adiados com justificativa".
- Testes offline passam (novos módulos validados).
- Nenhuma regressão nos controles fail-closed.
- Documentação atualizada.
- Branch LAB permanece isolado; nenhum merge.

## Riscos e mitigações
- Quebra de imports: testar localmente antes de commit.
- Cache em CI: garantir que `.cache/` esteja no `.gitignore` e não seja commitado.
- Workflows: alterações mínimas e reversíveis; não disparar runs pagos.

## Status atual
Itens 1 e 4 concluídos. Item 3 parcial. Item 2 pendente (adiado por não ser bloqueante). Documentação e plano atualizados. Fase de melhorias principais concluída no branch LAB.

---
*Plano atualizado em 2026-11-03 após validação local. Execução incremental e auditável.*
