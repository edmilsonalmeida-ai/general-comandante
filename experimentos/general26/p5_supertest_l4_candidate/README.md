# P5 SUPERTEST L4 Candidate (GPT x DeepSeek) — Durable One-Shot Authority

Candidato isolado, em `LAB_ONLY` (`OPERATIONAL_GO=false`, `GLOBAL_L4_DECLARED=false`), revisado na PR #195 para atender integralmente às auditorias do titular (comentários #26/8190600513, #26/8190901683, #195/8191077155 e #195/8191150332).

## Arquitetura de Autoridade Durável (Padrão P2, Schema/Role/Secret Próprios)
- **Não reutiliza** `general_p2_once.permit`, `general_lab_p2_once` nem `GENERAL_LAB_P2_ONCE_PASSWORD`.
- **Schema e role dedicados** em `p5_once_schema.sql` (para aplicação exclusiva pelo titular no Neon LAB `general_lab`, branch `br-floral-sound-bl5q0md3`):
  - Schema: `general_p5_once` (owner `general_lab_owner`)
  - Role: `general_lab_p5_once` (`NOLOGIN CONNECTION LIMIT 1`, privilégio mínimo: apenas `USAGE` no schema e `EXECUTE` em `admit_and_reserve`, `settle_run` e `mark_uncertain`, sem acesso direto a tabelas e sem credencial de owner).
  - Secret no ambiente `lab`: `GENERAL_LAB_P5_ONCE_PASSWORD` (além do `GENERAL_LAB_PGHOST` já existente e pinado por SHA-256).
- **Reserva integral antes do primeiro POST**:
  - Antes da primeira chamada a qualquer provedor, `general_p5_once.admit_and_reserve(...)` consome atomicamente o permit singleton vinculado a `(run_id, source_sha, plan_sha256, owner_gate_sha256, envelope_sha256, hold, prior_exposure, cap, expires_at)`, grava a reserva integral de **50.000 µUSD** em `general_p5_once.reservation (status='RESERVED')` e revoga atomicamente o login do role (`ALTER ROLE general_lab_p5_once NOLOGIN PASSWORD NULL`).
  - Se o runner for interrompido ou falhar após qualquer POST, a reserva de 50.000 µUSD permanece preservada (`UNCERTAIN_FROZEN` ou `RESERVED`) no Neon e **nenhum novo dispatch consegue gastar novamente** até conciliação independente do titular.
  - O SQLite local em `TemporaryDirectory` faz apenas o controle fracionado dentro dessa reserva global de 50.000 µUSD.
  - Ao final das 16 chamadas, `general_p5_once.settle_run(...)` liquida o gasto real autenticado e registra `unused_micro = 50000 - actual_micro`.

## Escopo: 8 Cenários Sintéticos Acordados + Oráculo Determinístico Independente
- Reutiliza exatamente os **8 cenários sintéticos** acordados (`R01, S02, P03, D04, M05, C06, A07, E08`) — 100% sintéticos, sem dados reais clínicos, genômicos ou de estudantes.
- **16 chamadas independentes** (8 cenários × 2 provedores: `gpt-6-luna` e `deepseek-flash`), sem retry.
- Cada resposta liquidada é verificada por um **oráculo determinístico independente** (`evaluate_oracle`), sem depender de acordo mútuo entre modelos.
- Não declara L4 global automaticamente (`global_l4_declared: false`, `operational_go: false`).

## Tarifas Fixadas e Limite Superior de Custo (verificadas em 29/12/2026)
- `gpt-6-luna` (tier Standard `service_tier="default"`, `reasoning_effort="none"`, sem ferramentas/cache): US$ 0,10/1M entrada, US$ 0,50/1M saída. Pior caso por chamada (4.000 in / 600 out): **700 µUSD**.
- `deepseek-flash` (pico, `thinking={"type":"disabled"}`, sem ferramentas/cache): US$ 0,30/1M entrada, US$ 1,20/1M saída. Pior caso por chamada (4.000 in / 600 out): **1.920 µUSD**.
- **Pior caso total (16 chamadas)**: `8 × (700 + 1.920)` = **20.960 µUSD** (US$ 0,020960) ≤ **50.000 µUSD** (US$ 0,05).
- **Invariantes preservadas**:
  - Hold histórico `E-LEGACY-HOLD` de **210.000 µUSD** (US$ 0,21) permanece intocado; financiamento sai do limite residual sob o teto agregado de **2.000.000 µUSD** (US$ 2,00): `210.000 + prior_exposure + 50.000 <= 2.000.000`.
  - `inventory_unresolved = true`, rotas legadas fechadas, `policy.py` e `lab_dispatch_authority.py` intocados.
  - Validade da autorização: até `2026-12-31T04:59:00Z` (30/12/2026 23:59 America/New_York).

## Passos do Titular para Execução Única (somente após revisão e merge da PR #195)
1. Aplicar `experimentos/general26/p5_supertest_l4_candidate/p5_once_schema.sql` no Neon LAB (`general_lab`, branch `br-floral-sound-bl5q0md3`) como `general_lab_owner`.
2. Criar no ambiente `lab` os secrets exclusivos:
   - `GENERAL_LAB_P5_OPENAI_API_KEY`
   - `GENERAL_LAB_P5_DEEPSEEK_API_KEY`
   - `GENERAL_LAB_P5_ONCE_PASSWORD` (nova senha curta para `general_lab_p5_once`)
   (mantendo o `GENERAL_LAB_PGHOST` já existente).
3. Calcular `owner_gate_sha256 = compute_owner_gate_sha256(main_sha, compute_plan_sha256(), prior_exposure_micro)` e disparar o workflow uma única vez com esse gate.
4. Enquanto o job aguarda aprovação do ambiente `lab` (com `run_id` atribuído), calcular `envelope = build_authorization_envelope(run_id=..., source_sha=main_sha, owner_gate_sha256=..., openai_key_sha256=..., deepseek_key_sha256=..., prior_exposure_micro=...)`, inserir a única linha em `general_p5_once.permit` e habilitar janela curta de login em `general_lab_p5_once`.
5. Aprovar o ambiente `lab` uma única vez. `admit_and_reserve()` revoga `LOGIN` atomicamente ao reservar 50.000 µUSD.
6. No terminal, auditar o recibo e reconciliar o saldo não utilizado (`unused_micro`) em `general_p5_once.reservation`.
