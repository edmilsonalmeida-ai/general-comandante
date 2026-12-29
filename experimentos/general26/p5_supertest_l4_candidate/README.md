# GENERAL P5 — SUPERTEST L4 (GPT × DeepSeek)

## Decisão de desenho
Optamos por um **novo workflow** (`.github/workflows/general26-p5-supertest-l4-lab.yml`) e um **pacote candidato fino e isolado** (`experimentos/general26/p5_supertest_l4_candidate/`), sem parametrizar nem alterar o piloto T2 (`general26-l4-pilot-t2-lab.yml` / `pilot8_*`).

Motivos:
1. O piloto T2 está acoplado ao runner Windows (`GENERAL-LAB-WINDOWS`), à credencial DPAPI histórica (`e26_pilot_credit.protected_key`), ao ledger histórico Windows e a 8 cenários exclusivos do DeepSeek, além de ter pins verificados por testes existentes.
2. A ratificação do titular (`issue #26#issuecomment-8190600513`) exige **chaves novas e exclusivas** nos secrets do ambiente `lab`, **ambos os provedores** (`gpt-6-luna` × `deepseek-flash`), execução única em `LAB_ONLY` com `OPERATIONAL_GO=false`, e preservação intacta dos recibos `E-LEGACY-HOLD`, do ledger histórico e do hold de US$ 0,21.
3. Rodar em `ubuntu-24.04` (GitHub-hosted) com Python stdlib puro (zero dependências externas) isola completamente a execução da credencial DPAPI histórica e dos arquivos legados no host Windows.

## Relação com os gates existentes
- `general_executor/lab_dispatch_authority.py`: **intocado** (continua recusando grants pagos enquanto `legacy_held != 0`). A P5 é um caminho separado, revisado e ratificado explicitamente pelo titular no comentário `#8190600513`.
- `experimentos/general26/prospective_hold_candidate/policy.py`: **intocado** (`CANARY_LIMIT_MICRO = 10_000` permanece inalterado globalmente). A exceção ao limite de canário de US$ 0,01 aplica-se **exclusivamente** a esta execução ratificada, com teto de US$ 0,05 (`50_000 µUSD`) e validade até `2026-12-30T23:59 America/New_York` (`2026-12-31T04:59:00Z`).
- **Hold histórico de US$ 0,21 (`210_000 µUSD`)** (ratificação `#8190600513` + correção do titular `#8190901683`): **permanece reservado e intocado — não é consumido, decrementado nem usado como fonte de fundos**. O teto de US$ 0,05 (`50_000 µUSD`) desta execução sai do **limite residual**, dentro do teto agregado de US$ 2,00 (`hold + já gasto + esta execução <= 2_000_000 µUSD`; `210_000 + 50_000 = 260_000 <= 2_000_000 µUSD`).

## Secrets exclusivos no ambiente `lab`
- `GENERAL_LAB_P5_OPENAI_API_KEY`
- `GENERAL_LAB_P5_DEEPSEEK_API_KEY`

## Tarifas oficiais fixadas (verificadas em 2026-12-29)
| Provedor | Modelo | Endpoint oficial | Entrada (1M) | Saída (1M) | Fonte |
| --- | --- | --- | --- | --- | --- |
| OpenAI | `gpt-6-luna` | `https://api.openai.com/v1/chat/completions` | US$ 0,10 | US$ 0,50 | https://developers.openai.com/api/docs/models/gpt-6-luna |
| DeepSeek | `deepseek-flash` | `https://api.deepseek.com/chat/completions` | US$ 0,30 (pico) | US$ 1,20 (pico) | https://api-docs.deepseek.com/quick_start/pricing/ |

*(DeepSeek fixado pela tarifa conservadora de pico / cache-miss para nunca subestimar o custo real.)*

## Isolamento prospectivo e rotas legadas fechadas (#141)
- As rotas de escrita legadas estão fechadas. A P5 é uma **autoridade prospectiva isolada** com chaves exclusivas novas, reserva SQLite própria e recibo próprio (`p5_supertest_l4_receipt.json` via artefato), sem ler nem escrever a pasta de cache legado nem `ledger.jsonl` / `resources.json` (custódia comprovadamente insegura, #141).
- O recibo mantém explicitamente `inventory_unresolved: true`, `per_receipt_legacy_attribution_claimed: false`, `global_inventory_claimed: false` e `daily_aggregate_reconciliation_only: true`: apenas a reconciliação agregada diária conta como provada.
