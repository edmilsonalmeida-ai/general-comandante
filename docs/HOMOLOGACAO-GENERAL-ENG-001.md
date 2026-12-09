# Homologação GENERAL-ENG-001 — consolidação #27 + #28

**Branch:** `lab/general-eng-001-homologacao`  
**Data:** 2026-12-09  
**Autorização:** titular (“autorizo tudo” + missão prioritária de homologação)

## Decisão de consolidação

| Origem | O que foi aproveitado |
|--------|------------------------|
| PR #27 | `general_executor` completo: 5 turnos GPT↔DeepSeek, ledger SQLite, retomada, idempotência, testes offline PASS |
| PR #28 | Workflow `workflow_dispatch`, adaptadores com preços peak, runner controlado |
| Correção | Modelo `gpt-6-luna` (não público) → `gpt-4o-mini` real; bootstrap de ledger que **não reinicia** gasto |

## O que o SUPERTEST L4 comprova (quando live passa)

1. Comunicação bidirecional: 5 estágios alternados openai/deepseek com histórico.
2. Contestação e delegação: cada turno lê o anterior.
3. Retomada: reexecução devolve os mesmos recibos sem nova cobrança.
4. Orçamento: reserva preventiva em micro-USD, bloqueio se saldo insuficiente ou reserva aberta.
5. Isolamento: caso 100% sintético (Município Ipê Azul / LAB-01).

## Como homologar (ordem)

### A. Offline (sempre)
```bash
python -m unittest discover -s general_executor -p 'test_*.py' -v
```
Ou Actions: workflow **GENERAL-ENG-001 Homologação L4** → mode=`offline`.

### B. Bootstrap do ledger (uma vez, host persistente)
```bash
python -m general_executor.bootstrap_ledger /caminho/persistente/general_shared_ledger.db
export GENERAL_SHARED_LEDGER=/caminho/persistente/general_shared_ledger.db
# Após conciliar qualquer gasto prévio com os provedores:
export GENERAL_LEDGER_RECONCILED=1
```

### C. Preflight (sem chamada paga)
```bash
export OPENAI_API_KEY=...
export DEEPSEEK_API_KEY=...   # ou GENERAL_DEEPSEEK_API_KEY
python -m general_executor --preflight
```

### D. Live synthetic (SUPERTEST L4 — até 5 chamadas, dentro do teto US$2)
```bash
python -m general_executor --live-synthetic
```
Revisar os 5 recibos (id, model, tokens, cost_micro_usd, texto).

### E. Homologação explícita
Comentar na issue #26: `HOMOLOGADO L4` + link do run + saldo residual.  
Só então executar #25 com o saldo remanescente.

## Impedimentos conhecidos e mitigação

| Impedimento | Mitigação |
|-------------|-----------|
| Secrets no GitHub Actions | Já mapeados: `OPENAI_API_KEY`, `GENERAL_DEEPSEEK_API_KEY` |
| Ledger efêmero no ubuntu-latest | Live de homologação definitiva deve rodar no host Windows/WSL com disco persistente |
| Modelo inválido | Corrigido para gpt-4o-mini |
| Reinício de orçamento | `bootstrap_ledger` recusa sobrescrever ledger existente |

## Critério de conclusão
Execução real comprovada (recibos de provedor), não apenas código ou issue.  
Nenhuma despesa além de US$ 2.  
Nenhum dado escolar/clínico/pessoal no repositório.
