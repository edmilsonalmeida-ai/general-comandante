# Independent direct TCP auth-only comparator (inactive)

After 52534668498 again stopped before CONNECT_RETURNED despite exact
role validity and synchronized password, a separate environment can
help discriminate Windows/runtime/secret transport from direct Neon
endpoint authentication. Existing-role Windows comparator #183 PASS
and actual pooled temporary-role proof do NOT prove direct TCP auth
for the temporary role. No existing protected Linux auth-only workflow:
the cloud recovery job requires a real first lease and more secrets.

This candidate uses a disposable standard GitHub-hosted Ubuntu runner
in the public repo, Python3.11, the same four exact pure Python wheels
previously verified for #155 (pinned direct URLs and SHA256; installed
with no dependencies before any LAB credentials are injected), actual
system libpq>=16 with trusted root-owned mapping and verify-full,
channel_binding=require, sslrootcert=system with fixed certifi CA.
The same #190 auth_only.py exact bytes supply role, direct host hash,
one application connection, read-only startup, close, and the finite
classifier. No application SQL, permit, reserve, key or provider action.
Different OS/system libpq is intentional; do not claim identical
Windows runtime or one physical socket (one API invocation; psycopg
may internally try resolved addresses). PostgreSQL 16 documentation
confirms sslrootcert=system: https://www.postgresql.org/docs/16/libpq-connect.html.

**External owner gate:** separate explicit authorization is required;
preserve exact expired/unconsumed singleton and zero queue/lease/
receipt/handoff, no new permit. Independently verify role scoped short
LOGIN/credential validity after configuration applies, provide a
nonzero sanitized owner gate commitment. Its shape is not evidence
of DB state. Only approved existing PGHOST + temporary password env
secret enter isolated Python step. No other credential or password
printed/passed to shell. Immediately owner-revoke after terminal or
uncertainty, confirm NOLOGIN/PASSWORD NULL and zero effects.
The candidate never changes role, credential, permit or grants.
No replay of any Windows attempt. No live workflow activated by this PR.

The pinned setup-python action intentionally exports its own exact
installDir/lib on Linux (https://github.com/actions/setup-python/blob/6d4fd22b20465ccc0f7354476588e8df7c9ca0e0/src/find-python.ts#L150-L158).
Only that single directory is allowed; all other loader overrides
are refused. Actual libpq mapping must still be the system library.
