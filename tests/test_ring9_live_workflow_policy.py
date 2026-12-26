"""Ensure the one-time live workflow differs from the verified preflight only
in its explicit execution mode, human-facing names and bounded timeout.
No GitHub calls, credentials, or actual agent sessions in this test.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = ROOT / ".github/workflows/general35-gen2-preflight-lab.yml"
LIVE = ROOT / ".github/workflows/general35-gen2-sessions-lab.yml"

class LiveWorkflowPolicyTests(unittest.TestCase):
    def test_exact_reviewed_delta_from_preflight(self):
        baseline = PREFLIGHT.read_text(encoding="utf-8")
        expected = baseline
        for old, new in (
            ("name: GENERAL GEN2 host preflight LAB", "name: GENERAL GEN2 signed sessions LAB"),
            ("  preflight:\n", "  signed_sessions:\n"),
            ("timeout-minutes: 8", "timeout-minutes: 15"),
            ("Verify direct nine-account WSL channels and restricted LAB readback", "Execute one authenticated nine-account LAB cycle and readback"),
            ('RING35_MODE="PREFLIGHT_ONLY"', 'RING35_MODE="RUN_GEN2_RING9_ONCE"'),
            ("timeout=360,", "timeout=780,"),
        ):
            self.assertEqual(expected.count(old), 1)
            expected = expected.replace(old, new)
        self.assertEqual(LIVE.read_text(encoding="utf-8"), expected)
    def test_requires_manual_protected_lab_and_no_token_permissions(self):
        raw = LIVE.read_text(encoding="utf-8")
        self.assertIn("on:\n  workflow_dispatch:\npermissions: {}", raw)
        self.assertIn("    environment: lab\n", raw)
        self.assertIn("group: general35-local-readiness\n  cancel-in-progress: false", raw)
        self.assertIn("github.run_attempt == '1'", raw)
        self.assertIn("github.ref == 'refs/heads/main'", raw)
        self.assertIn('RING35_MODE="RUN_GEN2_RING9_ONCE"', raw)
        self.assertNotIn('RING35_MODE="PREFLIGHT_ONLY"',raw)

if __name__ == "__main__":
    unittest.main()
