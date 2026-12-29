r"""Shared Codex (ChatGPT Plus quota) invocation and session-record model evidence for P5.

Used by BOTH the real P5 runner (p5_runner.py) and the Codex-only preflight
(p5_codex_preflight.py), so the preflight exercises exactly the same invocation path.

This module deliberately contains NO Neon/PostgreSQL and NO DeepSeek code and imports
only the Python standard library plus p5_authority (pure validation/plan constants).
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if "p5_authority" not in sys.modules:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
import p5_authority as auth

CODEX_STRIP_ENV_RE = re.compile(
    r"(^.*_API_KEY$|^OPENAI_.*(KEY|TOKEN)$|^CODEX_.*(KEY|TOKEN)$|"
    r"^(CODEX_)?OPENAI_BASE_URL$|^CHATGPT_BASE_URL$|^NODE_OPTIONS$|"
    r"^GITHUB_TOKEN$|^GH_TOKEN$|^ACTIONS_.*TOKEN$|"
    r"^GENERAL_LAB_.*|^PG.*|^PSYCOPG_.*|^P5_.*|^SSL.*|^CODEX_HOME$|^CODEX_.*$)",
    re.I,
)
CHATGPT_LOGIN_RE = re.compile(r"^Logged in (?:using|with) ChatGPT\b", re.I)


def clean_codex_env(env):
    """Strip all API keys, tokens, DB/P5 vars, and base-URL overrides for Codex."""
    return {k: v for k, v in env.items() if CODEX_STRIP_ENV_RE.search(k) is None}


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

    - the model is pinned explicitly (``--model <CODEX_PINNED_MODEL>``);
    - ``--ephemeral`` is dropped so Codex persists its own rollout JSONL
      (``sessions/YYYY/MM/DD/rollout-*-<thread_id>.jsonl``) whose ``turn_context``
      records the model. The rollout lives in a fresh per-call CODEX_HOME that is
      deleted right after the call.
    """
    return [
        str(node_exe),
        str(codex_bin),
        *build_codex_base_cfg(),
        "--ask-for-approval",
        "never",
        "--sandbox",
        "read-only",
        "--model",
        auth.CODEX_PINNED_MODEL,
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
        "-c",
        'model_reasoning_effort="low"',
        prompt_text,
    ]



def resolve_codex_home(env):
    """Locate the real Codex home that holds the ChatGPT login (auth.json)."""
    override = env.get("CODEX_HOME", "")
    if override:
        return Path(override)
    profile = env.get("USERPROFILE") or env.get("HOME") or ""
    auth.req(bool(profile), "CODEX_AUTH_HOME_UNAVAILABLE")
    return Path(profile) / ".codex"


def read_chatgpt_auth_file(home):
    """Read CODEX_HOME/auth.json and require a ChatGPT login without an API key.

    Returns the raw bytes (never logged, never hashed into public output).
    """
    path = Path(home) / "auth.json"
    auth.req(path.is_file() and not path.is_symlink(), "CODEX_AUTH_FILE_MISSING")
    try:
        raw = path.read_bytes()
    except OSError:
        raise auth.Stop("CODEX_AUTH_FILE_MISSING") from None
    auth.req(0 < len(raw) <= 1_048_576, "CODEX_AUTH_FILE_INVALID")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except Exception:
        raise auth.Stop("CODEX_AUTH_FILE_INVALID") from None
    auth.req(type(doc) is dict, "CODEX_AUTH_FILE_INVALID")
    mode = doc.get("auth_mode")
    tokens = doc.get("tokens")
    auth.req(
        not doc.get("OPENAI_API_KEY")
        and (mode is None or mode in ("chatgpt", "chatgptAuthTokens"))
        and type(tokens) is dict
        and type(tokens.get("access_token")) is str
        and bool(tokens.get("access_token")),
        "CODEX_AUTH_NOT_CHATGPT",
    )
    return raw


def write_private_file(path, data):
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)


def restore_rotated_auth(real_auth, before, temp_auth):
    """If Codex refreshed/rotated the ChatGPT tokens inside the temporary home,
    copy the refreshed auth.json back to the real home, but only if the real
    auth.json is still exactly the copy we started from (never overwrite a
    concurrent login change). Returns a closed-vocabulary status."""
    try:
        if not temp_auth.is_file() or temp_auth.is_symlink():
            return "TEMP_AUTH_ABSENT"
        after = temp_auth.read_bytes()
        if after == before:
            return "UNCHANGED"
        if not real_auth.is_file() or real_auth.is_symlink() or real_auth.read_bytes() != before:
            return "REAL_AUTH_CHANGED_NOT_RESTORED"
        staging = real_auth.with_name("auth.json.p5-restore")
        if staging.exists():
            staging.unlink()
        write_private_file(staging, after)
        os.replace(str(staging), str(real_auth))
        return "REFRESHED_RESTORED"
    except OSError:
        return "RESTORE_FAILED"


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


def read_rollout_model_evidence(codex_home, thread_id):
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
        "rollout_sha256": None,
    }
    if thread_id is None:
        result["status"] = "THREAD_ID_MISSING"
        return result
    sessions = Path(codex_home) / "sessions"
    matches = []
    if sessions.is_dir():
        for p in sessions.rglob("rollout-*.jsonl"):
            if thread_id in p.name.lower() and p.is_file() and not p.is_symlink():
                matches.append(p)
        for p in sessions.rglob("rollout-*.jsonl.zst"):
            if thread_id in p.name.lower():
                result["status"] = "COMPRESSED_UNSUPPORTED"
                return result
    if not matches:
        return result
    if len(matches) > 1:
        result["status"] = "AMBIGUOUS"
        return result
    try:
        raw = matches[0].read_bytes()
    except OSError:
        result["status"] = "UNREADABLE"
        return result
    if len(raw) > 8_388_608:
        result["status"] = "TOO_LARGE"
        return result
    result["rollout_sha256"] = hashlib.sha256(raw).hexdigest()
    meta_ids, tc_models, sc_models, tur_models = [], [], [], []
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
            continue
        rtype = rec.get("type")
        payload = rec.get("payload")
        if type(payload) is not dict:
            continue
        if rtype == "session_meta":
            meta_count += 1
            for key in ("id", "session_id"):
                v = payload.get(key)
                if type(v) is str:
                    meta_ids.append(v.lower()[:64])
        elif rtype == "turn_context":
            m = payload.get("model")
            tc_models.append(m[:80] if type(m) is str else None)
        elif rtype == "token_usage_record":
            m = payload.get("model")
            if m is not None:
                tur_models.append(m[:80] if type(m) is str else None)
        elif rtype == "event_msg":
            ptype = payload.get("type")
            if ptype == "session_configured":
                m = payload.get("model")
                sc_models.append(m[:80] if type(m) is str else None)
            elif ptype == "model_reroute":
                rerouted = True
    result.update(
        status="FOUND",
        session_meta_ids=sorted(set(meta_ids))[:8],
        turn_context_models=tc_models[:32],
        session_configured_models=sc_models[:32],
        token_usage_record_models=tur_models[:32],
        session_meta_count=meta_count,
        model_rerouted=rerouted,
    )
    return result


class CodexQuotaTransport:
    """Invokes the installed Windows Codex CLI via personal ChatGPT Plus login.

    Never reads an OpenAI API key, never falls back to OpenAI API, never retries,
    and always runs in an isolated temporary directory (never the repo checkout).
    """

    def __init__(self, env, *, runner_fn=subprocess.run, which_fn=shutil.which):
        local = env.get("LOCALAPPDATA", "")
        auth.req(bool(local), "CODEX_PROFILE_UNAVAILABLE")
        pkg_dir = Path(local) / "GENERAL" / "tools" / "codex" / "node_modules" / "@openai" / "codex"
        bin_path = pkg_dir / "bin" / "codex.js"
        auth.req(bin_path.is_file() and not bin_path.is_symlink(), "CODEX_INSTALL_MISSING")
        node = which_fn("node.exe") or which_fn("node")
        if not node:
            pf = env.get("ProgramFiles") or env.get("PROGRAMFILES") or ""
            cand = Path(pf) / "nodejs" / "node.exe" if pf else None
            if cand is not None and cand.is_file() and not cand.is_symlink():
                node = str(cand)
        auth.req(bool(node), "CODEX_NODE_UNAVAILABLE")
        self.node_exe = str(node)
        self.codex_bin = str(bin_path)
        self.clean_env = clean_codex_env(env)
        # Resolve the real Codex home from the ORIGINAL env (CODEX_HOME is stripped
        # from the child env and replaced by a fresh per-call temporary home).
        self.real_codex_home = resolve_codex_home(env)
        self._runner_fn = runner_fn
        self.cli_version = None
        pkg_json = pkg_dir / "package.json"
        if pkg_json.is_file() and not pkg_json.is_symlink():
            try:
                parsed = json.loads(pkg_json.read_text(encoding="utf-8"))
                if type(parsed) is dict and type(parsed.get("version")) is str:
                    self.cli_version = parsed["version"][:64]
            except Exception:
                self.cli_version = None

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
        """Before Neon admission: the ChatGPT login must be a file-based auth.json
        (default Codex store) so it can be copied into the per-call CODEX_HOME."""
        home = resolve_codex_home(self.clean_env)
        read_chatgpt_auth_file(home)
        self.real_codex_home = home

    def call(self, body_bytes):
        """Execute one isolated, read-only, no-tool Codex call with no retries.

        The call runs with a fresh temporary CODEX_HOME that contains only a copy
        of the ChatGPT auth.json, without --ephemeral, so Codex writes its rollout
        there. After the process exits, only the model evidence is extracted from
        the rollout matching the thread_id, then the temporary home is deleted.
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
        real_home = getattr(self, "real_codex_home", None) or resolve_codex_home(self.clean_env)
        auth_bytes = read_chatgpt_auth_file(real_home)
        rollout_evidence = None
        auth_restore = None
        with tempfile.TemporaryDirectory(prefix="p5-codex-") as scratch, tempfile.TemporaryDirectory(
            prefix="p5-codex-home-"
        ) as home_dir:
            temp_home = Path(home_dir)
            temp_auth = temp_home / "auth.json"
            write_private_file(temp_auth, auth_bytes)
            child_env = dict(self.clean_env)
            child_env["CODEX_HOME"] = str(temp_home)
            cmd = build_codex_exec_args(self.node_exe, self.codex_bin, prompt_text)
            try:
                proc = self._runner_fn(
                    cmd,
                    cwd=scratch,
                    env=child_env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=auth.CODEX_CALL_TIMEOUT_SECONDS,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                restore_rotated_auth(Path(real_home) / "auth.json", auth_bytes, temp_auth)
                raise auth.Stop("CODEX_TIMEOUT") from None
            except OSError:
                raise auth.Stop("CODEX_EXEC_FAILED") from None
            finally:
                child_env.pop("CODEX_HOME", None)
            auth_restore = restore_rotated_auth(
                Path(real_home) / "auth.json", auth_bytes, temp_auth
            )
            thread_id = thread_id_from_jsonl(proc.stdout)
            rollout_evidence = read_rollout_model_evidence(temp_home, thread_id)
        auth_bytes = b""
        return auth.canonical_json(
            {
                "returncode": int(proc.returncode),
                "stdout": proc.stdout or "",
                "stderr": proc.stderr or "",
                "codex_cli_version": self.cli_version,
                "pinned_model": auth.CODEX_PINNED_MODEL,
                "rollout_model_evidence": rollout_evidence,
                "auth_restore_status": auth_restore,
            }
        )


