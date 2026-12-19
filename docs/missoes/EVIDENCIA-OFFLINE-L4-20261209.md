# Evidência de execução offline — GENERAL-ENG-001

**Data:** 2026-12-09  
**Branch:** `lab/general-eng-001-homologacao`  
**Ambiente:** sandbox isolado (sem secrets, sem rede de provedores)

## Resultado

```
Ran 18 tests in 0.415s

OK
```

### Cobertura

| Suite | Testes | Status |
|-------|--------|--------|
| test_budget | 3 | PASS |
| test_executor | 8 | PASS |
| test_providers | 6 | PASS |
| test_status | 1 | PASS |
| **Total** | **18** | **OK** |

### Comportamentos comprovados

1. Cinco estágios recíprocos openai↔deepseek com leitura do histórico
2. Idempotência / retomada sem redispatch
3. Timeout mantém reserva e bloqueia retry cego
4. Concorrência não duplica estágio
5. Teto agregado lido antes de qualquer chamada
6. Reserva aberta de outra missão bloqueia despacho
7. Mudança de modelo invalida transcript anterior
8. Fixture não roda em modo live
9. Ledger não é criado silenciosamente
10. Preços peak e fail-closed (chave ausente, taxa expirada, HTTP error, resposta truncada)

### Gastos

- Chamadas a provedores: **0**
- Custo USD: **0,00**
- Orçamento residual autorizado: **US$ 2,00** (menos gastos prévios comprovados pelo titular)

### Pendência para L4 live

Secrets + ledger SQLite conciliado no host `GENERAL-LAB-WINDOWS` ou Actions com secrets provisionados.

```bash
python -m general_executor --preflight
python -m general_executor --live-synthetic
```

Após recibos de provedor: comentar `HOMOLOGADO L4` na issue #26.
