# Matriz de autenticação do executor — integração 2026-12-24

## Estado dos planos

| Plano | Artefato | Gate live | Offline preflight |
|-------|----------|-----------|-------------------|
| Despacho / orçamento | `lab_dispatch_authority.LabAuthority` | Ledger reconciliado | **READY** (fixture) |
| Túnel OpenAI restrito | workflow `general-fontes-tunnel-lab-check` | **#60 MERGED** · env `general-fontes-tunnel-lab` · runner GENERAL-LAB-WINDOWS | shape only |
| Host Postgres restrito | workflow `general35-host-auth-lab` | **PR #61** · role `general35_host` · TLS verify-full | shape only |
| Neon probe legado | `postgres_actions_preflight` | `GENERAL_NEON_PREFLIGHT_ALLOWED=yes` | shape + flag |
| Provedores LLM | env host | chave no runner, LabAuthority antes do POST | shape only |
| Ledger compartilhado | SQLite path | `GENERAL_LEDGER_RECONCILED=1` | flag only |
| Broker identidades permanentes | `colony_postgres_broker` | **NO-GO** (#35) | — |

## CLI unificada

```bash
python -m general_executor auth
python -m general_executor auth --require-windows-lab
python -m unittest tests.test_executor_auth_preflight -v
```

## Ordem de integração no host

1. Offline tests + `auth` → `lab_authority=READY`
2. Dispatch **#60** (túnel) no Windows self-hosted
3. Merge + dispatch **#61** (host PG) se ainda aberto
4. Chaves DeepSeek/OpenAI só no host
5. Ledger bootstrap + reconcile
6. Um despacho **cotado** (quota) ou **pago** com recibo — nunca sem LabAuthority

## Isolamento

GENERAL ≠ CoordIA ≠ HÓRUS. Não reutilizar credenciais clínicas/escolares.
