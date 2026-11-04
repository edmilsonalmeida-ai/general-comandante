# Plano de Trabalho — Conclusão do SUPERLAB L4
**Data:** 2026-11-03 | Branch: `lab/horus-caninos-supertest-l4-20261102` | Isolamento GENERAL/HÓRUS.

## Objetivo
Concluir as melhorias incrementais do SUPERLAB, elevando modularidade, rastreabilidade, robustez e reusabilidade, sem abrir chamadas pagas, sem misturar dados e sem alterar `main`.

## Itens concluídos (baseline)
- Documentação operacional consolidada (`SUPERLAB.md`).
- Módulo de privacidade extraído e integrado (`superlab_privacy.py`).
- Gerador de recibo unificado (`superlab_receipt.py`).
- Testes de robustez ampliados (`test_superlab_robustness.py`).
- **Cache local funcional** (`superlab_cache.py` + `test_superlab_cache.py`).
- Anotações de melhoria futura no gate primário.

## Plano de execução (prioridade)

### 1. Cache local real de JATS (alta) — **CONCLUÍDO**
- `superlab_cache.py` expandido com `store_cache` / `load_cache` (escreve em `.cache/`).
- Teste unitário de round-trip adicionado (`test_superlab_cache.py`).
- Integração opcional no gate primário documentada como próximo passo fino.

### 2. Observabilidade de event type (média) — PENDENTE
- Criar helper ou nota nos workflows existentes para logar explicitamente `github.event_name`.
- Atualizar recibo para incluir `event_type` quando disponível.

### 3. Integração de recibo (média/baixa) — PENDENTE
- Adicionar exemplo de geração de recibo no final de dry-run (flag `--receipt`).
- Commit de um recibo de exemplo gerado localmente (offline).

### 4. Validação final — EM ANDAMENTO
- Rodar suite offline completa localmente (incluindo novos testes).
- Atualizar SUPERLAB.md e este plano com status final.
- Gerar recibo de encerramento da fase de melhorias.

## Critérios de conclusão
- Todos os itens 1-3 implementados ou explicitamente documentados como "adiados com justificativa".
- Testes offline passam.
- Nenhuma regressão nos controles fail-closed.
- Documentação atualizada.
- Branch LAB permanece isolado; nenhum merge.

## Riscos e mitigações
- Quebra de imports: testar localmente antes de commit.
- Cache em CI: garantir que `.cache/` esteja no `.gitignore` e não seja commitado.
- Workflows: alterações mínimas e reversíveis; não disparar runs pagos.

## Status atual
Item 1 concluído. Prosseguindo para geração de recibo de exemplo e atualização de documentação.

---
*Plano atualizado em 2026-11-03. Execução incremental e auditável.*
