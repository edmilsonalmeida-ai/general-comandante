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
