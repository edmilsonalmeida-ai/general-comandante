# D3 item 7 – retrospective read-only D2 verification; prospective native carry anchor
Inactive candidate only. No native execution, no new journal, no GET, no DB writes,
no owner authorization, no dispatch. Reuses exact D2 carry original_scope, fixed
Native Store/ACL/runtime and own TLS/advisory lease guard plus HostReadback.
Requires existing protected Windows native caller with independently authenticated
broker and lease. A synthetic owner approval cannot satisfy this gate.

The D2 success marker run 52085302400 provides carry chain/receipt set but did
not emit carry FileID or carry file SHA. Verify external known chain, original
D1/D2 held handles and immutable hashes, exact carry identity stored in manifest,
carried pair, 36 complete operations and full composite regrade against the
independently recorded post-D2 PG stable snapshot/267 receipt pins, 77 historical
receipts, 45 closed sessions/45 memories/26 messages/26 ACK. Independently derive
opaque legacy allowlist only through existing GEN1 read-only role scopes.
Acquire prospective carry FileID/digest under held directory and file handles,
check no extras or hot sidecars, exact runtime and security metadata, then
recheck all while under same verified lease before and after. Never imply new
file digest was retrospectively published. Future protected independent
read-only run must publish sanitized receipt only after context successfully
exits; review and pin that receipt before any D3 allocation.

A subsequent independent native sibling storage candidate should reuse the
existing fixed NTFS carry pattern in a distinct create-only area, with
source/owner/lease verified before allocation, no widening existing ACL/token,
exact live D3 approval and session witness, FILEID/sidecar/runtime gates,
pre-private rollback allocation, FULL synchronous, same connection lease,
unknown/reconcile-only on any failure and no reopening for effects. This
read-only candidate intentionally does not implement allocation or admission
authority before those prerequisites exist.

Pure unit tests use synthetic row pins and mocked regrade, no native fixture
claim. Native read-only execution, official exact commit/package pins and
independent review remain required.

Independent audit counterexample corrected: a directly constructed ReadonlyAnchor
could emit an arbitrary string in a digest field. Strict lower-case hex64
validation now denies malformed values. The receipt object alone never attests
native protected host provenance; only a successful exact protected entrypoint
and independently verified run log can support it. Obtain receipt inside
completed_scope; publish only after a clean context exit and no lease loss.
