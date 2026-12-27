"""Offline contract: runner install tree must not use ANCESTOR_LOCAL."""
import unittest
from pathlib import PureWindowsPath

ROOT = PureWindowsPath(r"C:\actions-runner-general")

def ancestor_opts(path):
    p = PureWindowsPath(path)
    root = PureWindowsPath(p.anchor)
    if p == root:
        return dict(root=True, local=False)
    try:
        p.relative_to(ROOT)
        under = True
    except ValueError:
        under = p == ROOT
    if under or p == ROOT:
        return dict(root=False, local=False)
    return dict(root=False, local=True)

class AncestorOptsContract(unittest.TestCase):
    def test_drive_root(self):
        self.assertEqual(ancestor_opts(r"C:\\"), dict(root=True, local=False))

    def test_runner_install_not_local(self):
        self.assertEqual(ancestor_opts(r"C:\actions-runner-general"), dict(root=False, local=False))
        self.assertEqual(ancestor_opts(r"C:\actions-runner-general\_work"), dict(root=False, local=False))
        self.assertEqual(
            ancestor_opts(r"C:\actions-runner-general\_work\_tool\general-completion-research\ledger.jsonl"),
            dict(root=False, local=False),
        )

    def test_profile_stays_local(self):
        self.assertEqual(
            ancestor_opts(r"C:\Users\User\AppData\Local\GENERAL"),
            dict(root=False, local=True),
        )

if __name__ == "__main__":
    unittest.main()
