"""Offline contract tests, without Windows, new accounts, downloads or persistent keys."""

import contextlib
import io
import os
import subprocess
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.general35_pair_source import ROOT, build

PATH = ROOT / ".github/workflows/general35-wsl-pair-once.yml"
ENV = {
    "RUNNER_NAME": "GENERAL-LAB-WINDOWS",
    "GITHUB_ACTOR": "edmilsonalmeida-ai",
    "GITHUB_REF": "refs/heads/main",
    "GITHUB_REPOSITORY": "edmilsonalmeida-ai/general-comandante",
    "GITHUB_EVENT_NAME": "workflow_dispatch",
    "GITHUB_RUN_ATTEMPT": "1",
    "SystemRoot": "mock",
}
CODE = (ROOT / "scripts/general35_pair_local.py").read_bytes().replace(b"\r\n", b"\n")


def launcher():
    header, src = PATH.read_text(encoding="utf-8").split("        run: |\n")
    space = {"__name__": "test_only"}
    exec(compile(textwrap.dedent(src), "<manual_job>", "exec"), space)  # noqa: S102 - local test of the checked-in step
    return header, space


class ManualPair(unittest.TestCase):
    def setUp(self):
        self.header, self.m = launcher()

    def test_protected_manual_only(self):
        for value in [
            "on:\n  workflow_dispatch:\npermissions: {}",
            "environment: lab",
            "github.actor == github.repository_owner",
            "github.run_attempt == '1'",
            "github.ref == 'refs/heads/main'",
            "github.repository_id ==",
            "github.actor_id ==",
            "shell: python.exe -I -B -S {0}",
        ]:
            self.assertIn(value, self.header)
        for value in [
            "secrets.",
            "pull_request",
            "uses:",
            "schedule:",
            "inputs:",
            "push:",
        ]:
            self.assertNotIn(value, self.header)
        for change in (
            {"GITHUB_RUN_ATTEMPT": "2"},
            {"GITHUB_REF": "refs/heads/test"},
            {"GITHUB_ACTOR": "other"},
            {"RUNNER_NAME": "other"},
            {"GITHUB_EVENT_NAME": "push"},
        ):
            with (
                patch.dict(os.environ, {**ENV, **change}, clear=True),
                patch("subprocess.run") as call,
            ):
                with self.assertRaises(RuntimeError):
                    self.m["deploy"]()
                call.assert_not_called()

    def test_sources_are_fixed(self):
        def public(path):
            return (ROOT / path).read_bytes().replace(b"\r\n", b"\n")

        self.m["read_public"] = public
        self.assertEqual(self.m["package"](), (CODE, build()))
        for bad in [
            "scripts/general35_pair_local.py",
            "scripts/general35_pair_source.py",
            "general_executor/worker35.py",
        ]:

            def changed(path, target=bad):
                return public(path) + (b"#" if path == target else b"")

            self.m["read_public"] = changed
            with self.assertRaises(RuntimeError):
                self.m["package"]()

    def invoke(self, responses):
        self.m["package"] = lambda: (CODE, build())

        def execute(args, *, input, capture_output, timeout, check):
            self.assertTrue(capture_output)
            if args[-1] == "--quiet":
                return subprocess.CompletedProcess(
                    args, 0, "Ubuntu-24.04\r\n".encode("utf-16-le")
                )
            self.assertIn("Ubuntu-24.04", args)
            self.assertEqual(args[-4:], ["/usr/bin/python3", "-I", "-B", "-"])
            self.assertTrue(input.startswith(CODE + b"\n"))
            compile(input, "<linux_job>", "exec")
            self.calls.append(input[len(CODE) :])
            return subprocess.CompletedProcess(
                args, 0, responses.pop(0), b"private_error"
            )

        self.calls = []
        with (
            patch.dict(os.environ, ENV, clear=True),
            patch.object(Path, "is_file", return_value=True),
            patch("subprocess.run", side_effect=execute),
            contextlib.redirect_stdout(self.output),
        ):
            self.m["deploy"]()

    def test_one_install_then_independent_readback(self):
        self.output = io.StringIO()
        self.invoke([b"PAIR35_LOCAL_PROOF_OK\n", b"PAIR35_REOPEN_OK\n"])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[0].count(b"\ninstall("), 1)
        self.assertNotIn(b"install(", self.calls[1])
        self.assertIn(b'prove(record["candidates"], invoke)', self.calls[1])
        self.assertIn("PENDING_HOST_REVIEW", self.output.getvalue())
        self.assertNotIn("private_error", self.output.getvalue())

    def test_fail_closed_without_reprovisioning_or_raw_output(self):
        for results in ([b"private"], [b"PAIR35_LOCAL_PROOF_OK", b"private"]):
            self.output = io.StringIO()
            with self.assertRaises(RuntimeError):
                self.invoke(results)
            self.assertEqual(sum(b"\ninstall(" in c for c in self.calls), 1)
            self.assertNotIn("private", self.output.getvalue())
            self.assertNotIn("PENDING_HOST_REVIEW", self.output.getvalue())
