"""Run native PostgreSQL in isolated single-user processes. No socket, no service."""
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import tempfile
import time

bin_dir = Path(os.environ["PG_BINDIR"])
here = Path(__file__).resolve().parent
migration = " ".join(x for x in (here.parents[1] / "sql" / "general_lab_queue.sql").read_text().splitlines()
                     if not x.lstrip().startswith("--"))
def run(cmd, **kwargs):
    return subprocess.run(cmd, check=True, text=True, capture_output=True, timeout=12, **kwargs)

with tempfile.TemporaryDirectory(prefix="g26single-") as tmp:
    data = Path(tmp) / "data"
    run([bin_dir / "initdb", "-D", data, "-U", "postgres", "--no-locale", "--auth=trust"])
    print(run([bin_dir / "postgres", "--version"]).stdout.strip())
    def cmd(db):
        return [bin_dir / "postgres", "--single", "-D", data, db]
    def sql(query, *, db="general_lab", error=None):
        proc = run(cmd(db), input=query + "\n")
        found = re.findall(r"ERROR:\s+([^\n]+)", proc.stderr+proc.stdout)
        if error:
            assert found and error in found[0], (error, found)
            return
        assert not found, found
        return re.findall(r'q26 = "([^"]*)"', proc.stdout)
    def check(label, query, expect):
        actual = sql(query)
        assert actual == [expect], (label, expect, actual)
        print("PASS", label)
    sql(migration, db="postgres", error="GENERAL_LAB_DATABASE_REQUIRED")
    print("PASS wrong database rejected")
    sql("CREATE DATABASE general_lab;", db="postgres")
    sql(migration)
    sql("CREATE ROLE queue_untrusted; CREATE ROLE queue_submitter; GRANT USAGE ON SCHEMA general_lab_queue TO queue_submitter; GRANT EXECUTE ON FUNCTION general_lab_queue.submit(text,text,text) TO queue_submitter;")
    check("no default execution / direct writes", "SELECT has_schema_privilege('queue_untrusted','general_lab_queue','USAGE')::text||'/'||has_function_privilege('queue_untrusted','general_lab_queue.claim(text,integer)','EXECUTE')::text||'/'||has_table_privilege('queue_submitter','general_lab_queue.job','INSERT')::text AS q26;", "false/false/false")
    check("authorized insert", "SET ROLE queue_submitter; SELECT general_lab_queue.submit('g26-first',repeat('a',64),'synthetic_readback') AS q26;", "queued")
    check("idempotent insert", "SELECT general_lab_queue.submit('g26-first',repeat('a',64),'synthetic_readback') AS q26;", "queued")
    sql("SELECT general_lab_queue.submit('g26-first',repeat('b',64),'synthetic_readback');", error="GENERAL_QUEUE_IDEMPOTENCY_CONFLICT")
    print("PASS changed request denied")
    sql("SELECT general_lab_queue.submit('g26-live',repeat('a',64),'provider_l4');", error="GENERAL_QUEUE_INVALID_REQUEST")
    print("PASS no live operation")
    check("first worker claim", "SELECT id||':'||fence AS q26 FROM general_lab_queue.claim('lab-a',1);", "g26-first:1")
    time.sleep(1.1)
    check("reopen and reclaim with new fence", "SELECT id||':'||fence AS q26 FROM general_lab_queue.claim('lab-b',10);", "g26-first:2")
    check("old worker rejected", "SELECT general_lab_queue.mark_dispatched('g26-first','lab-a',1)::text AS q26;", "false")
    check("new worker renewal", "SELECT general_lab_queue.renew('g26-first','lab-b',2,10)::text AS q26;", "true")
    check("dispatch recorded", "SELECT general_lab_queue.mark_dispatched('g26-first','lab-b',2)::text AS q26;", "true")
    check("dispatch cannot repeat", "SELECT general_lab_queue.mark_dispatched('g26-first','lab-b',2)::text AS q26;", "false")
    check("completion persists", "SELECT general_lab_queue.complete('g26-first','lab-b',2,repeat('c',64))::text AS q26;", "true")
    check("receipt readback independent backend", "SELECT state||':'||fence||':'||receipt_digest AS q26 FROM general_lab_queue.status('g26-first');", "complete:2:"+"c"*64)
    sql("SELECT general_lab_queue.submit('g26-lost',repeat('d',64),'synthetic_readback');")
    check("lease for interruption", "SELECT id||':'||fence AS q26 FROM general_lab_queue.claim('lab-lost',2);", "g26-lost:1")
    check("dispatch before lost result", "SELECT general_lab_queue.mark_dispatched('g26-lost','lab-lost',1)::text AS q26;", "true")
    # Crash a fresh execution backend before any receipt; the durable dispatch is already recorded.
    crash = subprocess.Popen(cmd("general_lab"), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, start_new_session=True)
    try:
        crash.stdin.write(b"SELECT pg_sleep(60);\n")
        crash.stdin.flush()
        with selectors.DefaultSelector() as sel:
            sel.register(crash.stdout, selectors.EVENT_READ)
            assert sel.select(5), "crash probe did not start"
            assert b"PostgreSQL stand-alone backend" in os.read(crash.stdout.fileno(), 4096)
        time.sleep(0.1)
        os.killpg(crash.pid, signal.SIGKILL)
        assert crash.wait(timeout=5) == -signal.SIGKILL
    finally:
        if crash.poll() is None:
            os.killpg(crash.pid, signal.SIGKILL)
            crash.wait(timeout=5)
        crash.stdin.close()
        crash.stdout.close()
    print("PASS execution backend killed before receipt")
    time.sleep(2.1)
    check("post-dispatch result never retried after restart", "SELECT count(*)::text AS q26 FROM general_lab_queue.claim('lab-follower',10);", "0")
    check("uncertain state persisted", "SELECT state||':'||fence AS q26 FROM general_lab_queue.status('g26-lost');", "uncertain:1")
    check("stale result cannot bypass quarantine", "SELECT general_lab_queue.complete('g26-lost','lab-lost',1,repeat('e',64))::text AS q26;", "false")
    check("two unique jobs after all restarts", "SELECT count(*)::text AS q26 FROM general_lab_queue.job;", "2")
    print("RESULT: native PostgreSQL files; separate sequential OS processes; crash/reopen; no concurrent sessions, cloud, provider calls, or expense.")
