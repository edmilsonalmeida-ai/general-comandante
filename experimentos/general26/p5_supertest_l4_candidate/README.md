# P5 SUPERTEST L4 Candidate (GPT Codex Plus Quota x DeepSeek API)

Single-run, owner-ratified LAB candidate for PR #195 (`general26-p5-supertest-l4-v3`).

## Topology & Reused Precedents
- **Single job on `GENERAL-LAB-WINDOWS`** (`[self-hosted, Windows, X64, general-lab]`, `environment: lab`, `shell: python.exe -I -B -S {0}` launching `%LOCALAPPDATA%\GENERAL\operador-venv\Scripts\python.exe -I -B -S`).
  - Keeping all 21 calls (16 scenario calls + 5 alternating dialogue turns) in one job preserves the single-connection Neon `general_p5_once` session fence after `admit_and_reserve()` atomically revokes `LOGIN` on `general_lab_p5_once`.
- **GPT side (ChatGPT Plus / Codex quota, zero API credit, zero fallback):**
  - Reuses the 2026-12-09 Windows precedent (runs `48397570082` and `48404199484`, issue #26 comment `7565701681`): `%LOCALAPPDATA%\GENERAL\tools\codex\node_modules\@openai\codex\bin\codex.js` via `node.exe`, `forced_login_method="chatgpt"`, `chatgpt_base_url="https://chatgpt.com/backend-api/"`, `--ask-for-approval never --sandbox read-only exec --json --ephemeral --ignore-user-config --skip-git-repo-check`, tools/web/plugins/hooks/MCP disabled, isolated temporary `cwd`.
  - `login status` preflight runs BEFORE Neon admission.
  - Each Codex call requires a valid UUID session ID, explicit reported model matching `CODEX_MODEL_ALLOWLIST_RE`, explicit integer input/output token usage, and zero external tool items. Any omission freezes the 50,000 µUSD reservation (`UNCERTAIN_FROZEN`) with zero retries and zero fallback to OpenAI API.
  - Marked explicitly as `gpt_billing_evidence: "QUOTA_SESSION_ONLY"`.
  - `GENERAL_LAB_P5_OPENAI_API_KEY` and `OPENAI_API_KEY` are NOT required and are explicitly refused (`OPENAI_API_KEY_FORBIDDEN`).
- **DeepSeek side (API credit, pinned tariff):**
  - Stdlib HTTPS POST with `GENERAL_LAB_P5_DEEPSEEK_API_KEY`, `deepseek-flash`, peak tariff US$0.30/1M input and US$1.20/1M output, `OUTPUT_MAX_TOKENS=500`, `INPUT_TOKEN_CEILING=9216`.
- **Neon LAB durable one-shot authority (`general_p5_once`):**
  - Reuses the P2-proven Windows signed `libpq.dll` / `psycopg` 18.7 driver (`%LOCALAPPDATA%\GENERAL-G4-SIGNED-CLIENT-18-7`, `sslmode=verify-full`, `channel_binding=require`, `gssencmode=disable`).
  - Does NOT reuse `general_p2_once`, `general_lab_p2_once`, or `GENERAL_LAB_P2_ONCE_PASSWORD`.

## Cost Bound & Custody Invariants
- `OUTPUT_MAX_TOKENS = 500` per call.
- GPT (Codex quota): 11 calls (8 scenarios + T1, T3, T5) = **0 µUSD** API cost (0 µUSD cache-write API cost).
- DeepSeek (API peak): 10 calls (8 scenarios + T2, T4) × 3,365 µUSD = **33,650 µUSD** (US$0.033650), leaving **16,350 µUSD** headroom under the **50,000 µUSD** (US$0.05) cap.
- Durable reservation stays **50,000 µUSD** intact until independent owner audit (`SETTLED_PENDING_AUDIT` / `UNCERTAIN_FROZEN` -> owner-only `owner_close_after_audit`, requiring `p_receipt_sha256 = p_evidence_sha256`).
- E-LEGACY-HOLD (**210,000 µUSD** / US$0.21) is untouched; `inventory_unresolved = true`, `known_legacy_routes_isolated = true`, `legacy_universe_closed_claimed = false`, `global_l4_declared = false`.
- Public stdout logs and public receipt artifact contain ONLY closed-vocabulary fields and SHA-256 hashes (no model free text); sanitized projections and provider/session IDs are persisted privately in Neon `general_p5_once.call_evidence`.

## Required `lab` Secrets (3 only)
1. `GENERAL_LAB_PGHOST`
2. `GENERAL_LAB_P5_ONCE_PASSWORD`
3. `GENERAL_LAB_P5_DEEPSEEK_API_KEY`

## Model identification from Codex's own session record (owner review #195 comment 8192923379)
- Upstream `codex exec --json` events carry no model: `thread.started` has only `thread_id`, `turn.completed` only `usage` (`openai/codex` `codex-rs/exec/src/exec_events.rs`). `--ephemeral` disables thread persistence (`codex-rs/core/src/session/session.rs`), so no rollout is written.
- Change: every Codex call pins the model with `--model gpt-5.5` (closed allowlist `CODEX_MODEL_ALLOWLIST = {"gpt-5.5"}`), drops `--ephemeral`, and runs with a fresh per-call `CODEX_HOME` containing only a copy of the ChatGPT `auth.json` (default Codex credential store is `CODEX_HOME/auth.json`, `codex-rs/login/src/auth/storage.rs`, `codex-rs/config/src/types.rs`). Codex then writes `CODEX_HOME/sessions/YYYY/MM/DD/rollout-<ts>-<thread_id>.jsonl`.
- Evidence: the rollout matching the `thread_id` from `thread.started`; `turn_context.model` (`TurnContextItem.model`), `session_configured.model` and `token_usage_record.model` when present; `session_meta` must identify the same thread; exactly one session and one terminal turn; malformed/unexpected JSONL events are rejected; any `model_reroute` is STOP. Required: pinned == recorded == allowlisted. Otherwise the reservation freezes (`CODEX_MODEL_UNREPORTED`, `CODEX_ROLLOUT_MISSING`, `MODEL_MISMATCH`, `CODEX_MODEL_REROUTED`, ...).
- The temporary `CODEX_HOME` is deleted after each call. If Codex refreshed/rotated the ChatGPT tokens in the copy, the refreshed `auth.json` is copied back only if the real one is unchanged. Auth contents, rollout free text and paths never reach stdout or the receipt; only the rollout SHA-256 and closed enums are kept.
- Shared code: `p5_codex_session.py` (no Neon, no DeepSeek) is used by both `p5_runner.py` and the preflight. The workflow launchers execute exactly the verified bytes of the pinned sources.

## Codex-only preflight (`mode = codex_preflight`)
- Separate job `codex_preflight_lab` on `GENERAL-LAB-WINDOWS`, `environment: lab` (owner approval), no secrets in the job. Refuses to run if any Neon/DeepSeek/OpenAI secret is present.
- Exactly ONE Codex call with the same invocation path, flags, pinned model, temporary `CODEX_HOME` and 85 s timeout; fixed synthetic prompt asking only `{"preflight":"ok"}`; no retry, no fallback.
- Output markers: `CODEX_PREFLIGHT_PASS`, `CODEX_MODEL_MISMATCH`, `CODEX_MODEL_UNREPORTED`, `CODEX_QUOTA_OR_AUTH_FAIL`, `CODEX_TIMEOUT`, `CODEX_PREFLIGHT_ANSWER_UNEXPECTED`, `CODEX_PREFLIGHT_STOP`, with hashes, model name and token counts. No Neon, no permit, no reservation.
- It proves login + one successful quota call + recorded model. It cannot prove from Codex output that the account has no paid credits or auto-recharge; the owner checks that in the ChatGPT account.
