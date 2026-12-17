"""Synthetic, offline B1 receipt round trip. Run: python -m scripts.b1_executor_demo"""
import json
from pathlib import Path
import tempfile

from core.b1_checkpoint import Checkpoint


def main():
    evidence = b"fixture: pages 1 to 3 were recorded"
    with tempfile.TemporaryDirectory(prefix="general-b1-demo-") as folder:
        db = Path(folder) / "b1.sqlite"
        digest = Checkpoint(db).record_verified("fixture", "demo-1", 1, 3, evidence)
        resumed = Checkpoint(db)
        valid = resumed.verify_receipt("fixture", "demo-1", 1, 3, evidence)
        modified = resumed.verify_receipt("fixture", "demo-1", 1, 3, evidence+b"!")
        pending = resumed.pending("fixture", 5)
        passed = valid and not modified and pending == [(4, 5)]
        print(json.dumps({"scope": "synthetic_offline", "sha256": digest, "valid": valid,
                          "modified_accepted": modified, "pending": pending,
                          "operational_homologation": False, "passed": passed}, sort_keys=True))
        return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
