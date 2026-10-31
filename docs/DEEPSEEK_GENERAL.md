# DeepSeek no GENERAL

Integração do GENERAL com a API DeepSeek (formato OpenAI, `https://api.deepseek.com/chat/completions`).
Escopo **exclusivo do GENERAL**: chave própria, orçamento próprio, sem dados, chaves ou fluxos do CoordIA.

## Componentes
- `scripts/general_deepseek.py` — cliente com timeout (90 s), uma única tentativa (sem retentativas cegas), teto de `max_tokens` (4096), verificação de saldo antes da chamada, guarda de orçamento e recibo JSON.
- `.github/workflows/general-deepseek.yml` — execução manual (`workflow_dispatch`) que publica o recibo como artefato.
- `tests/test_general_deepseek.py` — testes offline com HTTP simulado (não usam chave nem rede).

## Chave
- Secret do repositório: `DEEPSEEK_API_KEY` (Settings → Secrets and variables → Actions).
- Chave nova, dedicada ao GENERAL. Nunca colar a chave em arquivos, issues, PRs ou logs.
- Localmente: definir a variável de ambiente `DEEPSEEK_API_KEY` na sessão.

## Como usar
**GitHub Actions:** Actions → *GENERAL DeepSeek (manual, orçamento US$ 5/mês)* → *Run workflow*. Informar `prompt` **ou** `prompt_file` (caminho no repositório), `max_tokens`, modelo e runner. Ao final, baixar o artefato `general-deepseek-recibo-<run_id>` (recibo + resposta).

> O workflow só aparece na aba Actions depois que este arquivo estiver na branch `main`.

**Local:**
```
python scripts/general_deepseek.py --prompt "Resuma o capítulo 2" --max-tokens 800
python scripts/general_deepseek.py --prompt-file rascunho.md --max-tokens 2000 --model deepseek-v4-pro
```

## Orçamento
| Limite | Valor | Onde |
| --- | --- | --- |
| Orçamento mensal | US$ 5,00 | `GENERAL_DEEPSEEK_MONTHLY_BUDGET_USD` |
| Teto por execução (pior caso) | US$ 0,25 | `GENERAL_DEEPSEEK_PER_RUN_CAP_USD` |
| `max_tokens` por chamada | 4096 | `MAX_TOKENS_CEILING` |
| Saldo mínimo para chamar | US$ 0,50 | `MIN_BALANCE_USD` |

Antes de cada chamada o script soma os recibos do mês na razão `.general_deepseek/ledger.jsonl` e bloqueia se *gasto do mês + pior caso da chamada* passar de US$ 5. No Actions a razão é preservada entre execuções via cache mensal (melhor esforço); por isso há também o teto por execução. O custo é estimado pela tabela de **pico** (conservadora) de https://api-docs.deepseek.com/quick_start/pricing. Recomenda-se também acompanhar o saldo no painel da DeepSeek.

## Recibo
JSON com: modelo, `response_id`, tokens (entrada, cache, saída, total), custo estimado, data/hora UTC, saldo antes da chamada e hashes SHA-256 do prompt e da resposta. O recibo **não** contém o texto do prompt nem a chave.

## Privacidade
O titular autorizou o envio de conteúdo pessoal do GENERAL (ex.: material do doutorado) à DeepSeek. O script bloqueia prompts que contenham padrões de chaves/tokens, chaves privadas ou menção ao CoordIA. Não enviar senhas, documentos de terceiros ou dados institucionais.

## Runner
O CI GitHub-hosted (`ubuntu-*`) deste repositório tem terminado em ~2 s com `runner_id=0` (job nunca atribuído a um runner — ver PR #10). Por isso o padrão é o runner self-hosted `GENERAL-LAB-WINDOWS` (fail closed com qualquer outro nome). A opção `ubuntu-latest` fica disponível para quando as Actions hospedadas forem liberadas (Settings → Actions → General e cobrança/minutos da conta).
