# P5 SUPERTEST L4 Candidate (GPT Codex Plus Quota x DeepSeek API)

Single-run, owner-ratified LAB candidate for PR #195 (`general26-p5-supertest-l4-v3`).

## Topology & Reused Precedents
- **Two mutually exclusive jobs on `GENERAL-LAB-WINDOWS`** (`[self-hosted, Windows, X64, general-lab]`, `environment: lab`, `shell: python.exe -I -B -S {0}` launching `%LOCALAPPDATA%\GENERAL\operador-venv\Scripts\python.exe -I -B -S`).
  - Keeping all 21 calls (16 scenario calls + 5 alternating dialogue turns) in one job preserves the single-connection Neon `general_p5_once` session fence after `admit_and_reserve()` atomically revokes `LOGIN` on `general_lab_p5_once`.
- **GPT side (ChatGPT Plus / Codex quota, zero API credit, zero fallback):**
  - Reuses the 2026-12-09 Windows precedent (runs `48397570082` and `48404199484`, issue #26 comment `7565701681`): `%LOCALAPPDATA%\GENERAL\tools\codex\node_modules\@openai\codex\bin\codex.js` via `node.exe`, `forced_login_method="chatgpt"`, `chatgpt_base_url="https://chatgpt.com/backend-api/"`, `--ask-for-approval never --sandbox read-only exec --json --ignore-user-config --skip-git-repo-check`, tools/web/plugins/hooks/MCP disabled, isolated temporary `cwd`.
  - `login status` preflight runs BEFORE Neon admission.
  - Each Codex call requires a valid UUID session ID, an explicit reported model in CODEX_MODEL_ALLOWLIST, explicit integer input/output token usage, and zero external tool items. Any omission freezes the 50,000 µUSD reservation (UNCERTAIN_FROZEN) with zero retries and zero fallback to OpenAI API.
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

## Native Codex login and model identification
- Codex uses the user's normal login in `%USERPROFILE%\.codex`, managed exclusively by Codex. P5 does not copy, read, write back or delete Codex credentials or user files. Any other CODEX_HOME is refused. Inherited PATH is not used.
- Node is the fixed `Program Files\nodejs\node.exe` on the Windows system drive.
- Codex chooses the model and reasoning effort for each mission; P5 passes neither `--model` nor a reasoning-effort setting. The invocation keeps `--ignore-user-config`, read-only sandbox, disabled tools and a fresh temporary working directory.
- Allowed ChatGPT Plus models (catalog checked 2026-12-29 in the official Codex models documentation and `openai/codex`): `gpt-6.3-astra`, `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6.1-sol`, `gpt-6.1-terra`, `gpt-6-astra`, `gpt-6-sol`, `gpt-6-luna`. GPT-5.x models are excluded.
- The new session ID comes from stdout `thread.started`. P5 then opens read-only only that session's rollout, `sessions/YYYY/MM/DD/rollout-<local timestamp>-<thread_id>.jsonl`, under the native directory. It does not list or read other sessions. Codex itself retains the new session as normal user data.
- The model is client-observed evidence. `backend_model_attestation` remains `NOT_ATTESTED`: the backend model is not independently attested.
- A missing model stops with `CODEX_MODEL_UNREPORTED` (or a missing-rollout error); a model outside the list stops with `MODEL_NOT_ALLOWLISTED`. A reroute within the list is recorded as `model_initial`, `model_effective` and `rerouted=true` in durable evidence and stdout. A reroute outside the list stops the run.
- Codex CLI must be >= 0.177.3. An older or unknown version stops before any model call (`CODEX_CLI_TOO_OLD` / `CODEX_CLI_VERSION_UNKNOWN`).
- Current `plan_sha256`: `64d317510d587d2037a81aa2fc1b3ae78903ad7e15fab1c34f3dde3b3a5d2310`. Previous owner gates are invalid; recompute the gate for the final commit.

## Workflow launcher
Neither job uses `actions/checkout`. Both load the pinned modules from the official codeload ZIP of the exact `GITHUB_SHA`; the paid job also loads the four pinned P2 custody sources (`core/p2_windows_acl35.py`, `core/p2_windows_filesystem35.py`, `core/p2_windows_store35.py`, `experimentos/general35/g4_signed_tls_candidate/tls_probe.py`) from that same ZIP and delivers them to the child in memory, so `load_p2_custody` never reads the Windows checkout. Both jobs verify source bytes against the workflow SHA-256 pins and always enter `%LOCALAPPDATA%\GENERAL\operador-venv\Scripts\python.exe -I -B -S`, the P2 venv. The child rechecks and executes those same bytes. The paid launcher sends the three secrets over a private stdin pipe; the program consumes them and the final cleanup removes any remainder. The child environment contains only a fixed set of nonsecret variables.

## Codex-only preflight (default `mode = codex_preflight`)
- Separate job `codex_preflight_lab` on `GENERAL-LAB-WINDOWS`, `environment: lab` (owner approval), no secrets. Refuses to run if any Neon/DeepSeek/OpenAI secret is present.
- Exactly one Codex call using the same invocation path, with an 85 s timeout and a fixed synthetic prompt; no retry, no fallback, no Neon, no DeepSeek, no permit and no reservation.
- Before approval, the owner must confirm in ChatGPT that included quota remains, that there are no additional paid credits, and that auto-reload is off, and that this is the account signed in on Windows. The CLI output cannot prove those billing settings.
- `CODEX_PREFLIGHT_PASS` reports `model_initial`, `model_effective`, `rerouted`, `codex_cli_version`, `node_sha256`, `codex_js_sha256` and `python_sha256`. A preflight PASS is never a paid authorization.
- The paid job `p5_run` is enabled in the workflow and in `p5_authority.PAID_ROUTE_ENABLED` after the Codex-only preflight PASS (run `52609439998`). It still requires `mode = p5_run`, the owner gate bound to the final main commit and the preflight binary hashes, the single Neon permit, and the owner's `lab` approval.

## Transferring preflight hashes to the owner gate
1. Run the default preflight on the final main commit, only after owner approval.
2. Check that the `CODEX_PREFLIGHT_PASS` line has the same `source_sha` as that main commit. Save that line as `preflight.txt` in `experimentos/general26/p5_supertest_l4_candidate`.
3. From that directory, compute locally (no network):

```python
from pathlib import Path
import p5_authority as auth

line = Path("preflight.txt").read_text(encoding="utf-8").strip()
main_sha = "<final main commit SHA>"
recorded = auth.strict_json(line.partition(" ")[2].encode("utf-8"))
assert recorded["source_sha"] == main_sha
binaries = auth.binary_pins_from_preflight(line)
prior_exposure = 0
gate = auth.compute_owner_gate_sha256(
    main_sha, auth.compute_plan_sha256(), prior_exposure, binary_sha256=binaries
)
print(gate, binaries)
```

4. For a future paid dispatch, pass that gate as `owner_gate_sha256` and copy `node_sha256`, `codex_js_sha256` and `python_sha256` into `preflight_node_sha256`, `preflight_codex_js_sha256` and `preflight_python_sha256`. Use the same `prior_exposure_micro`.
5. Create the permit envelope with `build_authorization_envelope(..., binary_sha256=binaries)`. The runner rejects a different gate or any changed binary before connecting to Neon and before `admit_and_reserve`, and rechecks binaries during the run.

## Paid-route database controls
- Before any Neon connection, the runner reuses the P2 signed-client custody checks: enforced Windows code-integrity policy, private ACL tree, pinned manifest, EnterpriseDB signatures and locked DLLs. The four reused P2 source files are themselves pinned by SHA-256. Any failure stops before the connection.
- Immediately before every paid DeepSeek POST, the runner calls `general_p5_once.confirm_fence` in Neon. Loss of the fence freezes the full reservation.
- **SQL change requiring owner review:** `p5_once_schema.sql` adds only `general_p5_once.confirm_fence(text,text,text)`. The runner role has no table access, and no existing function could read the live fence without writing evidence. The new function is SECURITY DEFINER, owned by `general_lab_owner`, executable only by `general_lab_p5_once`, and changes no data or existing privilege. If the previous P5 schema was already installed, the owner must review a separate installation of this function; the script still creates the whole schema only from scratch.
- Disposable local PostgreSQL test (creates and removes its own cluster under `/tmp`; never uses Neon): `python -m unittest tests.test_p5_supertest_l4_postgres -v`. It is discovered by the Python unit-test CI and skips when local PostgreSQL is unavailable.
