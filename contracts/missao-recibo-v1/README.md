# Contrato Único de Missão e Recibo v1 (`general.missao.v1` / `general.recibo.v1`)

Especificação canônica da issue **GEN-26** para o repositório `edmilsonalmeida-ai/general-comandante`, seguindo a diretriz de integração aprovada em 28/12/2026: interromper desenvolvimento redundante, reutilizar a infraestrutura já existente, manter custo zero e não ampliar privilégios.

## 1. Arquitetura de registros (sem duplicar fonte de verdade)

- **GitHub (`general-comandante`)**: registro oficial de contratos, código, workflows e recibos públicos (ex.: issue `#35`, issue `#26`).
- **Linear (`P-GEN-2`, time `GENERAL`)**: fila operacional de pendências (`GEN-21` a `GEN-27`).
- **Notion**: diário narrativo e decisões consolidadas.
- **Neon (`general-executor-lab`, branch `lab`, schema `general_colony35`)**: memória coletiva compartilhada do broker (344+ recibos preservados entre GEN1 e GEN2). Este contrato **não escreve no Neon** e **não altera** o broker existente; apenas padroniza a interface externa de missão e recibo via adaptadores.

## 2. Integrantes canônicos

Os 9 papéis oficiais registrados em `docs/missoes/role_inventory35.json` e `core/ring9_runtime.py`, mais a função reservada `horus_anubs` (`docs/estrategia/PE-01.md` e `.github/horus-bridge/command.json`):

| Grupo | Integrante (`member`) | Observação |
|---|---|---|
| Núcleo | `general`, `micelio` | Coordenação e memória coletiva |
| G4 (7 integrantes) | `forrageiras`, `engenharia`, `ciencias`, `operacoes`, `governanca`, `vigia`, `conselho` | Pilotos 7/7 concluídos em LAB (`run 52431580349` e `run 52436555886`) |
| Reservado | `horus_anubs` | Pesquisa especializada reservada (`HORUS_GENERAL_BRIDGE_V1`) |
| Lote (somente recibo) | `colonia_batch` | Recibos agregados de lote (ex.: `G4_RING6_BATCH_NATIVE_MATCH`), listando `members_completed` |

Plugins locais opcionais referenciáveis em `plugin_ref` (sem grant automático): `general-ambiente`, `general-bibliometria`, `general-ciencia`, `general-deepseek`, `general-educacao`, `general-juridico`, `general-territorio`.

> **Nota de inventário sobre HÓRUS ANUBS:** o caminho `projects/horus-anubs-plugin/sites-runtime/src/audit-bundle.js` não existe no `HEAD` atual da `main` de `general-comandante` (`001aebb`). No repositório atual, a integração HÓRUS é representada por `.github/horus-bridge/command.json` (`HORUS_GENERAL_BRIDGE_V1`) e `scripts/horus_windows_secure_install.py`.

## 3. Núcleo comum dos schemas (JSON Schema 2020-12)

### `missao.schema.json` (`general.missao.v1`)
- Identificação: `mission_id`, `correlation_id`, `member`, `plugin_ref` (opcional).
- Escopo e travas: `scope: "LAB_ONLY"`, `gates` (`OPERATIONAL_GO: false`, `WRITE_ESCOLAR: "NO_GO"`, `actor_plugin_grant`, `allow_external_api`, `allow_paid_calls`).
- Execução e orçamento: `operation`, `inputs_sha256` (64 hex), `budget` (`currency: "USD"`, `max_paid_usd`, `max_provider_calls`).
- Rastreabilidade: `issued_at_utc`, `expires_at_utc` (opcional), `references` (`github_issue`, `linear_issue`, `workflow_ref`, `source_commit_sha`, `source_package_sha256`, `workflow_sha256`).

### `recibo.schema.json` (`general.recibo.v1`)
- Identificação: `receipt_id`, `mission_id`, `member`, `members_completed` (opcional).
- Escopo e travas: `scope: "LAB_ONLY"`, `gates` (`OPERATIONAL_GO: false`, `WRITE_ESCOLAR: "NO_GO"`, `actor_plugin_grant`, `semantic_learning_proven`).
- Resultado: `verdict` (`PASS` | `STOP` | `UNCERTAIN` | `BLOCKED` | `OBSERVATION_ONLY`) e `stop_reason` (obrigatório quando `verdict` ∈ `{STOP, UNCERTAIN, BLOCKED}`; `null` caso contrário).
- Custo e tempo: `budget` (`currency: "USD"`, `paid_usd`, `provider_calls`, `cost_micro_usd` opcional) e `timestamps` (`started_at_utc`, `finished_at_utc`, `recorded_at_utc`, todos em UTC e com `started_at_utc <= finished_at_utc`).
- Execução e evidência: `run` (`run_url`, `run_id`, `job_id`, `attempt`, `commit_sha`, `runner`), `inputs_sha256`, `evidence_digests` (mapa estrito `*_sha256` -> 64 hex, mínimo 1 digest).
- Revisão: `reviewer` (`reviewed`, `independent`, `reviewer_id`, `review_ref`, `review_sha256`).
- Origem: `source_format` e `summary` (texto curto sanitizado, máximo 500 caracteres).

## 4. Proibições explícitas (segurança e isolamento)

Tanto os schemas (`additionalProperties: false`) quanto o validador offline (`validar.py`) rejeitam explicitamente:

1. **Segredos e credenciais**: chaves contendo `secret`, `token`, `password`, `api_key`, `private_key`, `cookie`, `authorization`, `credential`, `pem`, ou valores contendo prefixos como `ghp_`, `github_pat_`, `sk-`, `Bearer `, `-----BEGIN `.
2. **Artefatos SQLite e SQL bruto**: chaves como `sqlite`, `sqlite_bytes`, `db_path`, `raw_sql`, ou cabeçalho `SQLite format 3`.
3. **Extratos financeiros brutos**: chaves como `statement`, `extrato`, `bank_statement`, `billing_statement`.
4. **Dados reais pessoais, escolares ou de saúde**: chaves como `cpf`, `rg`, `aluno`, `estudante`, `turma`, `notas`, `faltas`, `dados_reais`, `pii`, `health_data`, padrões de CPF (`000.000.000-00`) e caminhos locais que exponham perfil de usuário (`C:\Users\`, `/Users/`, `/home/`).
5. **JSON ambíguo**: chaves duplicadas, `NaN` ou `Infinity`.

## 5. Tabela de mapeamento dos formatos existentes para v1 (via adaptadores)

Nenhum código legado é reescrito. Cada formato existente é convertido para `general.recibo.v1` por adaptadores puros em `validar.py`:

| Formato existente | Caminho no repositório | Adaptador em `validar.py` | Mapeamento principal para v1 |
|---|---|---|---|
| **G4 PILOT2 / RING6 (role & batch)** | `experimentos/general35/g4_pilot_v2_candidate/windows.py`, `experimentos/general35/g4_ring6_candidate/windows.py`, `#35` (`8171879592`, `8174885028`) | `adapt_g4_pilot_or_ring6` | `status` → `verdict` (`*_NATIVE_MATCH`→`PASS`, `*_STOP`→`STOP`); `role` ou `completed_roles` → `member`/`members_completed`; `paid_usd`/`provider_calls` → `budget`; `final_snapshot_sha256`, `raw_sha256`, `normalized_sha256`, `journal_*_sha256`, `review_sha256` → `evidence_digests` + `reviewer` |
| **Micélio Fontes Observation v1** | `docs/missoes/receipts/GENERAL-FONTES-MICELIO-*.json`, `core/micelio_fontes_receipt_verify.py` | `adapt_micelio_fontes_observation` | `mission` → `mission_id`; `classification: OBSERVATION_UNVERIFIED_BY_HOST` → `verdict: OBSERVATION_ONLY`; `paid_model_calls` → `budget.provider_calls`; `observations[].reported_sha256` + digest canônico → `evidence_digests`; `independent_review` → `reviewer.independent` |
| **Fontes44 Local v1** | `docs/missoes/RECIBOS-FONTES44.json` | `adapt_fontes44_local` | `missao` → `mission_id`; `status: OK` → `verdict: PASS`; `utc`/`fim_utc` → `timestamps`; `entrada_sha256` → `inputs_sha256`; `resultado_sha256`/`recibo_sha256` → `evidence_digests`; `custo_usd` (`null`→`0.0`) → `budget.paid_usd` |
| **Legacy Receipts E26 (manual & L4)** | `general_executor/legacy_receipts26.py` | `adapt_legacy_receipt26` | `mission`/`id` → `mission_id`/`receipt_id`; `request_sha256`/`prompt_sha256` → `inputs_sha256`; `cost_micro_usd` → `budget.cost_micro_usd` e `paid_usd` (`cost_micro_usd / 1e6`); digest canônico sanitizado (sem `answer` bruto) → `evidence_digests` |
| **Broker Postgres / Neon (`general_colony35`)** | `core/colony_postgres_broker.py` | Referência de leitura (não reescrever) | `role` (`general35_<papel>`) → `member`; `request_sha256` → `inputs_sha256`; `receipt_id` → `receipt_id`; `recorded_at` → `timestamps.recorded_at_utc` |
| **Journals SQLite (`d3_pilot_journal35` / `timing_journal` / `MicelioLedger`)** | `experimentos/general35/.../d3_pilot_journal35.py`, `timing_journal.py`, `core/micelio_ledger.py` | Apenas hashes exportados | Nunca exportar `.sqlite`; apenas `journal_identity_sha256` e `journal_chain_sha256` em `evidence_digests` |
| **Bridge HÓRUS (`HORUS_GENERAL_BRIDGE_V1`)** | `.github/horus-bridge/command.json` | Mapeia para `missao.schema.json` | `member: "horus_anubs"`, `operation`, `allow_external_api`, `scope: "LAB_ONLY"`, `WRITE_ESCOLAR: "NO_GO"` |
| **Sonda de Crédito E26** | `experimentos/general26/pilot_credit_candidate/core/e26_pilot_credit.py` | `source_format: e26_pilot_credit_v1` | `inference_calls + purchase_calls` → `budget.provider_calls`; `paid_usd` → `budget.paid_usd`; `operational_go` → `gates.OPERATIONAL_GO` |

## 6. Uso do validador offline (Python 3 stdlib, sem rede)

```bash
# Validar um arquivo de missão ou recibo v1
python3 contracts/missao-recibo-v1/validar.py --kind missao caminho/missao.json
python3 contracts/missao-recibo-v1/validar.py --kind recibo caminho/recibo.json

# Adaptar e validar um recibo existente (ex.: Micélio Fontes)
python3 contracts/missao-recibo-v1/validar.py --adapt micelio_fontes docs/missoes/receipts/GENERAL-FONTES-MICELIO-20261225-C9.json

# Rodar a suíte de testes
python3 -m unittest tests/test_contrato_missao_recibo_v1.py -v
```
