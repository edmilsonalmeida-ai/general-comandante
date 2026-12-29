r"""Grok Build CLI (X subscription quota) invocation and session evidence for the GENERAL #27 Grok-only preflight.

LAB_ONLY. OPERATIONAL_GO=false. WRITE_ESCOLAR=NO_GO.

This module deliberately contains NO Neon/PostgreSQL, NO DeepSeek and NO P5 runner code.
It imports only the Python standard library.

Upstream facts used here (xai-org/grok-build, SOURCE_REV 559751fdcec02d413e4c57c8832ab275e4f44980,
and the official user guide shipped in crates/codegen/xai-grok-pager/docs/user-guide):
- Windows install: %USERPROFILE%\\.grok\\bin\\grok.exe (install.ps1, BinDir default).
- Headless: grok -p "executes with full tool access". Without --always-approve the headless
  client answers every permission request with Cancelled, BUT read/grep/web-search accesses are
  auto-approved as safe commands, so tools cannot be fully disabled. --tools "" parses to None.
  Mitigation: empty temp cwd, tool denylist, --disable-web-search, --no-subagents, --no-memory,
  --max-turns, and any tool event in the output => GROK_TOOL_REQUESTED.
- --output-format streaming-messages-json emits a system/init line carrying session_id, model
  and apiKeySource ("oauth" for the cached login, "user" for API key).
- -s/--session-id creates a NEW session with a client-chosen UUID, so the session directory
  ~/.grok/sessions/<urlencode(cwd)>/<session-id>/summary.json (field current_model_id)
  can be opened by exact path, without listing other sessions.
- Auth precedence: a valid cached login wins over XAI_API_KEY; without a valid login the API key
  is used. The preflight therefore refuses if an API key variable is present, and requires
  apiKeySource == "oauth".
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import urllib.parse
import uuid

GROK_CALL_TIMEOUT_SECONDS = 85
GROK_VERSION_TIMEOUT_SECONDS = 25
GROK_MIN_CLI_VERSION = "1.0.0"
# Owner preference (same as Codex): the client selects the model; the recorded model must be
# one of the first-party Grok models in the X subscription weekly pool. Composer 2.5 is in the
# pool but is not a Grok model; third-party models are paid from prepaid credit.
GROK_MODEL_SELECTION = "grok_cli_auto"
GROK_MODEL_ALLOWLIST = frozenset({"grok-4.7", "grok-4.6", "grok-4.5"})
GROK_MODEL_EVIDENCE_SOURCE = "GROK_CLI_STREAMING_MESSAGES_INIT_AND_SESSION_SUMMARY_MATCHED_TO_CLIENT_SESSION_ID"
GROK_BACKEND_MODEL_ATTESTATION = "NOT_ATTESTED"
GROK_BINARY_KEYS = ("grok_exe_sha256", "python_sha256")

UUID_RE = re.compile(r"^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}\Z", re.I)
VERSION_RE = re.compile(
    r"(?:^|\s)(?:grok\s+)?v?([0-9]{1,6})\.([0-9]{1,6})\.([0-9]{1,6})"
    r"(?:-([0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*))?(?=\s|\(|\[|$)",
    re.I,
)
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}\Z")

API_KEY_ENV = ("XAI_API_KEY", "GROK_CODE_XAI_API_KEY")

MINIMAL_ENV = frozenset(
    {
        "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "USERPROFILE", "LOCALAPPDATA",
        "APPDATA", "PROGRAMDATA", "PROGRAMFILES", "TEMP", "TMP", "USERNAME",
        "COMPUTERNAME", "HOMEDRIVE", "HOMEPATH", "COMSPEC",
    }
)
# Vendor-compat surfaces (Claude/Cursor/Codex skills, rules, agents, MCP, hooks) default ON.
# Documented env overrides turn them off for this child process only; nothing on disk changes.
COMPAT_OFF_ENV = {
    "GROK_" + vendor + "_" + surface + "_ENABLED": "false"
    for vendor in ("CLAUDE", "CURSOR", "CODEX")
    for surface in ("SKILLS", "RULES", "AGENTS", "MCPS", "HOOKS")
}
COMPAT_OFF_ENV["GROK_DISABLE_WEB_FETCH"] = "1"

DISALLOWED_TOOLS = (
    "run_terminal_cmd", "read_file", "search_replace", "list_dir", "grep",
    "web_search", "web_fetch", "task", "get_task_output", "kill_task",
    "todo_write", "ask_user_question", "memory_search", "memory_get",
    "search_tool", "use_tool", "spawn_subagent", "Agent",
)


class Stop(RuntimeError):
    pass


def req(ok, code):
    if not ok:
        raise Stop(code)


def _is_link(path):
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_grok_env(env):
    """Minimal environment for the Grok child: no secrets, proxies, API keys or GROK_HOME override."""
    clean = {k.upper(): v for k, v in env.items() if k.upper() in MINIMAL_ENV}
    system = clean.get("SYSTEMROOT", "")
    if system:
        clean["PATH"] = str(Path(system) / "System32")
    clean.update(COMPAT_OFF_ENV)
    return clean


def resolve_grok_home(env):
    """Fixed native Grok home. Grok manages its own login; this code never opens credentials."""
    profile = env.get("USERPROFILE", "")
    req(bool(profile), "GROK_AUTH_HOME_UNAVAILABLE")
    home = Path(profile) / ".grok"
    req(home.is_absolute(), "GROK_AUTH_HOME_UNAVAILABLE")
    for key, value in env.items():
        if key.upper() == "GROK_HOME" and value:
            req(Path(value) == home, "GROK_HOME_OVERRIDE_REFUSED")
    return home


def api_key_present(env):
    return any(v for k, v in env.items() if k.upper() in API_KEY_ENV)


def parse_cli_version(text):
    if type(text) is not str:
        return None
    for line in text.splitlines():
        m = VERSION_RE.search(line.strip())
        if m:
            return ((int(m.group(1)), int(m.group(2)), int(m.group(3))), m.group(4))
    return None


def closed_cli_version(parsed):
    if parsed is None:
        return None
    major, minor, patch = parsed[0]
    v = f"{major}.{minor}.{patch}"
    if parsed[1]:
        v += "-" + parsed[1]
    return v if len(v) <= 64 else None


def require_supported_cli(parsed):
    closed = closed_cli_version(parsed)
    code = None
    if closed is None:
        code = "GROK_CLI_VERSION_UNKNOWN"
    else:
        minimum = tuple(int(x) for x in GROK_MIN_CLI_VERSION.split("."))
        if parsed[0] < minimum or (parsed[0] == minimum and parsed[1] is not None):
            code = "GROK_CLI_TOO_OLD"
    if code is not None:
        exc = Stop(code)
        exc.grok_cli_version = closed
        raise exc
    return closed


def build_grok_args(grok_exe, prompt, cwd, session_id):
    """One headless call. Never --always-approve/--yolo, never resume/continue."""
    return [
        str(grok_exe),
        "--no-auto-update",
        "--cwd", str(cwd),
        "--session-id", session_id,
        "--output-format", "streaming-messages-json",
        "--disable-web-search",
        "--no-subagents",
        "--no-memory",
        "--no-plan",
        "--max-turns", "2",
        "--disallowed-tools", ",".join(DISALLOWED_TOOLS),
        "-p", prompt,
    ]


def _closed_model(model):
    if type(model) is not str or MODEL_RE.fullmatch(model) is None:
        return None
    return model if model in GROK_MODEL_ALLOWLIST else "<NOT_ALLOWLISTED>"


def _num(v):
    return v if type(v) is int and 0 <= v <= 100_000_000 else None


def parse_stream(stdout, expected_session_id):
    """Parse streaming-messages-json. Returns closed evidence; result_text stays internal."""
    ev = {
        "init_seen": False,
        "init_model": None,
        "api_key_source": None,
        "session_ids": set(),
        "assistant_models": [],
        "tool_events": 0,
        "result_seen": False,
        "result_is_error": None,
        "result_text": None,
        "stop_reason": None,
        "num_turns": None,
        "usage": {},
        "model_usage_models": [],
        "cost_present": False,
        "cost_positive": False,
        "cost_partial": False,
        "usage_incomplete": False,
        "error_seen": False,
        "malformed": False,
        "lines": 0,
    }
    texts = []
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line:
            continue
        ev["lines"] += 1
        if ev["lines"] > 5000:
            ev["malformed"] = True
            break
        try:
            obj = json.loads(line)
        except Exception:
            ev["malformed"] = True
            continue
        if type(obj) is not dict:
            ev["malformed"] = True
            continue
        sid = obj.get("session_id")
        if type(sid) is str:
            ev["session_ids"].add(sid.lower())
        t = obj.get("type")
        for key in ("total_cost_usd", "total_cost_usd_ticks"):
            if key in obj and obj.get(key) is not None:
                ev["cost_present"] = True
                v = obj.get(key)
                if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
                    ev["cost_positive"] = True
        if obj.get("cost_is_partial") is True:
            ev["cost_partial"] = True
        if obj.get("usage_is_incomplete") is True:
            ev["usage_incomplete"] = True
        mu = obj.get("modelUsage")
        if type(mu) is dict:
            for k, v in mu.items():
                ev["model_usage_models"].append(_closed_model(k))
                if type(v) is dict and isinstance(v.get("costUSD"), (int, float)) and not isinstance(v.get("costUSD"), bool) and v.get("costUSD") > 0:
                    ev["cost_positive"] = True
                    ev["cost_present"] = True
        if t == "system":
            if obj.get("subtype") == "init":
                ev["init_seen"] = True
                ev["init_model"] = _closed_model(obj.get("model"))
                src = obj.get("apiKeySource")
                ev["api_key_source"] = src if src in ("oauth", "user") else None
        elif t == "assistant":
            msg = obj.get("message")
            if type(msg) is not dict:
                ev["malformed"] = True
                continue
            if obj.get("parent_tool_use_id") is not None:
                ev["tool_events"] += 1
            if msg.get("model") is not None:
                ev["assistant_models"].append(_closed_model(msg.get("model")))
            content = msg.get("content")
            if type(content) is list:
                for block in content:
                    if type(block) is not dict:
                        continue
                    bt = block.get("type")
                    if bt == "text" and type(block.get("text")) is str:
                        texts.append(block.get("text"))
                    elif bt in ("tool_use", "server_tool_use", "tool_result", "web_search_tool_result"):
                        ev["tool_events"] += 1
        elif t == "user":
            msg = obj.get("message")
            content = msg.get("content") if type(msg) is dict else None
            if type(content) is list:
                for block in content:
                    if type(block) is dict and block.get("type") in ("tool_result", "web_search_tool_result"):
                        ev["tool_events"] += 1
        elif t == "result":
            ev["result_seen"] = True
            ev["result_is_error"] = obj.get("is_error")
            if type(obj.get("result")) is str:
                ev["result_text"] = obj.get("result")
            ev["stop_reason"] = obj.get("stop_reason") if type(obj.get("stop_reason")) is str else None
            ev["num_turns"] = _num(obj.get("num_turns"))
            usage = obj.get("usage")
            if type(usage) is dict:
                ev["usage"] = {
                    k: _num(usage.get(k))
                    for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                              "cache_creation_input_tokens", "reasoning_tokens")
                }
        elif t == "error":
            ev["error_seen"] = True
        elif t in ("tool_call", "tool_use"):
            ev["tool_events"] += 1
    if ev["result_text"] is None and texts:
        ev["result_text"] = "".join(texts)
    ev["session_matches"] = ev["session_ids"] == {expected_session_id.lower()}
    return ev


def encode_cwd_dirname(cwd):
    """Same as xai-grok-config encode_cwd_dirname for names <= 255 bytes (urlencoding crate:
    everything except ALPHA / DIGIT / '-' / '.' / '_' / '~')."""
    enc = urllib.parse.quote(str(cwd), safe="-._~")
    return enc if len(enc) <= 255 else None


def read_session_summary(grok_home, cwd, session_id):
    """Open ONLY summary.json of the client-chosen new session, read-only. No directory listing."""
    out = {"status": "MISSING", "current_model_id": None, "summary_sha256": None, "info_id_matches": None}
    if type(session_id) is not str or UUID_RE.fullmatch(session_id) is None:
        out["status"] = "SESSION_ID_INVALID"
        return out
    group = encode_cwd_dirname(cwd)
    if group is None:
        out["status"] = "CWD_ENCODING_UNSUPPORTED"
        return out
    sessions = Path(grok_home) / "sessions"
    group_dir = sessions / group
    sess_dir = group_dir / session_id.lower()
    path = sess_dir / "summary.json"
    try:
        if not os.path.lexists(path):
            alt = group_dir / session_id
            if session_id != session_id.lower() and os.path.lexists(alt / "summary.json"):
                sess_dir, path = alt, alt / "summary.json"
            else:
                return out
        chain = [Path(grok_home), sessions, group_dir, sess_dir, path]
        if any(_is_link(p) for p in chain):
            out["status"] = "UNREADABLE"
            return out
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(str(path), flags)
        with os.fdopen(fd, "rb") as fh:
            opened = os.fstat(fh.fileno())
            if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
                out["status"] = "UNREADABLE"
                return out
            raw = fh.read(1_048_576 + 1)
    except OSError:
        out["status"] = "UNREADABLE"
        return out
    if len(raw) > 1_048_576:
        out["status"] = "TOO_LARGE"
        return out
    out["summary_sha256"] = hashlib.sha256(raw).hexdigest()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except Exception:
        out["status"] = "MALFORMED"
        return out
    if type(doc) is not dict:
        out["status"] = "MALFORMED"
        return out
    info = doc.get("info")
    if type(info) is dict and type(info.get("id")) is str:
        out["info_id_matches"] = info.get("id").lower() == session_id.lower()
    out["current_model_id"] = _closed_model(doc.get("current_model_id"))
    out["status"] = "FOUND"
    return out


def classify_failure(stdout, stderr):
    text = ((stdout or "") + "\n" + (stderr or "")).lower()
    if any(s in text for s in ("not signed in", "grok login", "sign in", "unauthori", "expired", "authenticat")):
        return "GROK_AUTH_MISSING_OR_EXPIRED"
    return "GROK_QUOTA_OR_AUTH_FAIL"


class GrokQuotaTransport:
    """Runs the installed Windows Grok Build CLI with the owner's native X subscription login.

    Never reads credentials, never uses an API key, never retries, never falls back, and always
    runs in a fresh empty temporary directory.
    """

    def __init__(self, env, *, runner_fn=subprocess.run, python_exe=None):
        self.env = env
        self.grok_home = resolve_grok_home(env)
        self.grok_exe = self.grok_home / "bin" / "grok.exe"
        self.python_exe = python_exe or sys.executable
        self.clean_env = clean_grok_env(env)
        self._runner_fn = runner_fn
        self.cli_version = None
        self.calls = 0

    def current_binaries(self):
        req(self.grok_exe.is_file() and not _is_link(self.grok_exe), "GROK_CLI_MISSING")
        try:
            return {"grok_exe_sha256": sha256_file(self.grok_exe), "python_sha256": sha256_file(self.python_exe)}
        except OSError:
            raise Stop("GROK_CLI_MISSING") from None

    def preflight_cli_version(self):
        req(self.grok_exe.is_file() and not _is_link(self.grok_exe), "GROK_CLI_MISSING")
        try:
            proc = self._runner_fn(
                [str(self.grok_exe), "--version"],
                env=dict(self.clean_env),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=GROK_VERSION_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise Stop("GROK_TIMEOUT") from None
        except OSError:
            raise Stop("GROK_CLI_MISSING") from None
        parsed = parse_cli_version((proc.stdout or "") + "\n" + (proc.stderr or "")) if proc.returncode == 0 else None
        self.cli_version = require_supported_cli(parsed)
        return self.cli_version

    def call(self, prompt):
        """Exactly one Grok model call."""
        req(self.calls == 0, "GROK_RETRY_REFUSED")
        self.calls += 1
        req(not api_key_present(self.env), "GROK_API_KEY_PRESENT")
        session_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory(prefix="g27-grok-") as scratch:
            cwd = str(Path(scratch).resolve())
            cmd = build_grok_args(self.grok_exe, prompt, cwd, session_id)
            try:
                proc = self._runner_fn(
                    cmd,
                    cwd=cwd,
                    env=dict(self.clean_env),
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=GROK_CALL_TIMEOUT_SECONDS,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                raise Stop("GROK_TIMEOUT") from None
            except OSError:
                raise Stop("GROK_CLI_MISSING") from None
            summary = read_session_summary(self.grok_home, cwd, session_id)
        stream = parse_stream(proc.stdout, session_id)
        failed = proc.returncode != 0 or stream["error_seen"]
        return {
            "returncode": int(proc.returncode),
            "session_id": session_id,
            "stream": stream,
            "summary": summary,
            "failure_class": classify_failure(proc.stdout, proc.stderr) if failed else None,
        }
