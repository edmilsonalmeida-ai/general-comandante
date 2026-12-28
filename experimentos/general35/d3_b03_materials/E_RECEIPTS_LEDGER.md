# E — ledger de conciliação dos 3 recibos históricos

Contexto: #26 — `billing_reconciled=false`; suporte DeepSeek sem resposta na última consulta; credit RO sufficient ≠ extrato oficial.  
#141 RO: root `UNPROTECTED` → **NO-GO** custody/T2 até política de correção autorizada.

## Instruções (somente host / titular)

1. Exportar extrato oficial do provedor (PDF/CSV) **fora** do GitHub se contiver chaves.  
2. Preencher uma linha por recibo **sem** colar secrets.  
3. `match=yes` só com mesmo amount + timestamp ± tolerância + id de uso.  
4. Qualquer divergência → `match=no` + nota; não forçar PASS.

## Tabela (preencher no ambiente privado; aqui só o molde)

| # | receipt_id_sanitized | provider | amount_usd | ts_utc | ledger_line | extract_line | match | notes |
|---|----------------------|----------|------------|--------|-------------|--------------|-------|-------|
| 1 | _pendente_ | DeepSeek? | | | | | unknown | aguardando extrato |
| 2 | _pendente_ | | | | | | unknown | |
| 3 | _pendente_ | | | | | | unknown | |

## Campos agregados

```
billing_reconciled=false
receipts_total_usd=unknown
extract_total_usd=unknown
delta_usd=unknown
support_ticket=none|id
last_review_utc=
```

## Bloqueios derivados

- `billing_reconciled=false` ⇒ não liberar teto residual para F1.  
- ACL `UNPROTECTED` ⇒ não aplicar fixture #132 no root real.  
- Alternativa de correção: autorização específica + prova de não ampliação + reversibilidade.

`LAB_ONLY | OPERATIONAL_GO=false | paid_usd=0`
