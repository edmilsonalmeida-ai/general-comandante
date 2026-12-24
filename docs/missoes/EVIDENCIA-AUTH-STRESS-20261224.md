# Stress offline LabAuthority + preflight — 2026-12-24

## LabAuthority

| Caso | Resultado |
|------|-----------|
| quota 0..1 (limite 2) | GRANTED |
| quota 2 (3ª) | DENIED: local quota allowance exhausted |
| paid under cap settle 500/1000 | SETTLED |
| redispatch mesmo request_id | DENIED (no redispatch) |
| paid acima do teto residual | DENIED: budget unavailable |

## Preflight sintético (env fictício, sem rede)

Com shapes válidos de túnel, DeepSeek, OpenAI, host PG, neon flags, ledger reconciliado:
- `bootstrap_ok=true` (quando chave+LabAuthority)
- `paid_calls=0`
- `secrets_echoed=false`

## Unit
`tests.test_executor_auth_preflight` — OK

## PR
https://github.com/edmilsonalmeida-ai/general-comandante/pull/63

Não comprova live no Windows nem identidade permanente #35.
