"""Ensure regular PR CI runs the signed handoff with disposable PostgreSQL."""
import hashlib
import json
from pathlib import Path
import unittest

from experimentos.winbridge01.test_p2_handoff_real_v2 import (
    ProvisionKeysTests, RealHandoffV2OfflineIntegration,
)

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/general26-p2-handoff-real-v2-lab.yml"


class Gate4WorkflowTests(unittest.TestCase):
    def test_scope_and_input_boundary(self):
        source = WORKFLOW.read_text()
        windows, cloud = source.split("  recover_cloud_v2:")
        self.assertIn("secrets.GENERAL_LAB_P2_ONCE_PASSWORD", windows)
        self.assertNotIn("GENERAL_LAB_P2_ONCE_PASSWORD", cloud)
        for name in ("OWNER_PASSWORD", "V2_READER_PASSWORD", "RECOVERY_PRIVKEY"):
            self.assertNotIn(name, windows)
            self.assertIn(name, cloud)
        for block in (windows, cloud):
            self.assertIn("environment: lab", block)
            self.assertIn("github.run_attempt == '1'", block)
            self.assertIn("github.ref == 'refs/heads/main'", block)
            for line in block.splitlines():
                if "${{ inputs." in line:
                    self.assertTrue(line.strip().startswith("P2_"))
        self.assertIn("needs.produce_windows.outputs.producer_lease_sha256", cloud)

    def test_package_matches_repository(self):
        pins = json.loads(WORKFLOW.read_text().split("PINS = ", 1)[1].splitlines()[0])
        self.assertIn("experimentos/winbridge01/producer_lease_v2.py", pins)
        for name, digest in pins.items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)
        script = (ROOT / "experimentos/winbridge01/p2_handoff_real_v2.py").read_text()
        self.assertNotIn("general_lab_queue.claim(", script)
        self.assertNotIn("general_lab_queue.submit(", script)
