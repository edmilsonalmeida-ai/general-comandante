"""One gate C LAB action with a private child pipe. No operational dispatch."""
import os
import sys
from core import p2_admission35 as a
from core import p2_admission_host35 as h
from scripts.general35_session_lab import connect_host

EXPECTED = {"RUNNER_NAME":"GENERAL-LAB-WINDOWS", "GITHUB_ACTOR":"edmilsonalmeida-ai",
            "GITHUB_ACTOR_ID":"334182461", "GITHUB_REF":"refs/heads/main",
            "GITHUB_EVENT_NAME":"workflow_dispatch", "GITHUB_RUN_ATTEMPT":"1",
            "GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
            "GITHUB_REPOSITORY_ID":"1389293938"}


def launch():
    try:
        a.need(sys.platform == "win32" and sys.flags.isolated and sys.flags.dont_write_bytecode)
        a.need(all(os.environ.get(k) == v for k,v in EXPECTED.items()))
        a.need(os.environ.get("RUNNER_DEBUG") != "1" and len(sys.argv) == 4)
        run, sha = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_SHA"]
        a.nt._principal(run, sha)
        mode = sys.argv[-1]
        a.need(mode in ("observer", "writer") and sys.orig_argv[-1] == mode)
        host, pw = os.environ.pop("PGHOST"), os.environ.pop("PGPASSWORD")
        # Preserve the same minimal environment and verified Python bootstrap.
        keep = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "USERPROFILE", "LOCALAPPDATA",
                "APPDATA", "TEMP", "TMP", "USERNAME", "COMPUTERNAME", "PATH"}
        env = {k:v for k,v in os.environ.items() if k.upper() in keep}
        env.update(EXPECTED)
        env.update(PGHOST=host, PGPASSWORD=pw, GITHUB_RUN_ID=run, GITHUB_SHA=sha)
        h.stage = "CONNECT"
        with connect_host(host, pw) as conn:
            del host, pw
            if mode == "writer":
                env.clear()
                h.writer(conn, a.ANCHOR_B, run, sha)
                return 1
            command = [sys.executable, *sys.orig_argv[1:-1], "writer"]
            pin, fid = h.observer(conn, a.ANCHOR_B, run, sha, command, env)
            env.clear()
        print("C1_CONFIRMED " + pin + " " + fid, flush=True)
        return 0
    except BaseException:
        # Private exceptions, local paths and database information never escape.
        label = h.stage if h.stage in h.STAGES else "ENVIRONMENT"
        print("C1_STOP " + label, flush=True)
        return 1
