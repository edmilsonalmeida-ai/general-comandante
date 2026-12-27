# E → F gates (GENERAL #26 / #35)

Inactive order only. Does not authorize dispatch, spend, or OPERATIONAL_GO.

## Anchors (do not re-run as success)

| Item | Ref | Result |
|------|-----|--------|
| Credit RO | run 52105771695 | `E26_PILOT_CREDIT_VERIFIED` · `sufficient_usd_0315773=true` · `paid_usd=0` · `billing_reconciled=false` |
| T2 attempt 1 | run 52107511221 | `E26_T2_STOP HISTORY_CONFIG RECONCILE_READ_ONLY` · **zero** POST |
| History RO | run 52133943777 | `READ_ONLY_PREDICATES` · `pilot_absent=true` · `ledger_within_profile=false` · `ledger_matches_runner_cache=true` |
| GEN2 sessions | run 51989526391 | receipts 162 + historical 77 · `global_homologation=false` |
| D3 resources | run 52134222246 | `D3_RESOURCES_ONLY` · `model_known_path=false` · `runtime_verified=false` |

## E — pilot ready (blocker of paid T2)

T2 must not be re-dispatched until a **new** protected probe emits one of:

- `PILOT_READY` — pilot store present under profile, metadata verified, history_guard would pass
- `PILOT_PROVISION_REQUIRED` — explicit one-shot provision job authorized (separate workflow, attempt 1)
- `LEDGER_PROFILE_MISMATCH` — engineering must fix path contract; no paid calls

### Allowed engineering paths

**A.** Provision new pilot area under profile (NTFS explicit DACL pattern from P2 store), pin FileID; do **not** write legacy runner_cache ledger.

**B.** If policy accepts lexical runner_cache as read-only baseline, still require **new** pilot store for T2 reservations; never open legacy ledger for write.

### Forbidden

- Retry T2 on same attempt / same unbroken HISTORY_CONFIG
- Treat credit VERIFIED as billing reconciled
- Mix D3 local model provision with E26 DeepSeek pilot store

## F — SUPERTEST L4 / audit / homologation

F starts only after E paid pilot produces real receipts.

### F1 — L4 paid pilot (T2 or successor)

Preconditions:

1. `PILOT_READY`
2. Fresh credit RO (`sufficient` for planned cases) **or** residual after partial
3. Aggregate ceiling respected (mission US$2 class; T2 design already bounded)
4. `run_attempt==1`, environment `lab`, owner actor, GENERAL-LAB-WINDOWS

Accept only if stdout contains verified case counts, reservation IDs, `paid_usd`, model IDs sanitized, and `inference_calls` matching plan. STOP ⇒ reconcile RO, no blind retry.

### F2 — Independent audit

Separate identity from executor: recompute digests from public logs + Neon RO where applicable; confirm no school/clinical data; confirm ledger lines match `paid_usd`.

### F3 — Colony homologation

Requires:

- F1 PASS with real provider receipts
- F2 audit GO
- #35 learning flags only as actually proven (`semantic_learning_proven` not inferred from GEN2 technical readback)
- Explicit human `OPERATIONAL_GO` — never implied by CI green

Until then: `OPERATIONAL_GO=false` · `global_homologation=false` · `#25` blocked.

## Parallel D (#35) note

D3 CPU essay (#129) and inactive custody (#126) must not gate F financially. F is #26 provider path; D is learning/plugins path. Share only LAB_ONLY constraints and runner Idle etiquette.

`LAB_ONLY | WRITE_ESCOLAR=NO_GO | paid_usd=0 until F1 live`
