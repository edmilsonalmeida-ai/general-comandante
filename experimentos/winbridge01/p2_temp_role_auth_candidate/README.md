# P2 temporary-role authentication only — inactive proposal

Existing-role comparator #183 real run52526392523 passed one application
connection call, TLS context verified and closed; no application SQL or
permit. The prior P2 temporary-role attempt failed before CONNECTED.
This prospective, distinct test changes only the fixed role/credential
scope to general_lab_p2_once and uses its *existing* environment secret.
It uses the same #182/#183 interpreter, signed libpq handle, CA, verify-full,
required channel binding, 15s connect, read-only startup option. No SQL,
permit use, checkpoint, reservation, key, provider, application effect
or ACL modification. It does not prove the old password was correct.
One application connect invocation, no automatic retry; psycopg can
internally try multiple DNS addresses exactly as #183 documented.

**External owner-only gate, not executable by this candidate:**

- Independently verify the existing singleton is exactly the preserved
  prior permission (its immutable id/request commitment), unconsumed,
  and expires_at <= authoritative current database clock; no job, lease,
  receipt or handoff; no new permit or mutation of the historical row.
- The role remains NOLOGIN and PASSWORD NULL until the separately
  authorized owner establishes a short bounded LOGIN validity through
  the existing credential, with the owner independently checking exact
  role scope and the expired permit before releasing environment LAB.
  Do not assume the currently stored environment secret authenticates.
  This candidate neither sets nor changes passwords or roles.
- The owner records the sanitized external gate proof commitment and
  enters its SHA256 in owner_gate_sha256. The workflow only validates
  shape and protected context; the commitment is not runtime proof of
  database state. Required owner review is non-negotiable.
- After terminal result or uncertainty, immediately independent owner
  revocation to NOLOGIN/PASSWORD NULL and read-only confirmation of
  zero effects and unchanged historical singleton. No automatic retry
  or future admission based on this test. Any drift: STOP.

No workflow in .github/workflows was created. The .example is manual-only,
requires main, exact owner, attempt1, protected LAB and actual Windows.
It forwards only PGHOST and temporary-role environment secret in the
clean child; no host role, owner, reader or recovery credentials.

Classifier uses the exact approved #183 PostgreSQL 18.7 / psycopg3.3.11
literal reason shapes, fixed role only, no raw exceptions. See #183
README for primary-source references. Source manifest retains the 23
reviewed pins from #183, adding only the new auth-only source.
