"""Synthetic test on an ephemeral GitHub-hosted Windows machine only."""
from pathlib import Path
import os
import sys

if not (sys.platform == "win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
        and os.environ.get("GITHUB_EVENT_NAME") == "pull_request"):
    sys.exit("P2_CI_ENVIRONMENT_ONLY")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import p2_windows_store35 as store

if store.initialize_probe() != "P2_PRIVATE_STORAGE_VERIFIED":
    sys.exit("P2_CI_PROBE_FAILED")
try:
    store.initialize_probe()
except store.StoreStop as exc:
    if store.reason(exc) != "EXISTING_DIRECTORY":
        raise
else:
    sys.exit("P2_CI_DUPLICATE_CREATION")
with store.storage() as s:
    s.verify(store.PROBE)
    store.check_marker(s)
print("P2_HOSTED_SYNTHETIC_OK explicit_acl=1 sqlite_sidecar=1 reopen=1 duplicate_denied=1")

# Exercise the existing 69-operation journal fixture. No network, key or LAB
# identity. This machine is destroyed by the hosted CI provider.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from unittest.mock import patch
from core import p2_journal35 as journal
from core import p2_delivery35 as delivery
from core.ring9_runtime import digest
from test_p2_journal35 import JournalTests
from test_p2_delivery35 import cycle, baseline_fixture

case = JournalTests("test_complete_69_ordered_with_prospectively_issued_challenges")
case.c = cycle()
case.before = baseline_fixture(case.c)
pin = digest(sorted(case.before["receipts"], key=lambda r: r["receipt_id"]))
with patch.object(delivery, "BASE_RECEIPTS", pin), journal.windows_area() as target:
    case.path = target
    with case.assertRaises(PermissionError):
        journal.Journal.create(target.with_name("foreign.sqlite"), case.c, case.before, lambda: True)
    with case.assertRaises(PermissionError):
        case.create(lease=lambda: False)
    case.test_complete_69_ordered_with_prospectively_issued_challenges()
    with case.assertRaises(PermissionError):
        with journal.windows_area():
            pass
with case.assertRaises(PermissionError):
    journal.inspect(target)
with journal.windows_area() as fresh:
    check = journal.inspect(fresh)
    case.assertEqual((check["status"], check["settled"], check["issued"]), ("COMPLETE", 69, 18))
    # Actual stray file must close the gate. Only this disposable VM uses it.
    fresh.with_name(fresh.name + "-wal").write_bytes(b"synthetic")
    with case.assertRaises(PermissionError):
        journal.inspect(fresh)
print("P2_HOSTED_FIXTURE_OK synthetic_claims=69 synthetic_challenges=18 stray_wal_denied=1")
