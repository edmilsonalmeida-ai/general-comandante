# P5 SUPERTEST L4 Candidate (GPT x DeepSeek) — Durable One-Shot Authority

Candidato isolado, em `LAB_ONLY` (`OPERATIONAL_GO=false`, `GLOBAL_L4_DECLARED=false`), revisado na PR #195 para atender às auditorias do titular (comentários #26/8190600513, #26/8190901683, #195/8191077155, #195/8191150332, #195/8191716376 e #195/8191742152).

## Arquitetura de Autoridade Durável (Padrão P2, Schema/Role/Secret Próprios)
- **Não reutiliza** `general_p2_once.permit`, `general_lab_p2_once` nem `GENERAL_LAB_P2_ONCE_PASSWORD`.
- **Schema e role dedicados** em `p5_once_schema.sql` (para aplicação exclusiva pelo titular no Neon LAB `general_lab`, branch `br-floral-sound-bl5q0md3`):
  - Schema: `general_p5_once` (owner `general_lab_owner`)
  - Role: `general_lab_p5_once` (`NOLOGIN CONNECTION LIMIT 1`, privilégio mínimo: apenas `USAGE` no schema e `EXECUTE` em `admit_and_reserve`, `record_call_evidence`, `settle_run` e `mark_uncertain`, sem acesso direto a tabelas e sem credencial de owner).
  - Secret no ambiente `lab`: `GENERAL_LAB_P5_ONCE_PASSWORD` (além do `GENERAL_LAB_PGHOST` já existente e pinado por SHA-256).
  - **Criação estritamente nova**: sem `IF NOT EXISTS`/`OR REPLACE`; um preflight falha se o role ou o schema já existirem. Consultas de readback (owners, membership/ADMIN OPTION, ACL, funções) estão no fim do arquivo SQL.
  - Todas as funções são `SECURITY DEFINER`, `SET search_path = pg_catalog, pg_temp`, com referências qualificadas por schema, owner `general_lab_owner` e `EXECUTE` revogado de `PUBLIC`.
- **Reserva integral antes do primeiro POST**:
  - Antes da primeira chamada a qualquer provedor, `general_p5_once.admit_and_reserve(...)` consome atomicamente o permit singleton vinculado a `(run_id, source_sha, plan_sha256, owner_gate_sha256, envelope_sha256, hold, prior_exposure, cap, expires_at)`, grava a reserva integral de **50.000 µUSD** em `general_p5_once.reservation (status='RESERVED')` e revoga atomicamente o login do role (`ALTER ROLE general_lab_p5_once NOLOGIN PASSWORD NULL`).
  - **Fence da sessão de admissão**: a admissão grava o `backend pid` e o SHA-256 de um token aleatório (`session_fence`) devolvido só à sessão que admitiu e mantido apenas em memória pelo runner. `record_call_evidence` e `settle_run` exigem o mesmo pid e o mesmo token.
- **Reserva integral conservada até a auditoria independente**:
  - Nenhuma função executável pelo runner libera, reduz ou decrementa `reserved_micro` (CHECK `reserved_micro = 50000`).
  - Após cada chamada liquidada, `record_call_evidence(...)` grava no Neon a evidência sanitizada da chamada (ID real do provedor, modelo e tier retornados, usage, custos, hashes e projeção objetiva), sem alterar status nem reserva. Assim, uma queda antes do recibo final ainda deixa evidência auditável.
  - Ao final, `settle_run(...)` apenas registra observações: status `SETTLED_PENDING_AUDIT`, `observed_actual_micro`, `observed_unused_micro_pending_audit = 50000 - observado`, `receipt_sha256` e o recibo canônico (`evidence_canonical`). `reserved_micro` continua 50.000.
  - Qualquer interrupção vira `UNCERTAIN_FROZEN` (ou permanece `RESERVED` se o runner morrer antes), sempre com 50.000 µUSD reservados. `RESERVED`, `SETTLED_PENDING_AUDIT`, `UNCERTAIN_FROZEN` e `CLOSED_AFTER_AUDIT` bloqueiam qualquer novo dispatch.
  - **Fechamento pós-auditoria (somente titular)**: `owner_close_after_audit(audit_ref, audited_actual_micro)` só é executável por `general_lab_owner` (EXECUTE revogado de `PUBLIC` e de `general_lab_p5_once`). Registra a referência da auditoria e o custo auditado, mantém `reserved_micro = 50000` e nunca habilita novo dispatch.
  - O SQLite local em `TemporaryDirectory` faz apenas o controle fracionado dentro dessa reserva global de 50.000 µUSD.

## Escopo: 8 Cenários Sintéticos + Diálogo L4 de 5 Turnos (#44) + Verificação Determinística Independente
- **16 chamadas de cenário** (8 cenários sintéticos acordados `R01, S02, P03, D04, M05, C06, A07, E08` × 2 provedores: `gpt-6-luna` e `deepseek-flash`), sem retry, avaliadas por um **oráculo determinístico independente** (`evaluate_oracle`).
- **5 turnos de diálogo** alternado GPT × DeepSeek no mesmo run e sob a mesma reserva única, seguindo o protocolo #44 (`general_executor/connectors_l4.py`): `T1 proposta` (openai) → `T2 questionamento` (deepseek) → `T3 revisao` (openai) → `T4 contestacao` (deepseek) → `T5 sintese` (openai). Conteúdo 100% sintético (`DIALOGUE_CASE`).
  - Cada turno recebe explicitamente a saída projetada do turno anterior, seu `turn_id` e o SHA-256 dessa saída; o corpo de cada pedido é limitado a 4.096 bytes e a saída a 600 tokens.
  - Checagens determinísticas independentes (`evaluate_dialogue`): estrutura, ordem dos cinco turnos, referência de cada turno ao anterior (id + digest), contestação presente em `questionamento` e `contestacao`, e decisões finais esperadas. Cadeia quebrada ou contestação ausente → STOP com reserva congelada.
- Total: **21 chamadas** sob uma única reserva. Não declara L4 global (`global_l4_declared: false`, `operational_go: false`); a homologação permanece restrita.

## Tarifas Fixadas e Limite Superior de Custo (verificadas em 29/12/2026)
- `gpt-6-luna` (tier Standard `service_tier="default"`, `reasoning_effort="none"`, sem ferramentas/cache): US$ 0,10/1M entrada, US$ 0,50/1M saída.
- `deepseek-flash` (pico, `thinking={"type":"disabled"}`, sem ferramentas/cache): US$ 0,30/1M entrada, US$ 1,20/1M saída.
- **Teto conservador de entrada**: todo corpo de pedido ≤ 4.096 bytes; BPE por bytes não gera mais tokens que bytes, e há margem de 1.024 tokens para framing. `INPUT_TOKEN_CEILING = 2 × 4.096 + 1.024 = 9.216`; saída ≤ 600.
- Pior caso por chamada (9.216 in / 600 out): openai **1.222 µUSD**, deepseek **3.485 µUSD**.
- **Pior caso cenários (16 chamadas)**: `8 × (1.222 + 3.485)` = **37.656 µUSD**.
- **Pior caso diálogo (5 turnos: 3 openai + 2 deepseek)**: `3 × 1.222 + 2 × 3.485` = **10.636 µUSD**.
- **Pior caso total (21 chamadas)**: **48.292 µUSD** (US$ 0,048292) ≤ **50.000 µUSD** (US$ 0,05).
- Divergência na resposta (modelo diferente do exato, tier diferente de `default`, `total_tokens != input + output`, uso acima dos tetos ou custo acima da reserva da chamada) → STOP conservando a reserva integral.
- **Invariantes preservadas**:
  - Hold histórico `E-LEGACY-HOLD` de **210.000 µUSD** (US$ 0,21) permanece intocado; financiamento sai do limite residual sob o teto agregado de **2.000.000 µUSD** (US$ 2,00): `210.000 + prior_exposure + 50.000 <= 2.000.000`.
  - `inventory_unresolved = true`, rotas legadas fechadas, `policy.py` e `lab_dispatch_authority.py` intocados.
  - Validade da autorização: até `2026-12-31T04:59:00Z` (30/12/2026 23:59 America/New_York).

## Passos do Titular para Execução Única (somente após revisão e merge da PR #195)
1. Revisar e aplicar `experimentos/general26/p5_supertest_l4_candidate/p5_once_schema.sql` no Neon LAB (`general_lab`, branch `br-floral-sound-bl5q0md3`) como `general_lab_owner`; executar o readback pós-instalação.
2. Criar no ambiente `lab` os secrets exclusivos:
   - `GENERAL_LAB_P5_OPENAI_API_KEY`
   - `GENERAL_LAB_P5_DEEPSEEK_API_KEY`
   - `GENERAL_LAB_P5_ONCE_PASSWORD` (nova senha curta para `general_lab_p5_once`)
   (mantendo o `GENERAL_LAB_PGHOST` já existente).
3. Calcular `owner_gate_sha256 = compute_owner_gate_sha256(main_sha, compute_plan_sha256(), prior_exposure_micro)` e disparar o workflow uma única vez com esse gate.
4. Enquanto o job aguarda aprovação do ambiente `lab` (com `run_id` atribuído), calcular `envelope = build_authorization_envelope(run_id=..., source_sha=main_sha, owner_gate_sha256=..., openai_key_sha256=..., deepseek_key_sha256=..., prior_exposure_micro=...)`, inserir a única linha em `general_p5_once.permit` e habilitar janela curta de login em `general_lab_p5_once`.
5. Aprovar o ambiente `lab` uma única vez. `admit_and_reserve()` revoga `LOGIN` atomicamente ao reservar 50.000 µUSD.
6. Após o run, auditoria independente dos recibos (artefato e evidência durável em `general_p5_once.call_evidence`/`reservation.evidence_canonical`) e registro do custo real. A reserva de 50.000 µUSD permanece integral até essa auditoria.
7. Somente depois da auditoria, como `general_lab_owner`: `SELECT general_p5_once.owner_close_after_audit('<ref-da-auditoria>', <custo_auditado_micro>);`. Esse passo não libera novo dispatch.
