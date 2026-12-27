# GENERAL #35 D3 item 7 — durable synthetic review journal (inactive)

Base: main `1c3a69a04a712d0c95efffdd12d6c6672b21dfd6` and exact review candidate `d3d1514dc79d802513502d546dcbf980c6e649dc` (scope module SHA256 657bce801ee5938880b88d7e60aca191fc4630c6b5b56147401312af7e8e9fe1).
Reuse exact main `p2_journal35.ancestors` (blob b00e1fe29e74117af1aebbcaf04c349ccd44fb09), canonical serialization, and established create-only SQLite/DELETE/FULL pattern. Dedicated file name and schema intentionally do not alter C/D1/D2.

- Separate in-process synthetic Review with fixture-only owner/readback anchors. No actual grants, provider tools, network, PostgreSQL or real identities. 
- Private existing POSIX directory 0700; create-only 0600 file, O_EXCL + O_NOFOLLOW, fsync file/directory. Never change ACL/permissions of existing objects.
- BEGIN IMMEDIATE and exact plan/seal/manifest identity, task/actor/session, both nonces, request hash, operation/operand hash, synthetic review/independent session proof hashes, unique constraints, exact stored SQLite schema/index checks, singleton control row and claim chain. Distinct read-only ordered state/settlement-set digest binds metadata/fence/claim chain and each state, unkeyed and not a native signature. Pending claim blocks all next claims. A private owner process may settle its synthetic review or mark unknown, never invoke provider. 
- Process loss after commit: read-only inspect shows UNKNOWN_RECONCILE_ONLY. No reopen for execution, retry, recreation at same canonical path, or expiry release.
- Limits: same isolated canonical journal path and POSIX disposable process only. Independently creating a different directory or restoring/deleting old file is a new fixture, not proof of global uniqueness or anti-rollback. Local hostile owner/root, filesystem TOCTOU, shared/cross-host fencing and native NTFS not established. A future live policy must use separately approved native owner evidence and one fixed durable namespace/lease protecting the entire host side effect, plus independent result readback. This candidate has no activation or dispatch path. 

Run isolated entrypoint using exact dependency overlay and original D3 scope fixture on sys.path. Real SIGKILL/race tests use only disposable temporary SQLite and synthetic process keys, not real agents.
