# D3 prospective admission review (inactive LAB)

This module is an **offline, stateless comparison contract**. It does not
admit, dispatch, authenticate a native actor, perform a GET, read a live
database, acquire a lease or create a journal. A positive result explicitly
leaves all live authorization and evidence flags false.

Prior real read-only preflight: run 52102412847, 267 GEN2 / 77 historical;
carry file and FileID pins are independently recorded in #35. This preflight
is not approval for a future run. The comparison requires a different
first-attempt run, fixed repository/owner/workflow/host context, a fresh
bounded approval package, a prospective plan issued after readback, and
exact existing preflight pins. The inputs are not by themselves evidence of
native provenance. The fixture driver constructs them with test identities.

The incremental comparator requires a pinned reviewed plan ID and pinned
canonical predecessor snapshot digest, validates a signed broker request
and receipt, verifies exact open/reserve/result/close deltas, rejects altered
prior refs/versions, repeated receipt IDs/request hashes and duplicate
snapshot primary keys. Expected result arguments are only comparable data
here, not an independently verified source receipt.

Future native integration must bind the independently reviewed workflow ID,
source/code pin and run/attempt to the actual protected environment; obtain
fresh actual official readback inside the trusted process (the existing
collector returns a sanitized digest, not the raw package); hold the exact
native file guards and exclusive authenticated lease; independently prove
the full initial 267/77 snapshot and unique rows; derive each predecessor pin
from the persistent journal, not from a new caller-selected snapshot;
derive expected result args from an independently verified real GET receipt
and maintain one continuous authenticated readback. A failed or uncertain
effect stops for read-only reconciliation, with no retry. This comparator
alone cannot supply any of those native facts.

Tests use disposable Ed25519 fixture keys and synthetic snapshots. No native
authorization, actor sessions, plugin use, semantic learning or homologation
is asserted. No new grants, paid calls, credential paths or workflows.
