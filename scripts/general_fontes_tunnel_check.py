"""Bounded LAB-only proof of OpenAI tunnel auth. No inference or data GET."""
import hashlib
import json
import os
import re
import subprocess
import sys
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


def clean_env():
    return {k:v for k,v in os.environ.items() if k.upper() in
            {"SYSTEMROOT","WINDIR","SYSTEMDRIVE","COMSPEC","PATH","PATHEXT",
             "TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA","PROGRAMDATA",
             "HOMEDRIVE","HOMEPATH","USERNAME","NUMBER_OF_PROCESSORS"}}


def command(args, **kwargs):
    # Never echo arguments, exceptions or subprocess output.
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=kwargs.pop("timeout", 120), env=kwargs.pop("env", clean_env()), **kwargs)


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
    env = clean_env()
    env["PATH"] = str(python.parent) + os.pathsep + env.get("PATH", "")
    if command([str(python), str(source / "scripts" / "check_fontes44_mcp.py")],
               cwd=source, env=env).returncode:
        raise RuntimeError("mcp_contract")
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
    # Re-verify the official archive and selected executable before any key use.
    archive = base / "release.zip"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGEST:
        raise RuntimeError("release_digest")
    with zipfile.ZipFile(archive) as release:
        if binary.read_bytes() != release.read("tunnel-client.exe"):
            raise RuntimeError("binary_changed")
    # Only the official client receives the key. No MCP child or daemon is started.
    env = clean_env()
    env[KEY] = key
    result = command([str(binary), "admin", "--json", "tunnels", "get", tunnel],
                     env=env, timeout=45)
    if result.returncode:
        print(json.dumps({"phase":"auth_read","exit":result.returncode,
                          "category":"official_client_nonzero","paid_calls":0}))
        return 2
    data = json.loads(result.stdout)
    match = (type(data) is dict and data.get("id") == tunnel
             and data.get("name") == "GENERAL-FONTES-LAB")
    print(json.dumps({"phase":"auth_read","tunnel_metadata_matches":match,
                      "runner":"GENERAL-LAB-WINDOWS","paid_calls":0,
                      "polling_started":False,"persistent_service":False}))
    return 0 if match else 3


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
