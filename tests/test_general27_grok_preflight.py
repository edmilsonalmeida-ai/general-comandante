"""Offline tests for the GENERAL #27 Grok-only preflight. No model, network, credentials or Neon."""
import ast
import base64
import hashlib
import io
import json
import shutil
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github/workflows/general27-grok-preflight-lab.yml"
CAND = ROOT / "experimentos/general27/grok_preflight"
sys.path.insert(0, str(CAND))
import grok_session as gs  # noqa: E402
import grok_preflight as gp  # noqa: E402

SHA = "94381a1471620c7880c70027cefa718ff7209a28"


def base_env(profile):
    return {
        "GITHUB_ACTIONS": "true",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_REPOSITORY": "edmilsonalmeida-ai/general-comandante",
        "GITHUB_REPOSITORY_ID": "1389293938",
        "GITHUB_REPOSITORY_OWNER": "edmilsonalmeida-ai",
        "GITHUB_ACTOR": "edmilsonalmeida-ai",
        "GITHUB_ACTOR_ID": "334182461",
        "GITHUB_TRIGGERING_ACTOR": "edmilsonalmeida-ai",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_RUN_ID": "123456",
        "GITHUB_SHA": SHA,
        "GITHUB_WORKFLOW_SHA": SHA,
        "RUNNER_ENVIRONMENT": "self-hosted",
        "RUNNER_OS": "Windows",
        "RUNNER_ARCH": "X64",
        "RUNNER_NAME": "GENERAL-LAB-WINDOWS",
        "G27_MODE": "grok_preflight",
        "USERPROFILE": str(profile),
        "SYSTEMROOT": "C:\\Windows",
    }


def stream(session_id, model="grok-4.7", text='{"preflight":"ok"}', *, api="oauth", tools=False,
           model_usage=None, cost=None, turns=1, assistant_model=None, session_override=None):
    sid = session_override or session_id
    lines = [{"type": "system", "subtype": "init", "session_id": sid, "apiKeySource": api,
              "model": model, "cwd": "x", "tools": ["read_file"]}]
    content = [{"type": "thinking", "thinking": "..."}]
    if tools:
        content.append({"type": "tool_use", "id": "c1", "name": "read_file", "input": {}})
    content.append({"type": "text", "text": text})
    lines.append({"type": "assistant", "message": {"role": "assistant", "model": assistant_model or model,
                  "content": content}, "parent_tool_use_id": None, "session_id": sid})
    if tools:
        lines.append({"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "c1", "content": "denied"}]}, "session_id": sid})
    res = {"type": "result", "subtype": "success", "is_error": False, "num_turns": turns,
           "result": text, "stop_reason": "end_turn", "session_id": sid,
           "usage": {"input_tokens": 900, "output_tokens": 8, "cache_read_input_tokens": 100,
                     "cache_creation_input_tokens": 0},
           "modelUsage": model_usage if model_usage is not None else {model: {"inputTokens": 900, "outputTokens": 8}}}
    if cost is not None:
        res["total_cost_usd"] = cost
    lines.append(res)
    return "\n".join(json.dumps(x) for x in lines) + "\n"


class FakeProc:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout, self.stderr, self.returncode = stdout, stderr, returncode


class FakeGrok:
    """Simulates grok.exe: --version and one headless call that writes its own session summary."""

    def __init__(self, home, *, version="grok 1.0.122 (abc1234) [stable]", model="grok-4.7",
                 summary_model=None, write_summary=True, timeout=False, returncode=0, stderr="", **kw):
        self.home = Path(home)
        self.version = version
        self.model = model
        self.summary_model = summary_model
        self.write_summary = write_summary
        self.timeout = timeout
        self.returncode = returncode
        self.stderr = stderr
        self.kw = kw
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((list(cmd), dict(kwargs)))
        if cmd[1:] == ["--version"]:
            return FakeProc(self.version + "\n")
        if self.timeout:
            raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout"))
        sid = cmd[cmd.index("--session-id") + 1]
        cwd = cmd[cmd.index("--cwd") + 1]
        if self.write_summary:
            d = self.home / "sessions" / gs.encode_cwd_dirname(cwd) / sid
            d.mkdir(parents=True, exist_ok=True)
            (d / "summary.json").write_text(json.dumps({
                "info": {"id": sid, "cwd": cwd},
                "current_model_id": self.summary_model or self.kw.get("model", self.model),
            }), encoding="utf-8")
        out = stream(sid, model=self.model, **self.kw)
        return FakeProc(out, self.stderr, self.returncode)


class GrokPreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.profile = Path(self.tmp.name)
        self.home = self.profile / ".grok"
        (self.home / "bin").mkdir(parents=True)
        (self.home / "bin" / "grok.exe").write_bytes(b"MZ fake grok")
        (self.home / "auth.json").write_text("SYNTHETIC-NOT-A-CREDENTIAL", encoding="utf-8")
        self.env = base_env(self.profile)

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, fake=None, env=None):
        fake = fake or FakeGrok(self.home)
        t = gs.GrokQuotaTransport(env or self.env, runner_fn=fake, python_exe=sys.executable)
        return gp.run_preflight(env or self.env, transport=t), fake

    def stop_code(self, fn):
        with self.assertRaises(gs.Stop) as cm:
            fn()
        return cm.exception.args[0]

    def test_pass(self):
        (marker, result), fake = self.run_with()
        self.assertEqual(marker, "GROK_PREFLIGHT_PASS")
        self.assertEqual(result["model_recorded"], "grok-4.7")
        self.assertEqual(result["grok_cli_version"], "1.0.122")
        self.assertEqual(result["input_tokens"], 1000)
        self.assertEqual(result["output_tokens"], 8)
        for k in ("api_key_used", "tools_used", "neon_used", "deepseek_used", "permit_used"):
            self.assertIs(result[k], False)
        for k in ("grok_exe_sha256", "python_sha256", "grok_session_id_sha256", "grok_evidence_sha256"):
            self.assertRegex(result[k], r"^[a-f0-9]{64}$")
        model_calls = [c for c, _ in fake.calls if "-p" in c]
        self.assertEqual(len(model_calls), 1)
        cmd = model_calls[0]
        for forbidden in ("--always-approve", "--yolo", "--resume", "-r", "--continue", "-c", "-m", "--model"):
            self.assertNotIn(forbidden, cmd)
        self.assertIn("streaming-messages-json", cmd)
        self.assertIn("--no-auto-update", cmd)
        self.assertEqual(cmd[-1], gp.PREFLIGHT_PROMPT)

    def test_answer_unexpected(self):
        (marker, _), _ = self.run_with(FakeGrok(self.home, text="preflight ok"))
        self.assertEqual(marker, "GROK_PREFLIGHT_ANSWER_UNEXPECTED")

    def test_no_credential_file_access(self):
        opened = []
        real_open, real_os_open = open, os.open

        def rec_open(file, *a, **k):
            opened.append(str(file))
            return real_open(file, *a, **k)

        def rec_os_open(path, *a, **k):
            opened.append(str(path))
            return real_os_open(path, *a, **k)

        with mock.patch("builtins.open", rec_open), mock.patch("os.open", rec_os_open):
            self.run_with()
        self.assertTrue(opened)
        for p in opened:
            self.assertNotIn("auth.json", p)
            self.assertNotIn("mcp_credentials", p)

    def test_api_key_refused_before_any_call(self):
        for key in ("XAI_API_KEY", "GROK_CODE_XAI_API_KEY", "xai_api_key"):
            env = dict(self.env, **{key: "synthetic"})
            fake = FakeGrok(self.home)
            code = self.stop_code(lambda: self.run_with(fake, env))
            self.assertEqual(code, "GROK_API_KEY_PRESENT")
            self.assertEqual(fake.calls, [])

    def test_api_key_source_user_stops(self):
        code = self.stop_code(lambda: self.run_with(FakeGrok(self.home, api="user")))
        self.assertEqual(code, "GROK_API_KEY_PRESENT")

    def test_tool_request_stops(self):
        code = self.stop_code(lambda: self.run_with(FakeGrok(self.home, tools=True)))
        self.assertEqual(code, "GROK_TOOL_REQUESTED")
        self.assertEqual(gp.CODE_MAP[code], "GROK_TOOL_REQUESTED")

    def test_model_allowlist(self):
        for m in ("grok-4.7", "grok-4.6", "grok-4.5"):
            (marker, _), _ = self.run_with(FakeGrok(self.home, model=m))
            self.assertEqual(marker, "GROK_PREFLIGHT_PASS")
        for m in ("composer-2.5", "claude-sonnet-5", "gpt-6.3-astra", "grok-4.7-fast"):
            code = self.stop_code(lambda: self.run_with(FakeGrok(self.home, model=m)))
            self.assertEqual(code, "GROK_MODEL_NOT_ALLOWLISTED", m)
        code = self.stop_code(lambda: self.run_with(FakeGrok(
            self.home, model_usage={"grok-4.7": {}, "composer-2.5": {}})))
        self.assertEqual(code, "GROK_MODEL_NOT_ALLOWLISTED")
        code = self.stop_code(lambda: self.run_with(FakeGrok(self.home, summary_model="grok-4.5")))
        self.assertEqual(code, "GROK_MODEL_MISMATCH")

    def test_missing_evidence_stops(self):
        code = self.stop_code(lambda: self.run_with(FakeGrok(self.home, write_summary=False)))
        self.assertEqual(code, "GROK_MODEL_UNREPORTED")
        other = str(uuid.uuid4())
        code = self.stop_code(lambda: self.run_with(FakeGrok(self.home, session_override=other)))
        self.assertEqual(code, "GROK_SESSION_MISMATCH")

    def test_positive_cost_stops(self):
        code = self.stop_code(lambda: self.run_with(FakeGrok(self.home, cost=0.002)))
        self.assertEqual(code, "GROK_BILLING_SIGNAL")

    def test_timeout_no_retry(self):
        fake = FakeGrok(self.home, timeout=True)
        code = self.stop_code(lambda: self.run_with(fake))
        self.assertEqual(code, "GROK_TIMEOUT")
        self.assertEqual(len([c for c, _ in fake.calls if "-p" in c]), 1)

    def test_version_gate(self):
        self.assertEqual(self.stop_code(lambda: self.run_with(FakeGrok(self.home, version="grok 0.2.101"))),
                         "GROK_CLI_TOO_OLD")
        self.assertEqual(self.stop_code(lambda: self.run_with(FakeGrok(self.home, version="unknown"))),
                         "GROK_CLI_VERSION_UNKNOWN")

    def test_cli_missing(self):
        (self.home / "bin" / "grok.exe").unlink()
        self.assertEqual(self.stop_code(lambda: self.run_with()), "GROK_CLI_MISSING")

    def test_auth_failure_classification(self):
        fake = FakeGrok(self.home, returncode=1, stderr="Not signed in. Run grok login")
        self.assertEqual(self.stop_code(lambda: self.run_with(fake)), "GROK_AUTH_MISSING_OR_EXPIRED")

    def test_context_refusals(self):
        env = dict(self.env, GITHUB_RUN_ATTEMPT="2")
        self.assertEqual(self.stop_code(lambda: self.run_with(env=env)), "CONTEXT_REFUSED")
        env = dict(self.env, GENERAL_LAB_P5_DEEPSEEK_API_KEY="x")
        self.assertEqual(self.stop_code(lambda: self.run_with(env=env)), "PREFLIGHT_SECRET_PRESENT")
        env = dict(self.env, GROK_HOME=str(self.profile / "other"))
        self.assertEqual(self.stop_code(lambda: self.run_with(env=env)), "GROK_HOME_OVERRIDE_REFUSED")

    def test_child_env_clean(self):
        (_, _), fake = self.run_with()
        for _, kw in fake.calls:
            env = kw["env"]
            self.assertNotIn("XAI_API_KEY", env)
            self.assertEqual(env["GROK_CLAUDE_HOOKS_ENABLED"], "false")
            self.assertNotIn("GROK_FOLDER_TRUST", env)

    def test_no_forbidden_imports(self):
        banned = ("p5_runner", "p5_authority", "p5_codex_session", "psycopg", "psycopg2", "neon", "deepseek")
        for name in ("grok_session.py", "grok_preflight.py"):
            tree = ast.parse((CAND / name).read_text(encoding="utf-8"))
            mods = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods += [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    mods.append(node.module or "")
            for m in mods:
                self.assertFalse(any(b in m.lower() for b in banned), (name, m))


def launcher_script():
    wf = WF.read_text(encoding="utf-8")
    begin = wf.index("        run: |\n") + len("        run: |\n")
    return textwrap.dedent(wf[begin:])


class LauncherTests(unittest.TestCase):
    def test_workflow_guards(self):
        wf = WF.read_text(encoding="utf-8")
        self.assertNotIn("secrets.", wf)
        self.assertIn("environment: lab", wf)
        self.assertIn("github.ref == 'refs/heads/main'", wf)
        self.assertIn("github.actor_id == '334182461'", wf)
        self.assertIn("github.run_attempt == '1'", wf)
        self.assertIn("runs-on: [self-hosted, Windows, X64, general-lab]", wf)
        self.assertNotIn("actions/checkout", wf)
        self.assertEqual(wf.count("  grok_preflight_lab:"), 1)
        p5 = (ROOT / ".github/workflows/general26-p5-supertest-l4-lab.yml").read_text(encoding="utf-8")
        self.assertNotIn("grok", p5.lower())

    def test_pins_match_sources(self):
        pins = None
        for node in ast.parse(launcher_script()).body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "PINS":
                pins = ast.literal_eval(node.value)
        self.assertEqual(set(pins), {"grok_session.py", "grok_preflight.py"})
        for name, digest in pins.items():
            self.assertEqual(hashlib.sha256((CAND / name).read_bytes()).hexdigest(), digest)

    def _archive(self):
        buf = io.BytesIO()
        prefix = "general-comandante-" + SHA + "/experimentos/general27/grok_preflight/"
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name in ("grok_session.py", "grok_preflight.py"):
                info = zipfile.ZipInfo(prefix + name)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, (CAND / name).read_bytes())
                info.create_system = 0
                info.external_attr = 0
        return buf.getvalue()

    def run_launcher(self, extra_env):
        """Run the workflow launcher in a subprocess; fake only the codeload download."""
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "local"
            py = local / "GENERAL" / "operador-venv" / "Scripts" / "python.exe"
            py.parent.mkdir(parents=True)
            shutil.copy(sys.executable, py)
            archive = Path(tmp) / "src.zip"
            archive.write_bytes(self._archive())
            harness = Path(tmp) / "harness.py"
            harness.write_text(
                "import io, sys, urllib.request\n"
                "archive = open(sys.argv[1], 'rb').read()\n"
                "url = 'https://codeload.github.com/edmilsonalmeida-ai/general-comandante/zip/" + SHA + "'\n"
                "class Resp(io.BytesIO):\n"
                "    status = 200\n"
                "    def geturl(self):\n"
                "        return url\n"
                "class Opener:\n"
                "    def open(self, u, timeout=None):\n"
                "        return Resp(archive)\n"
                "urllib.request.build_opener = lambda *a: Opener()\n"
                "exec(compile(open(sys.argv[2], encoding='utf-8').read(), 'launcher', 'exec'), {'__name__': '__main__'})\n",
                encoding="utf-8",
            )
            script = Path(tmp) / "launcher.py"
            script.write_text(launcher_script(), encoding="utf-8")
            env = dict(base_env(tmp))
            env.update({"RUNNER_TEMP": tmp, "LOCALAPPDATA": str(local), "PATH": os.environ.get("PATH", "")})
            env.update(extra_env)
            proc = subprocess.run([sys.executable, str(harness), str(archive), str(script)],
                                  env=env, capture_output=True, text=True, timeout=120)
            return proc.returncode, proc.stdout

    def test_launcher_refuses_api_key(self):
        code, out = self.run_launcher({"XAI_API_KEY": "synthetic"})
        self.assertEqual(code, 2)
        self.assertIn("GROK_PREFLIGHT_STOP GROK_API_KEY_PRESENT", out)

    def test_launcher_refuses_secret(self):
        code, out = self.run_launcher({"GENERAL_LAB_P5_DEEPSEEK_API_KEY": "synthetic"})
        self.assertEqual(code, 2)
        self.assertIn("PREFLIGHT_SECRET_PRESENT", out)

    def test_launcher_loads_by_sha_and_reaches_platform_gate(self):
        # On Linux the loaded preflight stops at its Windows/venv PLATFORM gate, which proves
        # the pinned bytes were fetched from the codeload ZIP, verified and executed.
        code, out = self.run_launcher({})
        self.assertEqual(code, 2)
        self.assertIn(chr(34).join(["GROK_PREFLIGHT_STOP {", "stop_code", ":", "PLATFORM", "}"]), out)
        self.assertNotIn("LAUNCH_PIN_MISMATCH", out)
        self.assertNotIn("LAUNCH_SOURCE", out)


if __name__ == "__main__":
    unittest.main()
