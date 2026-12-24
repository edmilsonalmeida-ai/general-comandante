"""Bounded LAB-only proof of OpenAI tunnel auth. No inference or data GET."""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

TAG = "v0.0.23"
ASSET = "tunnel-client-v0.0.23-windows-amd64.zip"
DIGEST = "9a6916c05318ec1eca4caeb2b1706e6f888560476633784aa93b887519bc5e36"
KEY = "CONTROL_PLANE_API_KEY"
IDENT = "CONTROL_PLANE_TUNNEL_ID"


def root():
    if sys.platform != "win32" or os.environ.get("RUNNER_NAME") != "GENERAL-LAB-WINDOWS":
        raise RuntimeError("wrong_runner")
    run = os.environ.get("GITHUB_RUN_ID", "")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "")
    if not (run.isdecimal() and attempt.isdecimal()):
        raise RuntimeError("wrong_run")
    return Path(os.environ["RUNNER_TEMP"]) / f"general-fontes-tunnel-{run}-{attempt}"


def paths(base):
    return base / "tunnel-client.exe", base / "venv" / "Scripts" / "python.exe"


def command(args, **kwargs):
    # Never echo arguments, exceptions or subprocess output.
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=kwargs.pop("timeout", 120), **kwargs)


def prepare():
    base = root()
    if os.environ.get(KEY):
        raise RuntimeError("secret_in_setup")
    base.mkdir(exist_ok=False)
    binary, python = paths(base)
    archive = base / "release.zip"
    url = f"https://github.com/openai/tunnel-client/releases/download/{TAG}/{ASSET}"
    with urllib.request.urlopen(url, timeout=45) as response, archive.open("xb") as output:
        total = 0
        while chunk := response.read(65536):
            total += len(chunk)
            if total > 100_000_000:
                raise RuntimeError("oversize_release")
            output.write(chunk)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGEST:
        raise RuntimeError("release_digest")
    with zipfile.ZipFile(archive) as release:
        for name in ("tunnel-client.exe",):
            item = release.getinfo(name)
            if item.file_size > 80_000_000:
                raise RuntimeError("oversize_binary")
            (base / name).write_bytes(release.read(item))
    if command([str(binary), "--version"]).returncode:
        raise RuntimeError("binary_invalid")
    source = Path.cwd() / "source"
    if command([sys.executable, "-m", "venv", str(base / "venv")]).returncode:
        raise RuntimeError("venv")
    if command([str(python), str(source / "scripts" / "package_fontes44.py"),
                str(base / "package")]).returncode:
        raise RuntimeError("package")
    if command([str(python), "-m", "pip", "install", "--disable-pip-version-check",
                str(base / "package")], timeout=180).returncode:
        raise RuntimeError("install")
    env = dict(os.environ)
    env["PATH"] = str(python.parent) + os.pathsep + env.get("PATH", "")
    if command([str(python), str(source / "scripts" / "check_fontes44_mcp.py")],
               cwd=source, env=env).returncode:
        raise RuntimeError("mcp_contract")
    # This child starts with no provider credentials and no network capabilities.
    (base / "server.py").write_text(
        "import os,sys\n"
        "for k in tuple(os.environ):\n"
        "    if k.startswith(('CONTROL_PLANE_', 'OPENAI_', 'DEEPSEEK_', 'GITHUB_TOKEN', 'GH_TOKEN')):\n"
        "        os.environ.pop(k, None)\n"
        "from general_executor.fontes44.__main__ import main\n"
        "sys.argv = ['general-fontes44', 'mcp', '--grupo', 'territorio']\n"
        "raise SystemExit(main())\n", encoding="utf-8")
    print(json.dumps({"phase":"prepare","binary_digest_verified":True,
                      "seven_mcp_servers":True,"tool_count":16,"paid_calls":0}))


def probe():
    base = root()
    binary, python = paths(base)
    key, tunnel = os.environ.get(KEY, ""), os.environ.get(IDENT, "")
    if not key.startswith("sk-") or len(key) < 25 or any(c.isspace() for c in key):
        raise RuntimeError("credential_missing_or_shape_invalid")
    if not re.fullmatch(r"tunnel_[0-9a-f]{32}", tunnel):
        raise RuntimeError("tunnel_id_invalid")
    # Pass only a minimal environment, not other project credentials.
    env = {k:v for k,v in os.environ.items() if k.upper() in
           {"SYSTEMROOT","WINDIR","SYSTEMDRIVE","COMSPEC","PATH","PATHEXT",
            "TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA","PROGRAMDATA",
            "HOMEDRIVE","HOMEPATH","USERNAME","NUMBER_OF_PROCESSORS"}}
    env[KEY] = key
    config_dir = base / "profiles"
    config_dir.mkdir(exist_ok=False)
    mcp_command = f'"{python.as_posix()}" -I "{(base / "server.py").as_posix()}"'
    if command([str(binary), "init", "--sample", "sample_mcp_stdio_local",
                "--profile", "lab", "--profile-dir", str(config_dir),
                "--tunnel-id", tunnel, "--mcp-command", mcp_command,
                "--health-listen-addr", "127.0.0.1:0",
                "--control-plane-api-key-ref", "env:" + KEY], env=env).returncode:
        raise RuntimeError("profile_init")
    common = ["--profile", "lab", "--profile-dir", str(config_dir)]
    doc = command([str(binary), "doctor", *common, "--explain"], env=env, timeout=60)
    if doc.returncode:
        # Only the status class crosses the log boundary; raw output never does.
        raw = doc.stdout.lower()
        category = "auth_401" if b"401" in raw else "authorization_403" if b"403" in raw else "doctor_nonzero"
        print(json.dumps({"phase":"doctor","exit":doc.returncode,"category":category,"paid_calls":0}))
        return 2
    print(json.dumps({"phase":"doctor","pass":True,"paid_calls":0}), flush=True)
    health = base / "health.url"
    proc = subprocess.Popen([str(binary), "run", *common, "--health.url-file",str(health)],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ready = False
    try:
        deadline = time.monotonic() + 45
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while time.monotonic() < deadline and proc.poll() is None:
            if health.is_file():
                uri = urllib.parse.urlsplit(health.read_text(encoding="utf-8").strip())
                if uri.scheme != "http" or uri.hostname != "127.0.0.1" or not uri.port:
                    raise RuntimeError("health_not_loopback")
                try:
                    with opener.open(f"http://127.0.0.1:{uri.port}/readyz", timeout=2) as rsp:
                        if rsp.status == 200:
                            ready = True
                            break
                except (OSError, urllib.error.URLError):
                    pass
            time.sleep(1)
        print(json.dumps({"phase":"bounded_tunnel","ready":ready,
                          "runner":"GENERAL-LAB-WINDOWS","paid_calls":0,
                          "persistent_service":False}), flush=True)
        return 0 if ready else 3
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["prepare"]:
            prepare()
        elif sys.argv[1:] == ["probe"]:
            raise SystemExit(probe())
        else:
            raise RuntimeError("bad_mode")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile, KeyError):
        # The exception may include private paths or server responses.
        print(json.dumps({"pass":False,"category":"stage_refused_or_failed","paid_calls":0}))
        raise SystemExit(1)
