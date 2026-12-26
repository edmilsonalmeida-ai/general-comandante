"""Gate C: one writer, a real PostgreSQL advisory lease, external observer.

The observer can kill only the exact child it just started. All I/O in the
child is bounded. No PG table reads/writes, broker dispatch, or provider.
"""
import os
import re
import subprocess
import sys
import threading
import time

from core import p2_admission35 as admission
from core.p2_admission35 import need, held, Lost
from core import p2_windows_store35 as nt
from core.ring9_host_readback import LOCK_QUERY

LOCK = "SELECT pg_catalog.pg_try_advisory_lock(350026,350035)"
UNLOCK = "SELECT pg_catalog.pg_advisory_unlock(350026,350035)"
HOLDERS = """SELECT pid FROM pg_catalog.pg_locks WHERE locktype='advisory'
 AND database=(SELECT oid FROM pg_catalog.pg_database WHERE datname=current_database())
 AND classid=350026::oid AND objid=350035::oid AND objsubid=2
 AND mode='ExclusiveLock' AND granted"""
CLAIM = re.compile(rb"C1_READY ([1-9][0-9]{0,9}) ([a-f0-9]{64}) ([a-f0-9]{64})\r?\n")
STAGES = ("ENVIRONMENT","BASE_ANCHOR","CONNECT","WORKER","EXCLUSIVE","ADMISSION",
          "OBSERVE","DURABLE","INTERRUPT","REOPEN","LEASE_LOST","RECREATE","FINAL")
stage = "ENVIRONMENT"


def readonly(c):
    need(c.autocommit)
    c.execute("SET default_transaction_read_only=on")
    c.execute("SET search_path TO pg_catalog")
    need(c.execute("SHOW transaction_read_only").fetchone() == ("on",))
    return c.execute("SELECT pg_backend_pid()").fetchone()[0]


def holds(c, pid):
    return c.execute(HOLDERS).fetchall() == [(pid,)]


def writer(c, anchor, run, sha):
    global stage
    stage = "EXCLUSIVE"
    pid = readonly(c)
    need(c.execute(LOCK).fetchone() == (True,))
    def lease():
        return c.autocommit and c.execute(LOCK_QUERY).fetchone() == (True,) and holds(c, pid)
    held(lease)
    stage = "ADMISSION"
    fence = admission.j.digest(["host-lease-v1", run, sha, pid, os.urandom(32).hex()])
    pin = admission.write_once(anchor, run, sha, fence, lease)
    held(lease)
    # Private parent pipe only. Never emit this line to an Actions log.
    sys.stdout.buffer.write(f"C1_READY {pid} {fence} {pin}\n".encode("ascii"))
    sys.stdout.buffer.flush()
    # Keep both the process and the session lock alive. EOF is not success.
    if sys.stdin.buffer.read(1) == b"!":
        # Abrupt exit of the Python writer, not merely the venv redirector.
        # No context-manager cleanup and no PostgreSQL unlock on this path.
        os._exit(73)
    raise admission.Stop("INTERRUPTION_NOT_OBSERVED")


def observer(c, anchor, run, sha, command, env):
    global stage
    stage = "BASE_ANCHOR"
    nt._principal(run, sha)
    with nt.storage() as area:
        nt.check_marker(area, anchor=anchor)
        admission.allocation_guard(area)
    stage = "CONNECT"
    own = readonly(c)
    need(c.execute(HOLDERS).fetchall() == [])
    stage = "WORKER"
    with subprocess.Popen(command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, close_fds=True) as proc:
        expired = threading.Event()
        def timeout():
            expired.set()
            proc.kill()
        timer = threading.Timer(90, timeout)
        timer.start()
        try:
            response = proc.stdout.readline(257)
            result = CLAIM.fullmatch(response)
            if not result:
                for label in STAGES:
                    if response.strip() == ("C1_STOP " + label).encode("ascii"):
                        stage = label
                raise admission.Stop("WORKER_FAILED")
            pid = int(result[1])
            fence, pin = result[2].decode("ascii"), result[3].decode("ascii")
            stage = "OBSERVE"
            need(pid != own and proc.poll() is None and holds(c, pid))
            need(c.execute(LOCK).fetchone() == (False,))
            stage = "DURABLE"
            fid = admission.read_only(anchor, run, sha, fence, pin)
            need(holds(c, pid) and proc.poll() is None and not expired.is_set())
            stage = "INTERRUPT"
            proc.stdin.write(b"!")
            proc.stdin.flush()
            need(proc.wait(12) == 73 and not expired.is_set() and not proc.stdout.read(1))
        finally:
            timer.cancel()
            timer.join()
            if proc.poll() is None:
                proc.kill()
                proc.wait(8)
    stage = "REOPEN"
    need(admission.read_only(anchor, run, sha, fence, pin) == fid)
    stage = "LEASE_LOST"
    deadline = time.monotonic() + 30
    while holds(c, pid) and time.monotonic() < deadline:
        time.sleep(0.25)
    need(c.execute(HOLDERS).fetchall() == [])
    # The independent connection must acquire this exact lock, never dispatch.
    need(c.execute(LOCK).fetchone() == (True,))
    try:
        need(holds(c, own))
        try:
            held(lambda: holds(c, pid))
        except Lost:
            pass
        else:
            raise admission.Stop("STALE_LEASE_ACCEPTED")
        stage = "RECREATE"
        with nt.storage() as area:
            nt.check_marker(area, anchor=anchor)
            try:
                admission.allocation_guard(area)
            except admission.AlreadyAdmitted:
                pass
            else:
                raise admission.Stop("SECOND_ADMISSION")
        need(admission.read_only(anchor, run, sha, fence, pin) == fid)
    finally:
        need(c.execute(UNLOCK).fetchone() == (True,))
    stage = "FINAL"
    need(c.execute(LOCK_QUERY).fetchone() == (False,))
    with nt.bound_area(anchor, admission=pin) as future:
        need(future.name == nt.JOURNAL)
        # The learning slot remains absent. Reading its name is not admission.
        nt.bound_store(future).api.absent(future, "TARGET_PRESENT")
    return pin, fid
