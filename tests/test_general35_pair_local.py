"""Only temporary user-owned paths. Never make a system account from tests."""

import json
import os
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import general35_pair_local as pair
from scripts.general35_pair_source import ROOT, build


def absent(_):
    raise KeyError


class Preparation(unittest.TestCase):
    def test_pin_change_and_unreviewed_path_denied(self):
        package = build()
        self.assertEqual(len(pair.validated(package)), 26)
        with self.assertRaises(RuntimeError):
            pair.validated(package[:-1] + b"0")
        with self.assertRaises(RuntimeError):
            pair.validated(b'{"../other":"invalid"}')

    def test_refuse_existing_user_group_directory_or_link(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test"
            pair.preflight(path, absent, absent)
            for a, b in [(str, absent), (absent, str)]:
                with self.assertRaises(RuntimeError):
                    pair.preflight(path, a, b)
            path.mkdir()
            with self.assertRaises(RuntimeError):
                pair.preflight(path, absent, absent)
            if os.name == "posix":
                link = Path(tmp) / "link"
                link.symlink_to("missing")
                with self.assertRaises(RuntimeError):
                    pair.preflight(link, absent, absent)

    def test_forbid_root_workers(self):
        with patch.object(subprocess, "run") as run:
            for uid, gid in [(0, 10), (10, 0)]:
                with self.assertRaises(RuntimeError):
                    pair.command(ROOT, ROOT, ROOT, "general", uid, gid, "create")
            run.assert_not_called()

    @unittest.skipUnless(
        os.name == "posix" and os.getuid() != 0, "unprivileged worker required"
    )
    def test_local_challenges_across_processes(self):
        from cryptography.exceptions import InvalidSignature

        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            # Test the proof protocol without claiming different OS identities.
            # Deliberately use an absent peer directory and a mock group list.
            for role in pair.ACCOUNTS:
                (base / role).mkdir(mode=0o700)

            def invoke(role, mode, data=b""):
                child = (
                    "from unittest.mock import patch\nwith patch('os.getgroups', return_value=[]):\n"
                    + textwrap.indent(pair.CHILD, "    ")
                )
                p = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-B",
                        "-c",
                        child,
                        str(ROOT),
                        role,
                        str(base / "absent"),
                        mode,
                    ],
                    cwd=base / role,
                    env={},
                    input=data,
                    capture_output=True,
                    timeout=10,
                    check=True,
                )
                return p.stdout.strip()

            candidates = {r: json.loads(invoke(r, "create")) for r in pair.ACCOUNTS}
            pair.prove(candidates, invoke)
            with self.assertRaises(InvalidSignature):
                pair.prove(candidates, lambda r, m, d: invoke(r, m, b"x" * 32))
            with self.assertRaises(InvalidSignature):
                pair.prove(candidates, lambda r, m, d: invoke("micelio", m, d))
            with self.assertRaises(RuntimeError):
                pair.prove(dict.fromkeys(pair.ACCOUNTS, candidates["general"]), invoke)
