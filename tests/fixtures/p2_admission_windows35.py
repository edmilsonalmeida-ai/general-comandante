"""Real PostgreSQL and NTFS in a disposable hosted Windows VM only."""
from pathlib import Path
import os
import secrets
import subprocess
import sys
import psycopg

if not (sys.platform == "win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
        and os.environ.get("GITHUB_EVENT_NAME") == "pull_request"):
    sys.exit("HOSTED_TEST_ONLY")
root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from core import p2_admission_host35 as h
from core import p2_windows_store35 as nt
from core import p2_journal35 as journal

run = os.environ["GITHUB_RUN_ID"]
sha = os.environ["GITHUB_SHA"]


def connect(password):
    return psycopg.connect(host="127.0.0.1", dbname="postgres", user="testc35", password=password,
                           port=56139, autocommit=True, connect_timeout=10, sslmode="disable")


def check(ok):
    if not ok:
        raise RuntimeError("C1_CI_STOP")


def execute():
    anchor = nt.initialize_probe(run, sha)
    paths = sorted(Path(os.environ["ProgramFiles"]).glob("PostgreSQL/*/bin/pg_ctl.exe"), reverse=True)
    check(paths)
    tools = paths[0].parent
    pw = secrets.token_hex(32)
    # initdb drops the Administrators group on Windows. The new directory
    # inherits explicit rights for this VM user, not a global ACL change.
    api = nt.Native()
    tmp = api.local() / "GENERAL-C1-HOSTED-PG"
    api.create_directory(tmp, nt.owner(api.token()))
    password = Path(tmp)/"password"
    password.write_text(pw + "\n", encoding="ascii")
    base = Path(tmp)/"data"
    subprocess.run([str(tools/"initdb.exe"),"-D",str(base),"-U","testc35","-A","scram-sha-256",
                    "--pwfile="+str(password),"-E","UTF8","--locale=C"],check=True,timeout=75)
    password.unlink()
    cmd = [str(tools/"pg_ctl.exe"),"-D",str(base),"-w"]
    subprocess.run([*cmd,"start","-o","-p 56139 -h 127.0.0.1","-l",str(Path(tmp)/"db.log")],
                   check=True,timeout=70)
    try:
        with connect(pw) as c:
            env = dict(os.environ, C35_HOSTED_ONLY=pw)
            pin, fid = h.observer(c,anchor,run,sha,[sys.executable,"-I","-B",__file__,anchor],env)
            check(len(pin)==len(fid)==64)
            check(c.execute(h.HOLDERS).fetchall()==[])
        # A receipt with a different digest cannot admit any live payload.
        try:
            with journal.windows_area(anchor=anchor,admission="a"*64):
                raise RuntimeError("INVALID_PROOF_ACCEPTED")
        except PermissionError:
            pass
        with journal.windows_area(anchor=anchor,admission=pin) as target:
            check(not target.exists())
            with connect(pw) as second:
                check(not h.holds(second, second.info.backend_pid))
        print("C1_CI_REAL_NTFS_PG_OK claim=1 interrupted=1 reopen_ro=1 lease_lost=1 recreation_denied=1")
    finally:
        subprocess.run([*cmd,"stop","-m","fast"],check=True,timeout=70)


if len(sys.argv) == 2:
    with connect(os.environ.pop("C35_HOSTED_ONLY")) as c:
        h.writer(c, sys.argv[1], run, sha)
    sys.exit(1)
execute()
