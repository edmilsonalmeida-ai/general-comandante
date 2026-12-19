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
O workflow manual **GENERAL-ENG-001 — verificação offline** na nuvem roda somente estes testes. Não monta o banco, não recebe credenciais e não tem modo pago.

### B. Conferir o ledger existente no host persistente
```bash
export GENERAL_SHARED_LEDGER=/caminho/persistente/general_shared_ledger.db
python -m general_executor.status "$GENERAL_SHARED_LEDGER"
```

Use o banco canônico já existente. Caso a operação esteja provisionando esse
banco pela primeira vez no disco persistente, execute:

```bash
python -m general_executor.bootstrap_ledger "$GENERAL_SHARED_LEDGER"
```

O comando só cria a estrutura sem sobrescrever nada; seu resultado
sempre diz `reconciliation_verified: false`. Um banco novo com zero não prova saldo:
gastos anteriores e reservas precisam ser conciliados antes do teste real.

### C. Preflight (sem chamada paga)
```bash
# A sessão confia apenas nas credenciais próprias do General já configuradas no host.
# Somente depois de conciliar gastos e reservas no banco canônico:
export GENERAL_LEDGER_RECONCILED=1
python -m general_executor --preflight
```

O preflight não autentica as chaves nos provedores e não faz chamadas. Confira
`fresh_run_ceiling_fits` antes de iniciar uma rodada nova.

### D. Live synthetic (SUPERTEST L4 — até 5 chamadas, dentro do teto US$2)
```bash
umask 077
python -m general_executor --live-synthetic > resultado-general.json
```
No próprio Windows/WSL do General, após o preflight. Não executar em runners efêmeros.
Conferir a sequência e o registro dos cinco recibos sem repetir consultas pagas:

```bash
python -m general_executor.audit resultado-general.json --ledger "$GENERAL_SHARED_LEDGER"
```

O verificador não prova procedência nem aprova a qualidade das respostas; revise
esses dois pontos separadamente antes de homologar.

### E. Homologação explícita
Comentar na issue #26: `HOMOLOGADO L4` + link do run + saldo residual.  
Só então executar #25 com o saldo remanescente.

## Impedimentos conhecidos e mitigação

| Impedimento | Mitigação |
|-------------|-----------|
| Credenciais | Próprias do General e acessíveis na sessão autorizada do host, não enviadas para o CI |
| CI efêmero | O modo pago e o upload do banco foram removidos; CI executa testes offline |
| Modelo inválido | Corrigido para gpt-4o-mini |
| Reinício de orçamento | `bootstrap_ledger` recusa sobrescrever ledger existente |

## Critério de conclusão
Execução real comprovada (recibos de provedor), não apenas código ou issue.  
Nenhuma despesa além de US$ 2.  
Nenhum dado escolar/clínico/pessoal no repositório.
