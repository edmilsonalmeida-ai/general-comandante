# Plano de Trabalho — Conclusão do SUPERLAB L4
**Data:** 2026-11-03 | Branch: `lab/horus-caninos-supertest-l4-20261102` | Isolamento GENERAL/HÓRUS.

## Objetivo
Concluir as melhorias incrementais do SUPERLAB, elevando modularidade, rastreabilidade, robustez e reusabilidade, sem abrir chamadas pagas, sem misturar dados e sem alterar `main`.

## Itens concluídos (baseline)
- Documentação operacional consolidada (`SUPERLAB.md`).
- Módulo de privacidade extraído e integrado (`superlab_privacy.py`).
- Gerador de recibo unificado (`superlab_receipt.py`).
- Testes de robustez ampliados (`test_superlab_robustness.py`).
- Stub de cache (`superlab_cache.py`).
- Anotações de melhoria futura no gate primário.

## Plano de execução (prioridade)

### 1. Cache local real de JATS (alta)
- Expandir `superlab_cache.py` com funções funcionais: `load_cache`, `store_cache` (escreve em `.cache/`, gitignored).
- Adicionar lógica opcional em `primary_evidence_gate.py` para tentar cache antes do fetch remoto (controlado por flag).
- Documentar no SUPERLAB.md.
- Teste unitário simples de round-trip (sem rede).

### 2. Observabilidade de event type (média)
- Criar helper ou nota nos workflows existentes (`horus-l4-windows-offline-20261102.yml` e o de referências) para logar explicitamente `github.event_name` e distinguir push vs pull_request.
- Atualizar recibo para incluir `event_type` quando disponível.

### 3. Integração de recibo (média/baixa)
- Adicionar exemplo de geração de recibo no final de dry-run dos scripts principais (opcional, via flag `--receipt`).
- Commit de um recibo de exemplo gerado localmente (offline).

### 4. Validação final
- Rodar suite offline completa localmente (incluindo novos testes).
- Atualizar SUPERLAB.md e este plano com status "concluído" ou "parcial".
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

## Próximo passo imediato
Implementar o item 1 (cache funcional) e validar com teste.

---
*Plano criado para execução incremental e auditável. Atualizar status a cada etapa.*
