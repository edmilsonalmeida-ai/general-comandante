# GENERAL-ENG-001 — MissionExecutor genérico + SUPERTEST L4 prep

**Branch:** `lab/mission-executor-generic-20261209`  
**Issue:** #26  
**Data:** 2026-12-09

## Objetivo
Desbloquear a execução real de agentes (GPT + DeepSeek) com orçamento controlado (US$ 2 agregado) para a missão funcional #25, sem misturar dados escolares ou HÓRUS clínico.

## O que foi implementado nesta entrega

### 1. BudgetLedger (`core/budget/ledger.py`)
- Teto configurável (padrão US$ 2.00).
- Reserva prévia de custo máximo por chamada.
- Bloqueio se preço desconhecido ou saldo insuficiente.
- Consumo com custo real + tokens.
- Liberação de reserva não utilizada.
- Idempotência por `call_id`.
- Persistência JSON em `estado/budget/`.
- Thread-safe.

### 2. MissionExecutor (`core/mission/executor.py`)
- Padrão Goku abstrato: organizar → pesquisar → debater → executar → verificar → avaliar saída.
- Checkpoints e retomada.
- Mensagens bidirecionais (info / question / contestation / delegation / review).
- Adaptadores pluggable (Protocol `ModelAdapter`).
- `StubAdapter` para testes offline (nunca chama API).
- Chamada de modelo só após reserva de orçamento.
- Bloqueio explícito quando custo real é desconhecido.
- Estado persistido em `estado/missions/`.

### 3. DI leve (`core/di/container.py`)
- Padrão reutilizado de CoordIA (apenas abstrato).

### 4. Testes offline (`tests/test_mission_executor_offline.py`)
Cobertura:
- Reserva / consumo / release / idempotência / persistência.
- Bloqueio por custo desconhecido e saldo insuficiente.
- Missão lab e saída Goku.
- Adapter inexistente.
- Stub sem rede.
- Retomada.
- Concorrência básica de reservas.

**Nenhuma chamada paga é feita pelos testes.**

## O que ainda falta para homologação L4
1. Adaptadores reais GPT e DeepSeek (com leitura de secrets existentes, ex.: `GENERAL_DEEPSEEK_API_KEY`).
2. Workflow `workflow_dispatch` dedicado (não reutilizar HÓRUS sem adaptação).
3. SUPERTEST L4 com chamadas reais independentes + contestação recíproca + recibos.
4. Revisão independente + evidência de CI.
5. Homologação explícita antes de executar #25.

## Restrições respeitadas
- Isolamento absoluto GENERAL × CoordIA × HÓRUS clínico.
- Zero dados pessoais / holerites no repositório.
- Somente casos sintéticos nos testes.
- Nenhuma despesa além do teto.
- Nenhuma simulação de resultado de chamada paga.
- Critério de conclusão permanece: execução real comprovada.

## Como rodar os testes offline
```bash
python -m unittest tests.test_mission_executor_offline -v
```

## Próximo passo recomendado
Implementar `DeepSeekAdapter` e `OpenAIAdapter` (ou equivalente) lendo apenas secrets já provisionados, com tabela de preços explícita e `estimate_max_cost` determinístico. Em seguida abrir PR e submeter ao SUPERTEST L4 controlado.
