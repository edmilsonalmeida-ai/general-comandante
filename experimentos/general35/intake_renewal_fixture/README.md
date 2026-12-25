# GENERAL #35 renewal intake, inactive local fixture

This isolated fixture neither retrieves nor decrypts the historical envelope;
it cannot authorize dispatch, key installation, enrollment, access or BOUND.
The expired original intake and the #85 owner-only enrollment remain unchanged.

The operator must independently authenticate the old evidence/expiry, freeze a
fresh intent (new destination/intake serial, nonce, recipient public-key
fingerprint, prior evidence, commitment; broker first enrollment stays 1),
verify durable encrypted private-key custody with a separate secret or
hardware credential before dispatch, and obtain native approval for a new
specific commit/run. The signed transfer CONFIG binds actual run and commit;
the metadata structure here does not authenticate its origin. The operator
must validate the signed encrypted payload with `open_for_owner` and #85's
separate fresh possession functions. No key, passphrase, packet, private
identifier or credential may appear in chat, GitHub, logs, argv or a plaintext
file. Do not reopen the original intake or reuse its challenge/recipient.

The fixture journals the prior serial/destination/challenge/recipient/run,
commit, evidence and expiry; it atomically records the next plan digest and
packet digest as CHECKING. It cannot mark ACCEPTED or enroll. Local replay
after reopening a disposable SQLite file is rejected. The injected `now`
is a test clock; a future protected implementation must use a reliable clock
and revalidate under the transaction lock before committing, address rollback
and uncertain effects, independently bind the authenticated metadata, and
guard real storage/permissions. No live SQL or schema is part of this branch.

`env -i PATH=/usr/bin:/bin python3 -B -m unittest -v test_intake_gate_fixture`

13/13 local fixture tests. Includes synthetic RSA encrypted PKCS8 in memory,
wrong/missing-password rejection, actual file close/reopen, prior commit and
expiry forgery refusal, and readback of plan/packet digests. This is not proof
of operator custody in the real environment, a real new challenge, recovery
between machines or broker membership. No new dispatch, GitHub workflow,
provider call, grant, production or homologation.
