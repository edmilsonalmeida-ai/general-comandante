"""P2 diagnostic caveats: stderr must not hide a validated STOP; worker pre-BOOT class.

Pure controls; no Windows, actual DB, credentials or network.
"""
import binascii
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "experimentos/winbridge01/p2_diag_integration_candidate"
WORKFLOW = ROOT / ".github/workflows/general26-p2-handoff-diagnostic-v2-lab.yml"
EXAMPLE_NAME = "experimentos/winbridge01/p2_diag_integration_candidate/p2_handoff_real_v2.py.example"
SECRET = "postgresql://labuser:S3CR3T-pw@secret-host.neon.tech/db PASSWORD=hunter2"

PRE_BOOT_RAISERS = {
    "ImportError": "raise ImportError(%r)" % SECRET,
    "ModuleNotFoundError": "raise ModuleNotFoundError(%r)" % SECRET,
    "OSError": "raise OSError(%r)" % SECRET,
    "FileNotFoundError": "raise FileNotFoundError(%r)" % SECRET,
    "PermissionError": "raise PermissionError(%r)" % SECRET,
    "ValueError": "raise ValueError(%r)" % SECRET,
    "BinasciiError": "import binascii\nraise binascii.Error(%r)" % SECRET,
    "UnicodeDecodeError": "b'\\xff'.decode('ascii')",
    "KeyError": "raise KeyError(%r)" % SECRET,
    "OTHER": "raise RuntimeError(%r)" % SECRET,
}


def stage(root: Path) -> Path:
    """Reproduce the Windows staging layout of the diagnostic workflow."""
    text = WORKFLOW.read_text()
    pins = json.loads(text.split("PINS = ", 1)[1].splitlines()[0])
    for path in pins:
        target = root / (path[:-8] if path == EXAMPLE_NAME else path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / path).read_bytes())
    for pkg in ("core", "scripts", "experimentos", "experimentos/winbridge01",
                "experimentos/general35", "experimentos/general35/g4_signed_tls_candidate"):
        (root / pkg / "__init__.py").touch(exist_ok=False)
    return root / EXAMPLE_NAME[:-8]


def run(script: Path, *args, env=None):
    return subprocess.run([sys.executable, "-I", "-B", str(script), *args], cwd=script.parents[3],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                          env=env, timeout=60)


class TestStderrKeepsValidatedStop(unittest.TestCase):
    def _decide(self, stdout: bytes, stderr: bytes, returncode: int = 1):
        body = WORKFLOW.read_text().split("        run: |\n", 1)[1].split("      - name: Publicar somente", 1)[0]
        lines = textwrap.dedent(body).splitlines()
        start = next(i for i, l in enumerate(lines) if l.strip() == "if result.returncode:")
        block = []
        for line in lines[start:]:
            if block and line.strip() and not line.startswith(" " * 10):
                break
            block.append(line)
        sys.path.insert(0, str(BASE))
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("p2_diag_under_test", BASE / "diagnostic.py")
            diag = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(diag)
        finally:
            sys.path.remove(str(BASE))
        from types import SimpleNamespace
        scope = {"result": SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode),
                 "parse_report": diag.parse_report}
        try:
            exec(compile(textwrap.dedent("\n".join(block)), "workflow-stop-branch", "exec"), scope)
        except SystemExit as stop:
            return stop.code
        return None

    def test_warning_on_stderr_keeps_specific_stop(self):
        line = (b"P2_LAB_STOP WORKER_BOOT_UNOBSERVED_RECONCILE EXIT=0x00000001 EXIT_KIND=EXITED "
                b"SQLSTATE=UNKNOWN ONCE=UNKNOWN WORKER_LAST=WORKER_BOOT_UNOBSERVED\n")
        self.assertEqual(self._decide(line, b""), line.decode().strip())
        self.assertEqual(self._decide(line, b"warning: deprecated\n"), line.decode().strip())
        self.assertEqual(self._decide(b"P2_LAB_STOP PARENT_CONTEXT\n", SECRET.encode()),
                         "P2_LAB_STOP PARENT_CONTEXT")

    def test_invalid_stdout_still_generic_even_with_stderr(self):
        for stderr in (b"", b"warning\n"):
            self.assertEqual(self._decide(b"P2_LAB_STOP " + SECRET.encode() + b"\n", stderr),
                             "P2_WINDOWS_RUNTIME_STOP_RECONCILE")
            self.assertEqual(self._decide(SECRET.encode(), stderr), "P2_WINDOWS_RUNTIME_STOP_RECONCILE")

    def test_stderr_never_printed_by_workflow(self):
        text = WORKFLOW.read_text()
        self.assertNotIn("print(result.stderr", text)
        self.assertNotIn("result.stderr.decode", text)
        self.assertEqual(text, (BASE / "general26-p2-handoff-diagnostic-v2-lab.yml.example").read_text())


class TestWorkerPreBoot(unittest.TestCase):
    def _worker_with_failing_diagnostic(self, raiser: str, command="worker"):
        with tempfile.TemporaryDirectory() as tmp:
            script = stage(Path(tmp))
            (script.parent / "diagnostic.py").write_text(raiser + "\n")
            return run(script, command, "--folder", "unused", "--key-file", "unused")

    def test_each_pre_boot_class_maps_to_its_token(self):
        for name, raiser in PRE_BOOT_RAISERS.items():
            if name == "OTHER":
                continue
            with self.subTest(name=name):
                proc = self._worker_with_failing_diagnostic(raiser)
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, ("WORKER_PRE_BOOT=%s\n" % name).encode())
                self.assertEqual(proc.stderr, b"")

    def test_unknown_class_maps_to_other(self):
        proc = self._worker_with_failing_diagnostic(PRE_BOOT_RAISERS["OTHER"])
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, b"WORKER_PRE_BOOT=OTHER\n")

    def test_missing_module_is_module_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = stage(Path(tmp))
            (script.parent / "diagnostic.py").unlink()
            proc = run(script, "worker", "--folder", "unused", "--key-file", "unused")
            self.assertEqual(proc.stdout, b"WORKER_PRE_BOOT=ModuleNotFoundError\n")

    def test_parent_pre_boot_failure_is_unchanged(self):
        proc = self._worker_with_failing_diagnostic(PRE_BOOT_RAISERS["ImportError"], command="produce")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, b"")
        self.assertNotIn(b"WORKER_PRE_BOOT", proc.stderr)

    def test_worker_parent_context_emits_worker_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = stage(Path(tmp))
            proc = run(script, "worker", "--folder", "unused", "--key-file", "unused")
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(proc.stdout, b"WORKER_CONTEXT\n")
            self.assertNotIn(b"P2_LAB_STOP", proc.stdout)
            parent = run(script, "produce", "--folder", "unused", "--key-file", "unused")
            self.assertEqual(parent.stdout.strip(), b"P2_LAB_STOP PARENT_CONTEXT")

    def test_parent_parser_and_report_accept_only_closed_tokens(self):
        sys.path.insert(0, str(BASE))
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("p2_diag_parser_test", BASE / "diagnostic.py")
            d = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(d)
        finally:
            sys.path.remove(str(BASE))
        for name in list(PRE_BOOT_RAISERS):
            token = "WORKER_PRE_BOOT=" + name
            for ending in (b"\n", b"\r\n"):
                self.assertEqual(d.parse_details(token.encode() + ending), (token, "UNKNOWN", "UNKNOWN"))
            report = d.safe_report(d.WorkerStop(token, 1, "EXITED", (token, "UNKNOWN", "UNKNOWN")))
            line = "P2_LAB_STOP " + report
            self.assertIn(token + "_RECONCILE EXIT=0x00000001", line)
            self.assertEqual(d.parse_report((line + "\n").encode()), line)
        self.assertEqual(d.parse_details(b"WORKER_CONTEXT\n")[0], "WORKER_CONTEXT")
        report = d.safe_report(d.WorkerStop("WORKER_CONTEXT", 1, "EXITED", ("WORKER_CONTEXT", "UNKNOWN", "UNKNOWN")))
        self.assertEqual(d.parse_report(("P2_LAB_STOP " + report + "\n").encode()), "P2_LAB_STOP " + report)
        for bad in (b"WORKER_PRE_BOOT=SECRET\n", b"WORKER_PRE_BOOT=ImportError\nBOOT\n",
                    b"WORKER_PRE_BOOT=ImportError", b"WORKER_PRE_BOOT=importerror\n",
                    b"BOOT\nWORKER_PRE_BOOT=ImportError\n", b"WORKER_CONTEXT SECRET\n"):
            self.assertEqual(d.parse_details(bad)[0], "WORKER_PIPE_INVALID", bad)
        self.assertIsNone(d.parse_report(b"P2_LAB_STOP WORKER_PRE_BOOT=SECRET_RECONCILE\n"))

    def test_secret_like_strings_never_printed(self):
        outputs = []
        for raiser in PRE_BOOT_RAISERS.values():
            # Parent (produce) module-level failures keep their pre-existing traceback on
            # stderr; only its stdout is the reported channel.
            outputs.append(self._worker_with_failing_diagnostic(raiser, command="worker").stdout
                           + self._worker_with_failing_diagnostic(raiser, command="worker").stderr)
            outputs.append(self._worker_with_failing_diagnostic(raiser, command="produce").stdout)
        with tempfile.TemporaryDirectory() as tmp:
            script = stage(Path(tmp))
            env = dict(os.environ, GENERAL_LAB_P2_ONCE_PASSWORD=SECRET, GENERAL_LAB_PGHOST=SECRET)
            for command in ("worker", "produce"):
                proc = run(script, command, "--folder", "unused", "--key-file", "unused", env=env)
                outputs.append(proc.stdout + (proc.stderr if command == "worker" else b""))
        for blob in outputs:
            for needle in (b"S3CR3T", b"hunter2", b"neon.tech", b"postgresql://", b"labuser"):
                self.assertNotIn(needle, blob)


if __name__ == "__main__":
    unittest.main()
