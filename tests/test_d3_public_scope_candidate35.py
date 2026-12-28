"""Run the inactive #35 D3 candidate suites in isolated child interpreters.

No network, provider, native Windows, broker connection, or activation.
The native read-only launcher is only exercised with its mocked dependencies.
"""
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "experimentos" / "general35" / "d3_public_scope_candidate"
SUITES = (
    "test_d3_public_scope35.py",
    "test_d3_public_review_journal35.py",
    "test_d3_github_approval_review35.py",
    "test_d3_github_https_reader35.py",
    "test_p2_d3_carry_anchor35.py",
    "test_d3_public_actor35.py",
    "test_general35_d3_carry_anchor_lab.py",
    "test_d3_file_anchor35.py",
    "test_d3_native_journal35.py",
    "test_d3_native_admission_review35.py",
    "test_d3_possession_review35.py",
    "test_g4_native_preflight35.py",
    "test_g4_workflow_policy35.py",
    "test_g4_signed_connect35.py",
    "test_d3_pilot_journal35.py",
    "test_d3_pilot_effect35.py",
    "test_d3_pilot_actor_pin35.py",
    "test_d3_pilot_workflow35.py",
    "test_d3_pilot_wire35.py",
    "test_g4_pilot_inspect35.py",
)
BOOT = (
    "import sys,runpy,pathlib;"
    "root=pathlib.Path(sys.argv[1]); cand=pathlib.Path(sys.argv[2]);"
    "name=sys.argv[3];sys.path[:0]=[str(root),str(root/'tests'),str(cand/'tests')];"
    "import core,scripts;"
    "core.__path__=[str(cand/'core')]+list(core.__path__);"
    "scripts.__path__=[str(cand/'scripts')]+list(scripts.__path__);"
    "target=str(cand/'tests'/name);sys.argv=[target,'-v'];"
    "runpy.run_path(target,run_name='__main__')"
)

class D3CandidateSuites(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "disposable POSIX candidate tests")
    def test_inactive_candidate_suites(self):
        for name in SUITES:
            with self.subTest(suite=name):
                target = CANDIDATE / "tests" / name
                self.assertTrue(target.is_file() and target.resolve() == target)
                env = {"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8"}
                child = subprocess.run(
                    [sys.executable, "-I", "-B", "-c", BOOT, str(ROOT), str(CANDIDATE), name],
                    cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                    capture_output=True, timeout=45, check=False,
                )
                # Only disposable fixture output is returned on failure.
                self.assertEqual(child.returncode, 0, child.stdout.decode("utf-8", errors="replace")[-4096:]
                                 + child.stderr.decode("utf-8", errors="replace")[-4096:])
