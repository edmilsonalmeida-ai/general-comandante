# P2 Journal Admission Order (LAB)

Refs #35. Follows native store proof only. Does not authorize L4 or OPERATIONAL_GO.

## Anchors (do not re-run)

| Anchor | Value |
|--------|--------|
| main SHA at store | `30262be57d5abbc27d20861acc6ec2021d640335` |
| store run | [52021846516](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/52021846516) SUCCESS |
| receipt marker | `P2_PRIVATE_STORAGE_VERIFIED` |
| `anchor_sha256` | `54dc9b81417f7cca65d590f061b3a89878075bd3d8acc956f8d5b6cc231ace4a` |
| sqlite | 3.45.1 |
| sqlite_source_sha256 | `5ec1620c08962aa105a2b63ebde608c1b2c6cae09f43ef6efa795355916ea9f8` |
| sqlite_options_sha256 | `d3e9fe67e399e64cea48a19c34a74d698f046e31ef2cafeaee5427e293bd9ec1` |
| GEN2 receipts | 162 live + 77 historical |
| flags | `live_journal=0` on store run (expected) |

## Rules

1. Never re-dispatch **GENERAL P2 private storage LAB** for the same area (attempt 1 consumed; area exists).
2. Journal file name is fixed: `p2-gen2-cycle1.sqlite` under `GENERAL-P2-35` only via `windows_area(anchor=...)`.
3. Require exclusive GEN2 host lease before `Journal.create`.
4. Never reopen an existing journal for claims.
5. No broker payload, secrets, school data, or paid providers in this step.
6. Public receipt: counts + hashes only (no fence token, no private IDs).

## Implementation checklist (next PR code)

- [ ] Workflow `workflow_dispatch` only, environment `lab`, `run_attempt==1`, owner actor, runner `general-lab`.
- [ ] Pin source blobs (store + journal + delivery modules) against `GITHUB_SHA`.
- [ ] Enter `windows_area(anchor="54dc9b81417f7cca65d590f061b3a89878075bd3d8acc956f8d5b6cc231ace4a")` (or verified live recompute if API requires run_id binding).
- [ ] Synthetic cycle fixture only OR real GEN2 lease with `lease() is True`.
- [ ] `Journal.create` once; on failure stop (no retry).
- [ ] Optional: claim one synthetic op then interrupt process; reopen RO via `inspect`; confirm pending / no silent recreate.
- [ ] Optional settle path in separate attempt only after RO proof.
- [ ] Emit `P2_JOURNAL_ADMISSION_VERIFIED` with chain digest and claimed/settled counts.

## Explicit non-goals

- semantic_learning_proven
- SUPERTEST L4
- OPERATIONAL_GO
- WRITE_ESCOLAR
- Re-enrollment / ring9 replay

`LAB_ONLY | paid_usd=0 | preserve_162_77=true | vfs=unmeasured`
