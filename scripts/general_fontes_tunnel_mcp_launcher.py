"""Host-only stdio launcher. Invoke base Python with -I -S, then this script.

No model or control-plane credentials are inherited by the package interpreter.
The launching OS account remains a shared trust boundary, not agent isolation.
"""
import os
from pathlib import Path
import subprocess
import sys

KEYS = frozenset({"SYSTEMROOT","WINDIR","SYSTEMDRIVE","COMSPEC","PATHEXT",
                  "TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA",
                  "PROGRAMDATA","HOMEDRIVE","HOMEPATH","USERNAME","HOME",
                  "LANG","LC_ALL","TZ","TMPDIR","NUMBER_OF_PROCESSORS"})


def child_env(values, interpreter):
    clean = {k: v for k, v in values.items() if k.upper() in KEYS}
    if os.name == "nt":
        system = Path(clean.get("SYSTEMROOT", r"C:\Windows")) / "System32"
        clean["PATH"] = os.pathsep.join([str(interpreter.parent), str(system)])
    else:
        clean["PATH"] = os.pathsep.join([str(interpreter.parent), os.defpath])
    return clean


def main():
    if not (sys.flags.isolated and sys.flags.no_site) or len(sys.argv) != 2:
        return 2
    p = Path(sys.argv[1])
    if not p.is_absolute() or not p.is_file():
        return 2
    # The path is a fixed operator configuration, never an MCP tool argument.
    args = [str(p), "-I", "-m", "general_executor.fontes44.bundle"]
    try:
        return subprocess.run(args, env=child_env(os.environ, p),
                              stderr=subprocess.DEVNULL, check=False).returncode
    except OSError:
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
