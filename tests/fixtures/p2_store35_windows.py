"""Synthetic test on an ephemeral GitHub-hosted Windows machine only."""
from pathlib import Path
import base64, json, subprocess, textwrap, re
import os
import sys

if not (sys.platform == "win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
        and os.environ.get("GITHUB_EVENT_NAME") == "pull_request"):
    sys.exit("P2_CI_ENVIRONMENT_ONLY")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import p2_windows_store35 as store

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

mode = sys.argv[1]
if mode not in ("complete", "claim", "settle"):
    sys.exit("P2_CI_MODE")
if len(sys.argv) == 3:
    from test_p2_journal35 import crash_worker
    # os._exit cuts the child immediately after the durable boundary.
    with patch.object(delivery, "BASE_RECEIPTS", pin), journal.windows_area(anchor=sys.argv[2]) as target:
        crash_worker(target,case.c,case.before,mode == "settle")
    sys.exit("P2_CI_CRASH_NOT_REACHED")

run, revision = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_SHA"]

# Run the exact pin loader and the real, isolated child. Git checkout on
# Windows may use CRLF. Git source pins bind the original LF bytes.
root = Path(__file__).resolve().parents[2]
raw = (root / ".github/workflows/general35-p2-private-store-lab.yml").read_text()
ns = {"__name__": "unit"}
exec(compile(textwrap.dedent(raw.split("        run: |")[1]), "<operator>", "exec"), ns)
payload = {}
for name in ns["PINS"]:
    path = root / (name.replace(".", "/")+".py")
    data = path.read_bytes().replace(b"\r\n", b"\n")
    payload[name] = base64.b64encode(data).decode("ascii")
def invoke(data):
    return subprocess.run([sys.executable, "-I", "-B", "-S", "-c", ns["CHILD"], run, revision],
                          input=json.dumps(data).encode("ascii"),capture_output=True,timeout=60)
bad = invoke({**payload, "core.p2_windows_store35": "bm8="})
if bad.returncode == 0 or bad.stderr.strip() != b"SOURCE_PIN":
    sys.exit("P2_CI_UNPINNED_SOURCE")
result = invoke(payload)
if result.returncode or result.stderr:
    sys.exit("P2_CI_PROBE_FAILED " + ns["parse_failure"](result.stderr))
if not re.fullmatch(rb"P2_PRIVATE_STORAGE_VERIFIED ([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}) ([a-f0-9]{64}) ([a-f0-9]{64}) ([a-f0-9]{64})\r?\n", result.stdout):
    sys.exit("P2_CI_RECEIPT")
try:
    store.initialize_probe(run,revision)
except store.StoreStop as exc:
    if store.reason(exc) != "EXISTING_DIRECTORY":
        raise
else:
    sys.exit("P2_CI_DUPLICATE_CREATION")
anchor = result.stdout.decode("ascii").strip().split()[-1]
with case.assertRaises(store.StoreStop):
    with journal.windows_area(anchor="a"*64):
        case.fail()
with store.storage() as s:
    s.verify(store.PROBE)
    store.check_marker(s, anchor=anchor)
print("P2_HOSTED_SYNTHETIC_OK explicit_acl=1 sqlite_sidecar=1 reopen=1 duplicate_denied=1")

if mode in ("claim", "settle"):
    child = subprocess.run([sys.executable, "-I", "-B", "-S", __file__, mode, anchor], timeout=60)
    case.assertEqual(child.returncode, 0)
    with patch.object(delivery, "BASE_RECEIPTS", pin), journal.windows_area(anchor=anchor) as target:
        case.path = target
        actual = journal.inspect(target)
        case.assertEqual(actual["status"], "RECONCILE_READ_ONLY")
        case.assertEqual(actual["claimed"], 1)
        case.assertEqual(actual["settled"], int(mode == "settle"))
        case.assertIs(actual["pending"], mode == "claim")
        with case.assertRaises(PermissionError):
            case.create()
        case.assertEqual(journal.inspect(target), actual)
    print("P2_HOSTED_CRASH_OK boundary="+mode+" retry_denied=1 read_only=1")
    sys.exit(0)

with patch.object(delivery, "BASE_RECEIPTS", pin), journal.windows_area(anchor=anchor) as target:
    case.path = target
    with case.assertRaises(PermissionError):
        journal.Journal.create(target.with_name("foreign.sqlite"), case.c, case.before, lambda: True)
    with case.assertRaises(PermissionError):
        case.create(lease=lambda: False)
    case.test_complete_69_ordered_with_prospectively_issued_challenges()
    with case.assertRaises(PermissionError):
        with journal.windows_area(anchor=anchor):
            pass
with case.assertRaises(PermissionError):
    journal.inspect(target)
with journal.windows_area(anchor=anchor) as fresh:
    check = journal.inspect(fresh)
    case.assertEqual((check["status"], check["settled"], check["issued"]), ("COMPLETE", 69, 18))
    # Actual stray file must close the gate. Only this disposable VM uses it.
    fresh.with_name(fresh.name + "-wal").write_bytes(b"synthetic")
    with case.assertRaises(PermissionError):
        journal.inspect(fresh)
print("P2_HOSTED_FIXTURE_OK synthetic_claims=69 synthetic_challenges=18 stray_wal_denied=1")
