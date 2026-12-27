# Obstáculos F (custódia financeira) e D (compreensão)

Inactive order. Does not authorize host ACL mutation, paid calls, or OPERATIONAL_GO.

## F — Windows rejects financial custody; do not open the ledger

### Facts already proven

| Run | Result |
|-----|--------|
| 52135809596 | custody RO → STOP (condensed) |
| 52137312596 | stage RO → `failed_stage=CACHE_RUNNER`, `native_reason=STORE_ANCESTOR_LOCAL`, paid=0 |
| credit RO 52105771695 | sufficient for pilot design; not billing reconciled |
| T2 52107511221 | HISTORY_CONFIG / pilot_absent; zero POST |

### Forbidden shortcut

Any alternative that lets **untrusted SIDs** keep `FILE_WRITE_DATA` / `FILE_APPEND_DATA` / `DELETE` / generic write on the ledger parent or file is rejected. That is exactly how a third party could append spend rows. Custody must remain fail-closed until the DACL matches the guard.

### Safe path (current)

1. **Classify install vs profile** (`ancestor_opts`): runner tree is `ANCESTOR_PARENT`, not `ANCESTOR_LOCAL`. Profile stays strict. Masks for strangers remain `ANCESTOR_READ` (+0x04 on non-local). See branch `lab/e26-cache-runner-ancestor-20261227`.
2. **Disposable ACL proof only** — PR #132 (`lab/e26-acl-restrictive-fixture-20261227`):
   - GitHub-hosted Windows, synthetic dir under `RUNNER_TEMP`
   - Restrictive mask delta, refuse ambiguous ACE shapes, binary equality of children, rollback
   - **No** GENERAL-LAB-WINDOWS, no real ledger, no credentials
3. **Fix representation delta offline** before host:
   - ControlFlags / DACL protected bit (`0x9004` expected in fixture)
   - ACE type/flags/mask binary form vs `Get-Acl` / `RawSecurityDescriptor` round-trip
   - Inherited vs explicit; refuse OICI on untrusted grants
   - One exact offender ACE only (`MULTIPLE_OFFENDERS` is STOP)
4. **Host only after** independent review of #132 CI success **and** representation match:
   - Operator identity, exclusive idle window
   - Review actual DACL on runner install path; apply **restrictive** delta only if shape matches fixture semantics
   - Re-run stage custody RO (attempt 1) → expect `CACHE_CUSTODY_READ_ONLY_MATCH` or new enum, never blind retry
5. Then `PILOT_READY` / provision pilot store under profile → T2 → F1.

### Explicit non-goals for F engineering

- Do not rewrite ledger format to “bypass” ACL
- Do not mark credit VERIFIED as homologation
- Do not merge #132 workflow into operational main as a live mutator

## D — execution ≠ comprehension

### Facts

CPU essay #129: engines ran; quality failed novel items (e.g. Qwen2.5 novel 0/4 decisions, 0/1 calc; Qwen3 format collapse). `semantic_learning_proven=false`.

### Bar for individual learning (D3)

Comprehension is proven only when **all** hold:

1. **Held-out set** — items never used in prompt engineering or development scoring; published hashes of stems before model sees them.
2. **Blind scoring** — answers scored without model identity; binary or rubric fixed in advance.
3. **Minimums** (LAB proposal, adjustable only with recorded rationale):
   - Format-valid rate ≥ 0.9 on held-out
   - Decision accuracy ≥ 0.75 on held-out decisions
   - Numeric pairs exact match ≥ 0.5 (or explicit harder bar if domain requires)
4. **No credit for** mere process survival, cgroup green, or development-set scores alone.
5. **Attribution** — if format and model confounded, declare inconclusive; do not PASS.

### Paths

| Path | When |
|------|------|
| A. Stronger **local** model (still offline disposable) | Only if held-out bar met; still not production |
| B. **Provider** models (GPT/DeepSeek) under existing LAB sessions + budget | Preferred for D3 “real model” claim; receipts required |
| C. **BLOCKED** | If neither A nor B available; record and do not imply learning |

Plugins (seven members, authenticated receipts) remain host/broker-gated; offline candidates (#126) do not substitute live receipts.

## Homologation

Global homologation waits on **real** F1 receipts + D bar (or explicit D BLOCKED with scope) + independent audit + human `OPERATIONAL_GO`. More generic authorization does not move the needle.

`LAB_ONLY | OPERATIONAL_GO=false | WRITE_ESCOLAR=NO_GO | paid_usd=0`
