# Inactive D3 native NTFS storage/fixture journal seam

Actual read-only preflight run 52102412847/job161106219510 pin:
carry file SHA256 f99b8d86601d9f146268b3aa59ac6f141ee273ac73892ca6c3cc205b0bc71e73
and FileID digest 631fcfe0768e5e0299cd3e214ec73a390503c722acc4dc049e3d51a06ad31205.
Existing D1/D2/B/C/carry read-only anchor and 267/77 snapshot pins preserved.

Production allocation is deliberately denied before any D3 creation. The exact
native owner/job approval, independently authenticated per-task actor sessions,
and durable incremental PG admission contract are still absent. Existing
synthetic Review/ReviewJournal must never be used as native authorization.
The reserved future production area is GENERAL-P2-35-D3-PUBLIC-REVIEW;
no callable route creates it. Do not rerun the existing read-only preflight
merely to discover this known gate.

The independently testable hosted disposable NTFS storage primitive uses
GENERAL-P2-35-D3-REVIEW-FIXTURE, a separate fixed sibling, no path argument,
existing private Native Store/ACL and exact SQLite runtime, CREATE_NEW,
pre-private rollback verification, FULL synchronous, no hot files, no reopening
writer. The same existing fixture-only claim/settle semantics operate on the
new adapter; both nonces and state-set digest remain unchanged. Each failure
stops; committed PENDING remains unknown and cannot be retried. Read-only
inspection does not allocate or alter a journal. The fixture still requires
native disposable hosted execution before claiming Windows filesystem proof.

Current test scope is in-memory/offline adapter semantics. No NTFS, provider,
native trust, DB, GitHub write, actual approval, dispatch or live changes.
A future protected actual writer must hold a file-only exact carry pin scope
under the same authenticated lease, and validate the changing PG incremental
snapshot before/after each effect. completed_scope checks exact unchanged
267/77 snapshot on exit and cannot surround real D3 new session/reservation
writes. Do not loosen that read-only preflight.
