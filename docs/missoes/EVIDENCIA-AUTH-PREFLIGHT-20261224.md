# Evidência — executor auth preflight offline

**UTC:** 2026-12-24  
**Branch:** `lab/executor-auth-preflight-20261224`  
**Ambiente:** sandbox isolado (sem secrets de provedor)

```
Ran 8 tests in 1.450s
OK
```

| Teste | Resultado |
|-------|-----------|
| empty env → missing keys, lab_authority ready | PASS |
| tunnel shape READY | PASS |
| tunnel whitespace BLOCKED | PASS |
| provider key shapes | PASS |
| lab_authority offline approve/reserve/settle | PASS |
| bootstrap_ok with DeepSeek shape | PASS |
| runner Windows LAB gate | PASS |
| CLI JSON sem vazamento sk- | PASS |

Preflight real neste host:
- `lab_authority`: READY
- tunnel / openai / deepseek / neon / ledger: MISSING (esperado)
- `paid_calls`: 0
- `secrets_echoed`: false
- `bootstrap_ok`: false (sem chave no ambiente remoto)

**Próximo no GENERAL-LAB-WINDOWS:** secrets no env → preflight → probe #60 → ledger reconciliado → live cotado.
