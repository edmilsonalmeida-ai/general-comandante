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
