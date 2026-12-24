# Autenticação do executor — preflight unificado

**Branch LAB:** `lab/executor-auth-preflight-20261224`  
**Objetivo:** estabelecer e diagnosticar autenticação do executor **reutilizando** a infraestrutura já construída, sem novo cofre, sem eco de segredos e sem chamada paga.

## Planos de autenticação já existentes

| Plano | Origem | O que prova |
|-------|--------|-------------|
| **LabAuthority** | `general_executor/lab_dispatch_authority.py` (#26) | Aprovação vinculada a digest, reserva e settle offline |
| **Túnel privado OpenAI** | PR #60 / `scripts/general_fontes_tunnel_check.py` | Credencial restrita + `tunnels get` no GENERAL-LAB-WINDOWS |
| **Broker Ed25519** | `core/colony_postgres_broker.py` (#35) | Request assinado, seal, sessão, recibo |
| **Neon read-only** | `postgres_actions_preflight.py` | Flags + role `general_ci_probe` |
| **Ledger compartilhado** | `GENERAL_SHARED_LEDGER` + `GENERAL_LEDGER_RECONCILED=1` | Teto e conciliação antes de live |

## Comando

```bash
# Diagnóstico (qualquer host) — não falha CI só por secrets ausentes
python -m general_executor.executor_auth_preflight

# Gate rígido de runner (só no Windows LAB)
python -m general_executor.executor_auth_preflight --require-windows-lab

# Testes offline
python -m unittest tests.test_executor_auth_preflight -v
```

Saída JSON: `READY` / `MISSING` / `BLOCKED` por plano, `bootstrap_ok`, `next_actions`. **Nunca** imprime valores de chave.

## Sequência operacional recomendada (host confiável)

1. **Offline** — `unittest` + `executor_auth_preflight` → `lab_authority=READY`.
2. **Túnel (opcional mas preferencial para Fontes)** — secrets no environment `general-fontes-tunnel-lab`; Actions workflow do PR #60 (`prepare` sem chave, depois `probe` com chave).
3. **Provedores** — `GENERAL_DEEPSEEK_API_KEY` / `GENERAL_OPENAI_API_KEY` só no runner/host; preflight só valida forma.
4. **Ledger** — bootstrap uma vez; `GENERAL_LEDGER_RECONCILED=1` após conciliar gastos reais.
5. **Live** — somente com `bootstrap_ok` + aprovação LabAuthority + saldo; sem redispatch de resultado incerto.

## O que este módulo **não** faz

- Não grava secrets no Git.
- Não inicia daemon MCP nem polling de túnel.
- Não chama API paga.
- Não substitui identidades permanentes do broker (#35) — identidades temporárias cross-runner já foram provadas; permanentes seguem NO-GO até gate próprio.

## Critério de “autenticação estabelecida” (LAB)

- [x] Preflight offline com LabAuthority
- [ ] Probe de túnel PASS no GENERAL-LAB-WINDOWS (PR #60)
- [ ] Pelo menos um provedor com forma de chave READY no host
- [ ] Ledger reconciliado no host persistente
- [ ] Um despacho cotado (quota Codex) ou pago com recibo, após os itens acima
