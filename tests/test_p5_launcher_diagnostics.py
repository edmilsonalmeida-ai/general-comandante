
"""Offline regression tests for both P5 workflow launchers. No model, network or credentials."""
import ast
import base64
import builtins
import contextlib
import hashlib
import io
import stat
import urllib.request
import zipfile
import json
import os
from pathlib import Path, PureWindowsPath
import subprocess
import sys
import tempfile
import textwrap
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github/workflows/general26-p5-supertest-l4-lab.yml"
CANDIDATE = ROOT / "experimentos/general26/p5_supertest_l4_candidate"
JOBS = {
    "codex_preflight_lab": "CODEX_PREFLIGHT_STOP",
    "supertest_l4_lab": "P5_L4_STOP",
}
PRIVATE = r"C:\private-user\synthetic-secret-value"
SHA = "8c57cc0bbd10f97ff7e569e09883025805b6d4a1"
D = "experimentos/general26/p5_supertest_l4_candidate/"
CUSTODY_PATHS = (
    "core/p2_windows_acl35.py",
    "core/p2_windows_filesystem35.py",
    "core/p2_windows_store35.py",
    "experimentos/general35/g4_signed_tls_candidate/tls_probe.py",
)


def script_for(job):
    wf = WF.read_text(encoding="utf-8")
    start = wf.index("  " + job + ":")
    begin = wf.index("        run: |\n", start) + len("        run: |\n")
    lines = []
    for line in wf[begin:].splitlines(keepends=True):
        if line.strip() and not line.startswith(" " * 10):
            break
        lines.append(line)
    return textwrap.dedent("".join(lines))


def constants(script):
    out = {}
    for node in ast.parse(script).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in ("PINS", "BOOTSTRAP", "ORDER"):
                out[node.targets[0].id] = ast.literal_eval(node.value)
    return out


class TestP5LauncherDiagnostics(unittest.TestCase):
    def build_archive(self, ctx, pins, job):
        """Codeload-shaped ZIP of the pinned commit: regular files carry create_system 0
        and external_attr 0 (#187)."""
        buf = io.BytesIO()
        prefix = "general-comandante-" + SHA + "/"
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(prefix, b"")
            for name in pins:
                data = (CANDIDATE / name).read_bytes()
                if name == list(pins)[-1]:
                    data = ctx.main if ctx.main is not None else b"print('PROBE_OK')\n"
                info = zipfile.ZipInfo(prefix + D + name)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)
                info.create_system = 0
                info.external_attr = 0
            for relative in CUSTODY_PATHS:
                info = zipfile.ZipInfo(prefix + relative)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, (ROOT / relative).read_bytes())
                info.create_system = 0
                info.external_attr = 0
        return buf.getvalue()

    def launch(self, job="codex_preflight_lab", mutate=None, main=None, windows=False,
               spawn_error=None, child_exit=None, corrupt_child=False, archive=None):
        script = script_for(job)
        pins = constants(script)["PINS"]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root = base / "repo"
            cand = root / "experimentos/general26/p5_supertest_l4_candidate"
            cand.mkdir(parents=True)
            for name in pins:
                data = (CANDIDATE / name).read_bytes()
                if name == list(pins)[-1]:
                    data = main if main is not None else b"print('PROBE_OK')\n"
                    script = script.replace(pins[name], hashlib.sha256(data).hexdigest())
                (cand / name).write_bytes(data)
            local = base / "local"
            py = local / "GENERAL/operador-venv/Scripts/python.exe"
            py.parent.mkdir(parents=True)
            py.write_bytes(b"")
            temp = base / "temp"
            temp.mkdir()
            profile = base / "profile"
            profile.mkdir()
            env = {
                "RUNNER_NAME": "GENERAL-LAB-WINDOWS", "RUNNER_OS": "Windows",
                "RUNNER_ARCH": "X64", "RUNNER_ENVIRONMENT": "self-hosted",
                "LOCALAPPDATA": str(local), "SYSTEMROOT": str(base / "windows"),
                "USERPROFILE": str(profile), "GITHUB_WORKSPACE": str(root),
                "RUNNER_TEMP": str(temp), "P5_MODE": "codex_preflight",
                "GITHUB_SHA": SHA, "GITHUB_WORKFLOW_SHA": SHA,
            }
            if job == "supertest_l4_lab":
                env.update({
                    "GENERAL_LAB_PGHOST": "synthetic-host",
                    "GENERAL_LAB_P5_ONCE_PASSWORD": "synthetic-secret-value",
                    "GENERAL_LAB_P5_DEEPSEEK_API_KEY": "synthetic-deepseek-key",
                })
            ctx = types.SimpleNamespace(base=base, root=root, cand=cand, py=py,
                                        temp=temp, env=env, pins=pins, hooks={}, main=main)
            if mutate:
                mutate(ctx)
            served = archive(ctx, pins) if archive else self.build_archive(ctx, pins, job)
            fetches = []

            class FakeResponse:
                status = 200

                def __init__(self, url, body):
                    self.url, self.body = url, body

                def geturl(self):
                    return self.url

                def read(self, n=-1):
                    return self.body[:n] if n is not None and n >= 0 else self.body

                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

            class FakeOpener:
                def open(self, url, timeout=None):
                    fetches.append(url)
                    if isinstance(served, BaseException):
                        raise served
                    return FakeResponse(url, served)

            def fake_build_opener(*handlers):
                ctx.hooks["handlers"] = handlers
                return FakeOpener()

            # Emulate Windows spelling: PureWindowsPath equality is case-insensitive
            # and accepts both separators. Files remain in a local temporary tree.
            vm = PureWindowsPath(r"C:\Virtual")
            captured = []

            class WinPath:
                def __init__(self, *parts):
                    if len(parts) == 1 and isinstance(parts[0], WinPath):
                        self.p = parts[0].p
                    else:
                        self.p = PureWindowsPath(str(parts[0])) if parts else PureWindowsPath()
                        for part in parts[1:]:
                            self.p = self.p / str(part)

                def actual(self):
                    rel = self.p.relative_to(vm)
                    return base.joinpath(*rel.parts)

                @classmethod
                def wrap(cls, actual):
                    rel = Path(actual).relative_to(base)
                    return cls(vm.joinpath(*rel.parts))

                def __truediv__(self, other):
                    return WinPath(self.p / str(other))

                def joinpath(self, *parts):
                    return WinPath(self.p.joinpath(*[str(p) for p in parts]))

                def __eq__(self, other):
                    return isinstance(other, WinPath) and self.p == other.p

                def __str__(self):
                    return str(self.p)

                def resolve(self, strict=False):
                    actual = self.actual()
                    resolved = actual.resolve(strict=strict)
                    redirected = ctx.hooks.get("resolve", lambda p: p)(actual)
                    if redirected != actual:
                        resolved = redirected
                    return WinPath.wrap(resolved)

                def is_file(self):
                    return self.actual().is_file()

                def is_dir(self):
                    return self.actual().is_dir()

                def is_symlink(self):
                    return self.actual().is_symlink()

                def read_bytes(self):
                    return self.actual().read_bytes()

            if windows:
                for key in ("LOCALAPPDATA", "SYSTEMROOT", "USERPROFILE", "GITHUB_WORKSPACE", "RUNNER_TEMP"):
                    env[key] = str(WinPath.wrap(env[key])).replace("\\", "/").lower()

            real_run = subprocess.run

            def run_child(cmd, **kwargs):
                captured.append(kwargs)
                if spawn_error is not None:
                    raise spawn_error
                kwargs = dict(kwargs)
                if windows:
                    self.assertEqual(WinPath(cmd[0]).actual(), py)
                    self.assertEqual(WinPath(kwargs["cwd"]).actual(), temp)
                    kwargs["cwd"] = str(temp)
                payload = json.loads(kwargs["input"])
                if windows and payload["directory"].lower().startswith("c:"):
                    # The child runs on Linux in this test; map only filesystem paths.
                    payload["directory"] = str(WinPath(payload["directory"]).actual())
                    payload["paths"] = {k: str(WinPath(v).actual()) for k, v in payload["paths"].items()}
                if corrupt_child:
                    name = payload["order"][0]
                    payload["sources"][name] = "eA=="
                kwargs["input"] = json.dumps(payload).encode("ascii")
                kwargs["env"] = dict(kwargs["env"])
                proc = real_run([sys.executable] + cmd[1:], capture_output=True, **kwargs)
                captured[-1] = {"child": proc, "payload": payload}
                if child_exit is not None:
                    return types.SimpleNamespace(returncode=child_exit)
                return proc

            real_import = builtins.__import__

            def importing(name, *args, **kwargs):
                if name == "subprocess":
                    return types.SimpleNamespace(run=run_child)
                if name == "urllib.request":
                    return types.SimpleNamespace(
                        request=types.SimpleNamespace(
                            HTTPRedirectHandler=urllib.request.HTTPRedirectHandler,
                            ProxyHandler=urllib.request.ProxyHandler,
                            HTTPSHandler=urllib.request.HTTPSHandler,
                            build_opener=fake_build_opener))
                if name == "pathlib" and windows:
                    return types.SimpleNamespace(Path=WinPath)
                return real_import(name, *args, **kwargs)

            stdout = io.StringIO()
            code = None
            PathClass = type(base)
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.dict(os.environ, env, clear=True))
                stack.enter_context(contextlib.redirect_stdout(stdout))
                if "read_error" in ctx.hooks and not windows:
                    original = PathClass.read_bytes
                    error = ctx.hooks["read_error"]

                    def read_bytes(p):
                        if p.parent == cand:
                            raise error
                        return original(p)

                    stack.enter_context(mock.patch.object(PathClass, "read_bytes", read_bytes))
                if "resolve" in ctx.hooks and not windows:
                    original_resolve = PathClass.resolve
                    hook = ctx.hooks["resolve"]

                    def resolve(p, strict=False):
                        result = original_resolve(p, strict=strict)
                        changed = hook(p)
                        return changed if changed != p else result

                    stack.enter_context(mock.patch.object(PathClass, "resolve", resolve))
                try:
                    exec(compile(script, "<workflow>", "exec"),
                         {"__builtins__": dict(vars(builtins), __import__=importing)})
                except SystemExit as exc:
                    code = exc.code
                leftover = [k for k in os.environ if k.startswith("GENERAL_LAB_")]

            child = captured[0].get("child") if captured else None
            self.last_fetches = list(fetches)
            result = types.SimpleNamespace(
                code=code, stdout=stdout.getvalue(), launched=len(captured),
                child=child.stdout.decode() if child else "",
                stderr=child.stderr.decode() if child else "",
                leftover=leftover,
                payload=captured[0].get("payload") if captured else None,
                fetches=list(fetches),
                root=root, base=base,
            )
            combined = result.stdout + result.child + result.stderr
            for secret in (PRIVATE, "synthetic-secret-value", "synthetic-deepseek-key", str(base)):
                self.assertNotIn(secret, combined)
            self.assertEqual(leftover, [])
            self.assertEqual(result.stderr, "")
            return result

    def assert_stop(self, r, job, code, stage=None):
        self.assertEqual(r.code, 2, r)
        output = r.stdout + r.child
        self.assertIn(JOBS[job] + " " + code, output, r)
        if stage:
            self.assertIn("stage=" + stage, output, r)
        self.assertNotIn("LAUNCH_STOP", output)

    def test_windows_style_paths_load_from_codeload_sha(self):
        for job in JOBS:
            with self.subTest(job=job):
                # The Windows working tree is absent or wrong: it must not matter.
                def broken_worktree(c):
                    for name in c.pins:
                        (c.cand / name).unlink()
                    c.env["GITHUB_WORKSPACE"] = str(c.base / "absent")
                r = self.launch(job, broken_worktree, windows=True, main=b"print('PROBE_OK')\n")
                self.assertEqual(r.code, 0, r)
                self.assertEqual(r.child.strip(), "PROBE_OK")
                for name, encoded in r.payload["sources"].items():
                    self.assertEqual(hashlib.sha256(base64.b64decode(encoded)).hexdigest(),
                                     r.payload["pins"][name])

    def test_success_both_launchers(self):
        for job in JOBS:
            with self.subTest(job=job):
                r = self.launch(job)
                self.assertEqual((r.code, r.child.strip(), r.stdout), (0, "PROBE_OK", ""), r)
                self.assertEqual(r.fetches, ["https://codeload.github.com/edmilsonalmeida-ai/general-comandante/zip/" + SHA])
                self.assertEqual(r.payload["directory"], D.rstrip("/"))
                for name in r.payload["order"]:
                    self.assertEqual(r.payload["paths"][name], D + name)

    def test_offline_noop_without_workspace_or_checkout(self):
        # No GITHUB_WORKSPACE at all and no candidate files on disk: still loads by SHA.
        def no_workspace(c):
            c.env.pop("GITHUB_WORKSPACE")
            import shutil
            shutil.rmtree(c.root)
        for job in JOBS:
            with self.subTest(job=job):
                r = self.launch(job, no_workspace)
                self.assertEqual((r.code, r.child.strip()), (0, "PROBE_OK"), r)
        wf = WF.read_text(encoding="utf-8")
        pre = wf[wf.index("  codex_preflight_lab:"):]
        self.assertNotIn("actions/checkout", pre)
        for job in JOBS:
            self.assertNotIn("GITHUB_WORKSPACE" + chr(34), script_for(job))
            self.assertNotIn("OUTER_WORKTREE_READ", script_for(job))

    def test_sha_binding_is_required_before_download(self):
        cases = [
            (lambda c: c.env.pop("GITHUB_SHA"), "LAUNCH_ENV_MISSING_GITHUB_SHA"),
            (lambda c: c.env.update(GITHUB_SHA="main"), "LAUNCH_SOURCE_SHA_REFUSED"),
            (lambda c: c.env.update(GITHUB_WORKFLOW_SHA="0" * 40), "LAUNCH_SOURCE_SHA_REFUSED"),
            (lambda c: c.env.pop("GITHUB_WORKFLOW_SHA"), "LAUNCH_SOURCE_SHA_REFUSED"),
        ]
        for job in JOBS:
            for mutate, code in cases:
                with self.subTest(job=job, code=code):
                    r = self.launch(job, mutate)
                    self.assert_stop(r, job, code, "OUTER_SOURCE_SHA")
                    self.assertEqual((r.fetches, r.launched), ([], 0))

    def _rezip(self, ctx, pins, change):
        original = self.build_archive(ctx, pins, None)
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
            for info in src.infolist():
                data = src.read(info)
                dst.writestr(info, data)
                info.create_system, info.external_attr = 0, 0
            change(dst, "general-comandante-" + SHA + "/" + D, list(pins))
        return out.getvalue()

    def test_archive_negative_cases_are_closed(self):
        def missing(dst, prefix, pins):
            pass

        def drop_member(ctx, pins):
            original = self.build_archive(ctx, pins, None)
            out = io.BytesIO()
            target = "general-comandante-" + SHA + "/" + D + list(pins)[0]
            with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w") as dst:
                for info in src.infolist():
                    if info.filename != target:
                        dst.writestr(info, src.read(info))
            return out.getvalue()

        def duplicate(ctx, pins):
            def add(dst, prefix, names):
                info = zipfile.ZipInfo(prefix + names[0])
                info.create_system = 0
                dst.writestr(info, (CANDIDATE / names[0]).read_bytes())
            return self._rezip(ctx, pins, add)

        def symlink(ctx, pins):
            original = self.build_archive(ctx, pins, None)
            out = io.BytesIO()
            target = "general-comandante-" + SHA + "/" + D + list(pins)[0]
            with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w") as dst:
                for info in src.infolist():
                    if info.filename == target:
                        link = zipfile.ZipInfo(target)
                        link.create_system = 3
                        link.external_attr = (stat.S_IFLNK | 0o777) << 16
                        dst.writestr(link, b"elsewhere.py")
                    else:
                        dst.writestr(info, src.read(info))
            return out.getvalue()

        def directory(ctx, pins):
            original = self.build_archive(ctx, pins, None)
            out = io.BytesIO()
            target = "general-comandante-" + SHA + "/" + D + list(pins)[0]
            with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w") as dst:
                for info in src.infolist():
                    if info.filename == target:
                        d = zipfile.ZipInfo(target + "/")
                        dst.writestr(d, b"")
                    else:
                        dst.writestr(info, src.read(info))
            return out.getvalue()

        def wrong_sha_prefix(ctx, pins):
            return self.build_archive(ctx, pins, None).replace(
                ("general-comandante-" + SHA).encode(), ("general-comandante-" + "f" * 40).encode())

        def pin_mismatch(ctx, pins):
            original = self.build_archive(ctx, pins, None)
            out = io.BytesIO()
            target = "general-comandante-" + SHA + "/" + D + list(pins)[0]
            with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w") as dst:
                for info in src.infolist():
                    data = src.read(info)
                    if info.filename == target:
                        data = data + b"\n# changed\n"
                    dst.writestr(info, data)
                    info.create_system, info.external_attr = 0, 0
            return out.getvalue()

        cases = [
            (drop_member, "LAUNCH_SOURCE_MISSING", "OUTER_SOURCE_ARCHIVE"),
            (duplicate, "LAUNCH_SOURCE_DUPLICATE", "OUTER_SOURCE_ARCHIVE"),
            (symlink, "LAUNCH_SOURCE_NOT_REGULAR", "OUTER_SOURCE_ARCHIVE"),
            (directory, "LAUNCH_SOURCE_MISSING", "OUTER_SOURCE_ARCHIVE"),
            (wrong_sha_prefix, "LAUNCH_SOURCE_MISSING", "OUTER_SOURCE_ARCHIVE"),
            (pin_mismatch, "LAUNCH_PIN_MISMATCH", "OUTER_PIN_VERIFY"),
            (lambda c, p: b"not a zip", "LAUNCH_SOURCE_ARCHIVE_INVALID", "OUTER_SOURCE_ARCHIVE"),
            (lambda c, p: b"", "LAUNCH_SOURCE_ARCHIVE_SIZE", "OUTER_SOURCE_DOWNLOAD"),
            (lambda c, p: OSError(PRIVATE), "LAUNCH_SOURCE_DOWNLOAD_FAILED", "OUTER_SOURCE_DOWNLOAD"),
        ]
        for job in JOBS:
            for make, code, stage in cases:
                with self.subTest(job=job, code=code, case=getattr(make, "__name__", "lambda")):
                    r = self.launch(job, archive=make)
                    self.assert_stop(r, job, code, stage)
                    self.assertEqual(r.launched, 0)
                    self.assertNotIn(PRIVATE, r.stdout)

    def test_missing_environment_variables(self):
        for job in JOBS:
            for name in ("USERPROFILE", "LOCALAPPDATA", "SYSTEMROOT", "RUNNER_TEMP"):
                with self.subTest(job=job, name=name):
                    r = self.launch(job, lambda c, n=name: c.env.pop(n))
                    self.assert_stop(r, job, "LAUNCH_ENV_MISSING_" + name)
                    self.assertEqual(r.launched, 0)

    def test_missing_and_noncanonical_paths(self):
        def remove(path_fn):
            return lambda c: path_fn(c).unlink()

        def redirect(target_fn, destination_fn):
            def mutate(c):
                target = target_fn(c)
                destination = destination_fn(c)
                c.hooks["resolve"] = lambda p: destination if p == target else p
            return mutate

        first = lambda c: c.cand / next(iter(c.pins))
        cases = [
            (remove(lambda c: c.py), "LAUNCH_VENV_MISSING", "OUTER_FIXED_PYTHON"),
            (redirect(lambda c: c.py, lambda c: c.base / "other-python.exe"),
             "LAUNCH_VENV_NONCANONICAL", "OUTER_FIXED_PYTHON"),
            (lambda c: c.temp.rmdir(), "LAUNCH_RUNNER_TEMP_MISSING", "OUTER_CLEAN_ENV"),
        ]
        for job in JOBS:
            for mutate, code, stage in cases:
                for windows in (False, True):
                    with self.subTest(job=job, code=code, windows=windows):
                        r = self.launch(job, mutate, windows=windows)
                        self.assert_stop(r, job, code, stage)
                        self.assertEqual(r.launched, 0)

    def test_os_errors_report_only_closed_codes(self):
        error = PermissionError(13, PRIVATE, PRIVATE)
        error.winerror = 5
        for job in JOBS:
            with self.subTest(job=job):
                r = self.launch(job, spawn_error=error)
                self.assert_stop(r, job, "LAUNCH_EXC_PermissionError", "OUTER_CHILD_START")

                class PrivateCustomError(Exception):
                    pass

                r = self.launch(job, spawn_error=PrivateCustomError("PRIVATE_UPPERCASE_VALUE"))
                self.assert_stop(r, job, "LAUNCH_EXC_UNKNOWN", "OUTER_CHILD_START")
                self.assertNotIn("PRIVATE", r.stdout)
                r = self.launch(job, spawn_error=RuntimeError("PRIVATE_UPPERCASE_VALUE"))
                self.assert_stop(r, job, "LAUNCH_EXC_RuntimeError", "OUTER_CHILD_START")
                self.assertNotIn("PRIVATE_UPPERCASE_VALUE", r.stdout)

    def test_child_bootstrap_reports_its_own_stage(self):
        for job in JOBS:
            with self.subTest(job=job):
                r = self.launch(job, main=("raise KeyError(" + repr(PRIVATE) + ")\n").encode())
                self.assert_stop(r, job, "LAUNCH_EXC_KeyError", "INNER_MODULE_EXEC")
                r = self.launch(job, main=b"import p5_nonexistent_module_for_test\n")
                self.assert_stop(r, job, "LAUNCH_EXC_ModuleNotFoundError", "INNER_MODULE_EXEC")
                r = self.launch(job, main=b"this is not valid python !!!\n")
                self.assert_stop(r, job, "LAUNCH_EXC_SyntaxError", "INNER_MODULE_COMPILE")
                r = self.launch(job, corrupt_child=True)
                self.assert_stop(r, job, "LAUNCH_PIN_MISMATCH", "INNER_PIN_VERIFY")
                r = self.launch(job, main=b"import p5_authority\nraise p5_authority.Stop('CONTEXT_REFUSED')\n")
                self.assert_stop(r, job, "CONTEXT_REFUSED", "INNER_MODULE_EXEC")
                r = self.launch(job, child_exit=3221225781)
                self.assertEqual(r.code, 3221225781, r)
                self.assertIn(JOBS[job] + " LAUNCH_CHILD_EXIT stage=OUTER_CHILD_EXIT exit=3221225781", r.stdout)

    def test_context_refusals_remain_closed(self):
        r = self.launch(mutate=lambda c: c.env.update(RUNNER_NAME="other"))
        self.assert_stop(r, "codex_preflight_lab", "CONTEXT_REFUSED", "OUTER_CONTEXT")
        r = self.launch(mutate=lambda c: c.env.update(OPENAI_API_KEY="synthetic"))
        self.assert_stop(r, "codex_preflight_lab", "PREFLIGHT_SECRET_PRESENT", "OUTER_CONTEXT")

    def test_pins_match_repository_and_paid_route_is_enabled(self):
        for job in JOBS:
            c = constants(script_for(job))
            for name, pin in c["PINS"].items():
                raw = (CANDIDATE / name).read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(hashlib.sha256(raw).hexdigest(), pin)
                self.assertLessEqual(len(raw), 131072)
        wf = WF.read_text(encoding="utf-8")
        paid = wf[wf.index("  supertest_l4_lab:"):wf.index("  codex_preflight_lab:")]
        self.assertNotIn("&& false", paid[:paid.index("    environment: lab")])
        self.assertIn("inputs.mode == 'p5_run'", paid[:paid.index("    environment: lab")])
        self.assertNotIn("actions/checkout", paid)
        self.assertNotIn("secrets.", wf[wf.index("  codex_preflight_lab:"):])
        sys.path.insert(0, str(CANDIDATE))
        import p5_authority
        import p5_runner
        self.assertIs(p5_authority.PAID_ROUTE_ENABLED, True)
        custody = constants(script_for("supertest_l4_lab"))
        self.assertNotIn("CUSTODY_PINS", custody)
        launcher_custody = {}
        for node in ast.parse(script_for("supertest_l4_lab")).body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "CUSTODY_PINS":
                launcher_custody = ast.literal_eval(node.value)
        self.assertEqual({k: tuple(v) for k, v in p5_runner.P2_CUSTODY_SOURCES.items()}, launcher_custody)
        for relative, pin in launcher_custody.values():
            self.assertEqual(hashlib.sha256((ROOT / relative).read_bytes()).hexdigest(), pin)

    def test_paid_launcher_delivers_pinned_custody_sources_without_checkout(self):
        def no_checkout(c):
            import shutil
            shutil.rmtree(c.root)
            c.env.pop("GITHUB_WORKSPACE", None)
        probe = (
            b"import sys, hashlib\n"
            b"src = sys.modules['p5_custody_sources'].SOURCES\n"
            b"print('CUSTODY', sorted(src), all(isinstance(v, bytes) for v in src.values()))\n"
        )
        r = self.launch("supertest_l4_lab", no_checkout, main=probe)
        self.assertEqual(r.code, 0, r)
        self.assertIn("CUSTODY ['core.p2_windows_acl35', 'core.p2_windows_filesystem35', 'core.p2_windows_store35', 'p5_p2_tls_probe'] True", r.child)
        for relative in CUSTODY_PATHS:
            self.assertIn(hashlib.sha256((ROOT / relative).read_bytes()).hexdigest(),
                          [hashlib.sha256(base64.b64decode(v)).hexdigest() for v in r.payload["custody"].values()])

    def test_paid_launcher_refuses_missing_or_changed_custody_source(self):
        target = "general-comandante-" + SHA + "/core/p2_windows_acl35.py"

        def drop(ctx, pins):
            original = self.build_archive(ctx, pins, None)
            out = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w") as dst:
                for info in src.infolist():
                    if info.filename != target:
                        dst.writestr(info, src.read(info))
                        info.create_system, info.external_attr = 0, 0
            return out.getvalue()

        def change(ctx, pins):
            original = self.build_archive(ctx, pins, None)
            out = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w") as dst:
                for info in src.infolist():
                    data = src.read(info)
                    if info.filename == target:
                        data += b"\n# changed\n"
                    dst.writestr(info, data)
                    info.create_system, info.external_attr = 0, 0
            return out.getvalue()

        r = self.launch("supertest_l4_lab", archive=drop)
        self.assert_stop(r, "supertest_l4_lab", "LAUNCH_SOURCE_MISSING", "OUTER_SOURCE_ARCHIVE")
        self.assertEqual(r.launched, 0)
        r = self.launch("supertest_l4_lab", archive=change)
        self.assert_stop(r, "supertest_l4_lab", "LAUNCH_PIN_MISMATCH", "OUTER_PIN_VERIFY")
        self.assertEqual(r.launched, 0)


if __name__ == "__main__":
    unittest.main()
