r"""Shared Codex (ChatGPT Plus quota) invocation and session-record model evidence for P5.

Used by BOTH the real P5 runner (p5_runner.py) and the Codex-only preflight
(p5_codex_preflight.py), so the preflight exercises exactly the same invocation path.

This module deliberately contains NO Neon/PostgreSQL and NO DeepSeek code and imports
only the Python standard library plus p5_authority (pure validation/plan constants).
"""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

if "p5_authority" not in sys.modules:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
import p5_authority as auth

CODEX_MINIMAL_ENV = frozenset(
    {
        "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "USERPROFILE", "LOCALAPPDATA",
        "APPDATA", "PROGRAMDATA", "PROGRAMFILES", "TEMP", "TMP", "USERNAME",
        "COMPUTERNAME", "HOMEDRIVE", "HOMEPATH", "COMSPEC",
    }
)
CHATGPT_LOGIN_RE = re.compile(r"^Logged in (?:using|with) ChatGPT\b", re.I)


def clean_codex_env(env):
    """Minimal Codex environment: no secrets, inherited PATH, proxies or overrides."""
    clean = {k.upper(): v for k, v in env.items() if k.upper() in CODEX_MINIMAL_ENV}
    system = clean.get("SYSTEMROOT", "")
    if system:
        node_dir = Path(Path(system).anchor) / "Program Files" / "nodejs"
        clean["PATH"] = str(node_dir) + os.pathsep + str(Path(system) / "System32")
    return clean



def build_codex_base_cfg():
    """Exact 2026-12-09 ChatGPT login config flags (runs 48397570082 & 48404199484)."""
    return [
        "-c",
        'forced_login_method="chatgpt"',
        "-c",
        'model_provider="openai"',
        "-c",
        'chatgpt_base_url="https://chatgpt.com/backend-api/"',
    ]


def build_codex_exec_args(node_exe, codex_bin, prompt_text):
    """2026-12-09 read-only, no-tool Codex exec arguments, with two changes:

    - neither the model nor the reasoning effort is passed: Codex selects both;
    - ``--ephemeral`` is dropped so Codex persists its own rollout JSONL
      (``sessions/YYYY/MM/DD/rollout-*-<thread_id>.jsonl``) whose ``turn_context``
      records the model. Codex stores it in the user's native CODEX_HOME;
      this code reads only the new session, read-only, and never deletes it.
    """
    return [
        str(node_exe),
        str(codex_bin),
        *build_codex_base_cfg(),
        "--ask-for-approval",
        "never",
        "--sandbox",
        "read-only",
        "exec",
        "--json",
        "--ignore-user-config",
        "--skip-git-repo-check",
        "-c",
        'web_search="disabled"',
        "-c",
        "features.shell_tool=false",
        "-c",
        "features.plugins=false",
        "-c",
        "features.codex_hooks=false",
        "-c",
        "mcp_servers={}",
        prompt_text,
    ]



def resolve_codex_home(env):
    """Fixed native Codex home. Codex manages its own login; this code never opens credentials."""
    profile = env.get("USERPROFILE", "")
    auth.req(bool(profile), "CODEX_AUTH_HOME_UNAVAILABLE")
    home = Path(profile) / ".codex"
    auth.req(home.is_absolute(), "CODEX_AUTH_HOME_UNAVAILABLE")
    for key, value in env.items():
        if key.upper() == "CODEX_HOME" and value:
            auth.req(Path(value) == home, "CODEX_HOME_OVERRIDE_REFUSED")
    return home


def fixed_node_candidates(env):
    system = ""
    for key, value in env.items():
        if key.upper() == "SYSTEMROOT":
            system = value
    auth.req(bool(system), "CODEX_NODE_UNAVAILABLE")
    return [Path(Path(system).anchor) / "Program Files" / "nodejs" / "node.exe"]


def _is_link(path):
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


def thread_id_from_jsonl(stdout):
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        if type(ev) is dict and ev.get("type") == "thread.started":
            tid = ev.get("thread_id")
            if type(tid) is str and auth.UUID_RE.fullmatch(tid) is not None:
                return tid.lower()
            return None
    return None


def _closed_recorded_model(model):
    """Keep only known model IDs; never carry arbitrary rollout text forward."""
    if type(model) is not str or not model:
        return None
    return model if model in auth.CODEX_MODEL_ALLOWLIST else "<NOT_ALLOWLISTED>"


def read_rollout_model_evidence(codex_home, thread_id, *, started_at=None, ended_at=None):
    """Extract ONLY model identifiers from the rollout Codex wrote for thread_id.

    Returns a closed dict: status + model strings + reroute flag + rollout sha256.
    Never returns prompt, answer, cwd, paths or auth material.
    """
    result = {
        "status": "MISSING",
        "thread_id": thread_id,
        "session_meta_ids": [],
        "turn_context_models": [],
        "session_configured_models": [],
        "token_usage_record_models": [],
        "session_meta_count": 0,
        "model_rerouted": False,
        "model_reroutes": [],
        "other_models": [],
        "rollout_sha256": None,
    }
    if thread_id is None:
        result["status"] = "THREAD_ID_MISSING"
        return result
    if (
        type(thread_id) is not str
        or auth.UUID_RE.fullmatch(thread_id) is None
        or started_at is None
        or ended_at is None
    ):
        result["status"] = "THREAD_ID_MISSING" if thread_id is None else "TIME_WINDOW_MISSING"
        return result
    first, last = int(started_at), int(ended_at)
    if last < first or last - first > auth.CODEX_CALL_TIMEOUT_SECONDS + 30:
        result["status"] = "TIME_WINDOW_INVALID"
        return result

    # Codex names the file rollout-YYYY-MM-DDThh-mm-ss-<thread_id>.jsonl (local time).
    # Probe only the exact names for this thread during this call: no directory listing.
    sessions = Path(codex_home) / "sessions"
    matches = []
    try:
        for second in range(first, last + 1):
            stamp = datetime.fromtimestamp(second)
            year = sessions / stamp.strftime("%Y")
            month = year / stamp.strftime("%m")
            day = month / stamp.strftime("%d")
            base = day / ("rollout-" + stamp.strftime("%Y-%m-%dT%H-%M-%S") + "-" + thread_id + ".jsonl")
            if os.path.lexists(Path(str(base) + ".zst")):
                result["status"] = "COMPRESSED_UNSUPPORTED"
                return result
            if os.path.lexists(base):
                chain = [Path(codex_home), sessions, year, month, day, base]
                if any(_is_link(p) for p in chain):
                    result["status"] = "UNREADABLE"
                    return result
                matches.append(base)
        if not matches:
            return result
        if len(matches) > 1:
            result["status"] = "AMBIGUOUS"
            return result
        path = matches[0]
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(str(path), flags)
        with os.fdopen(fd, "rb") as fh:
            opened = os.fstat(fh.fileno())
            current = os.lstat(path)
            if (
                not stat.S_ISREG(opened.st_mode)
                or (opened.st_dev, opened.st_ino) != (current.st_dev, current.st_ino)
                or opened.st_nlink != 1
            ):
                result["status"] = "UNREADABLE"
                return result
            raw = fh.read(8_388_608 + 1)
    except OSError:
        result["status"] = "UNREADABLE"
        return result
    if len(raw) > 8_388_608:
        result["status"] = "TOO_LARGE"
        return result
    result["rollout_sha256"] = hashlib.sha256(raw).hexdigest()
    meta_ids, tc_models, sc_models, tur_models = [], [], [], []
    routes, other_models = [], []
    meta_count = 0
    rerouted = False
    for line in raw.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            result["status"] = "MALFORMED"
            return result
        if type(rec) is not dict:
            result["status"] = "MALFORMED"
            return result
        rtype = rec.get("type")
        payload = rec.get("payload")
        if type(payload) is not dict:
            result["status"] = "MALFORMED"
            return result
        if rtype == "session_meta":
            meta_count += 1
            for key in ("id", "session_id"):
                v = payload.get(key)
                if type(v) is str:
                    meta_ids.append(v.lower()[:64])
            if payload.get("model") is not None:
                other_models.append(_closed_recorded_model(payload.get("model")))
        elif rtype == "turn_context":
            tc_models.append(_closed_recorded_model(payload.get("model")))
            collaboration = payload.get("collaboration_mode")
            if collaboration is not None:
                settings = collaboration.get("settings") if type(collaboration) is dict else None
                if type(settings) is not dict:
                    result["status"] = "MALFORMED"
                    return result
                if settings.get("model") is not None:
                    other_models.append(_closed_recorded_model(settings.get("model")))
        elif rtype == "token_usage_record":
            m = payload.get("model")
            if m is not None:
                closed = _closed_recorded_model(m)
                if not tur_models or tur_models[-1] != closed:
                    tur_models.append(closed)
        elif rtype == "event_msg":
            ptype = payload.get("type")
            if ptype == "session_configured":
                sc_models.append(_closed_recorded_model(payload.get("model")))
            elif ptype == "thread_settings_applied":
                settings = payload.get("thread_settings")
                if type(settings) is not dict:
                    result["status"] = "MALFORMED"
                    return result
                other_models.append(_closed_recorded_model(settings.get("model")))
            elif ptype == "model_reroute":
                rerouted = True
                routes.append(
                    {
                        "from_model": _closed_recorded_model(payload.get("from_model")),
                        "to_model": _closed_recorded_model(payload.get("to_model")),
                    }
                )
    # Never truncate away a model that could be outside the allowlist.
    unique_other = []
    for m in other_models:
        if m not in unique_other:
            unique_other.append(m)
    other_models = unique_other
    if any(len(x) > 32 for x in (tc_models, sc_models, tur_models, routes)):
        result["status"] = "MALFORMED"
        return result
    result.update(
        status="FOUND",
        session_meta_ids=sorted(set(meta_ids))[:8],
        turn_context_models=tc_models[:32],
        session_configured_models=sc_models[:32],
        token_usage_record_models=tur_models[:32],
        session_meta_count=meta_count,
        model_rerouted=rerouted,
        model_reroutes=routes,
        other_models=other_models,
    )
    return result


class CodexQuotaTransport:
    """Invokes the installed Windows Codex CLI via personal ChatGPT Plus login.

    Never reads an OpenAI API key, never falls back to OpenAI API, never retries,
    and always runs in an isolated temporary directory (never the repo checkout).
    """

    def __init__(self, env, *, runner_fn=subprocess.run):
        local = env.get("LOCALAPPDATA", "")
        auth.req(bool(local), "CODEX_PROFILE_UNAVAILABLE")
        pkg_dir = Path(local) / "GENERAL" / "tools" / "codex" / "node_modules" / "@openai" / "codex"
        bin_path = pkg_dir / "bin" / "codex.js"
        auth.req(bin_path.is_file() and not bin_path.is_symlink(), "CODEX_INSTALL_MISSING")
        node = None
        for cand in fixed_node_candidates(env):
            if cand.is_file() and not _is_link(cand):
                node = str(cand)
                break
        auth.req(bool(node), "CODEX_NODE_UNAVAILABLE")
        self.node_exe = str(node)
        self.codex_bin = str(bin_path)
        self.real_codex_home = resolve_codex_home(env)
        self.clean_env = clean_codex_env(env)
        self.clean_env["CODEX_HOME"] = str(self.real_codex_home)
        self.expected_binaries = None
        self.seen_threads = set()
        self._runner_fn = runner_fn
        self.cli_version = None
        pkg_json = pkg_dir / "package.json"
        if pkg_json.is_file() and not pkg_json.is_symlink():
            try:
                parsed = json.loads(pkg_json.read_text(encoding="utf-8"))
                if (
                    type(parsed) is dict
                    and parsed.get("name", "@openai/codex") == "@openai/codex"
                ):
                    self.cli_version = auth.closed_codex_cli_version(parsed.get("version"))
            except Exception:
                self.cli_version = None

    def preflight_cli_version(self):
        # Read-only version gate before any model call.
        return auth.require_supported_codex_cli(self.cli_version)

    def preflight_chatgpt_login(self):
        """Confirm ChatGPT login BEFORE consuming the one-shot Neon permit."""
        cmd = [self.node_exe, self.codex_bin, *build_codex_base_cfg(), "login", "status"]
        try:
            proc = self._runner_fn(
                cmd,
                env=self.clean_env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=25,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise auth.Stop("CODEX_LOGIN_TIMEOUT") from None
        except OSError:
            raise auth.Stop("CODEX_LOGIN_FAILED") from None
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        ok = proc.returncode == 0 and any(
            CHATGPT_LOGIN_RE.search(line.strip()) is not None for line in combined.splitlines()
        )
        auth.req(ok, "CODEX_CHATGPT_LOGIN_NOT_CONFIRMED")

    def preflight_session_recording(self):
        """Codex uses its native login. No credential file is inspected or copied."""
        auth.req(self.real_codex_home.is_dir() and not _is_link(self.real_codex_home),
                 "CODEX_AUTH_HOME_UNAVAILABLE")

    def current_binaries(self):
        result = {}
        for key, path in (
            ("node_sha256", self.node_exe),
            ("codex_js_sha256", self.codex_bin),
            ("python_sha256", sys.executable),
        ):
            try:
                p = Path(path)
                auth.req(p.is_file() and not _is_link(p), "CODEX_BINARY_UNAVAILABLE")
                h = hashlib.sha256()
                with p.open("rb") as fh:
                    for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                        h.update(chunk)
                result[key] = h.hexdigest()
            except OSError:
                raise auth.Stop("CODEX_BINARY_UNAVAILABLE") from None
        return result

    def verify_binaries(self, expected=None):
        expected = self.expected_binaries if expected is None else expected
        auth.req(type(expected) is dict and set(expected) == set(auth.CODEX_BINARY_KEYS),
                 "CODEX_BINARY_PINS_REQUIRED")
        auth.req(self.current_binaries() == expected, "CODEX_BINARY_MISMATCH")
        return dict(expected)

    def call(self, body_bytes):
        """Execute one isolated, read-only, no-tool Codex call with no retries.

        The call uses the native Codex login and a fresh temporary working directory,
        without --ephemeral, so Codex writes its rollout in its native home.
        After the process exits, only the model evidence is extracted from
        the rollout matching the thread_id. No user file is deleted.
        """
        doc = auth.strict_json(body_bytes)
        auth.req(
            type(doc) is dict
            and doc.get("transport") == "codex_chatgpt_plus_quota"
            and doc.get("fallback_to_openai_api") is False
            and type(doc.get("system_prompt")) is str
            and type(doc.get("user_content")) is str,
            "CODEX_REQUEST_INVALID",
        )
        prompt_text = doc["system_prompt"] + "\n\n" + doc["user_content"]
        self.preflight_cli_version()
        if self.expected_binaries is not None:
            self.verify_binaries()
        cmd = build_codex_exec_args(self.node_exe, self.codex_bin, prompt_text)
        with tempfile.TemporaryDirectory(prefix="p5-codex-") as scratch:
            started_at = int(time.time())
            try:
                proc = self._runner_fn(
                    cmd,
                    cwd=scratch,
                    env=dict(self.clean_env),
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=auth.CODEX_CALL_TIMEOUT_SECONDS,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                raise auth.Stop("CODEX_TIMEOUT") from None
            except OSError:
                raise auth.Stop("CODEX_EXEC_FAILED") from None
            ended_at = int(time.time())
            thread_id = thread_id_from_jsonl(proc.stdout)
            if thread_id is not None:
                auth.req(thread_id not in self.seen_threads, "CODEX_ROLLOUT_THREAD_MISMATCH")
                self.seen_threads.add(thread_id)
            rollout_evidence = read_rollout_model_evidence(
                self.real_codex_home, thread_id, started_at=started_at, ended_at=ended_at
            )
        return auth.canonical_json(
            {
                "returncode": int(proc.returncode),
                "stdout": proc.stdout or "",
                "stderr": proc.stderr or "",
                "codex_cli_version": self.cli_version,
                "model_selection": auth.CODEX_MODEL_SELECTION,
                "rollout_model_evidence": rollout_evidence,
            }
        )
