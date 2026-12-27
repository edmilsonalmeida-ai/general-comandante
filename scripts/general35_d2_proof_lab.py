"""Single read-only comparison. No WSL launch, broker dispatch or resumption."""
import json
import os
import re
import sys

from core import p2_retention_pg35 as pg
from core.ring9_runtime import require
from scripts.general35_session_lab import connect_host, exclusive

EXPECTED = {
    "RUNNER_NAME": "GENERAL-LAB-WINDOWS", "GITHUB_ACTOR": "edmilsonalmeida-ai",
    "GITHUB_ACTOR_ID": "334182461", "GITHUB_REF": "refs/heads/main",
    "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ATTEMPT": "1",
    "GITHUB_REPOSITORY": "edmilsonalmeida-ai/general-comandante",
    "GITHUB_REPOSITORY_ID": "1389293938",
}


def launch():
    stage = "ENVIRONMENT"
    try:
        require(sys.platform == "win32" and sys.flags.isolated and sys.flags.dont_write_bytecode)
        require(all(os.environ.get(k) == v for k, v in EXPECTED.items()))
        require(os.environ.get("RUNNER_DEBUG") != "1")
        require(re.fullmatch("[0-9a-f]{40}", os.environ["GITHUB_SHA"])
                and re.fullmatch("[1-9][0-9]{0,19}", os.environ["GITHUB_RUN_ID"]))
        host, secret = os.environ.pop("PGHOST"), os.environ.pop("PGPASSWORD")
        stage = "TLS"
        with connect_host(host, secret) as conn:
            del host, secret
            stage = "READ_ONLY"
            conn.execute("SET default_transaction_read_only = on")
            pid, ok = conn.execute(pg.HOST).fetchone()
            require(ok is True and type(pid) is int and pid > 0)
            stage = "LEASE"
            exclusive(conn)
            stage = "COMPARE"
            result = pg.compare(conn, pid)
            stage = "DISCONNECT"
        # The unpooled connection has closed, releasing the session lock.
        require(conn.closed)
        print(json.dumps(result, sort_keys=True, separators=(",", ":")), flush=True)
        return 0
    except BaseException:
        print("D2_PROOF_STOP " + stage, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(launch())
