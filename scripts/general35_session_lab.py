"""Restricted host for the first exchange. No enrollment, operator login or external model."""

import json
import os
import re
import subprocess
import sys
import threading
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from core.colony_fontes44 import ColonyTools
from core.colony_pair35 import TOOL, Link, Task, check_memory, check_messages
from core.colony_pipe35 import drive
from core.colony_postgres_broker import Authenticator, Binding, Broker
from core.colony_registry import ColonyRegistry
from general_executor.worker35 import ROOT
from scripts import general35_pair_review as review

# Public aggregate only, from verified job 160256535043. No individual public key here.
COMMITMENT = "9217a641b47da18843a0aad72e3cfcdee944baf8af32a757c56c9bcc65dea5a6"
MISSION = "7549f073-5f91-47c3-8590-44f72d544cf3"
HOST_PIN = "4ab4a64906db1c640582e0beb77d6f1f2d8681c6992fb746d9a1b6af36bf8e69"
STEPS = (
    ("general", "PENDING"),
    ("micelio", "PENDING"),
    ("general", "RESTORED"),
    ("micelio", "RESTORED"),
    ("general", "RESTORED"),
)
O = ("open", "read_memory", "read_messages")
C = ("read_messages", "close")
W = ("put_memory", "put_memory")
ACTIONS = (
    O + W + ("send",) + C,
    O + W + ("reply", "ack") + C,
    O + ("ack",) + C,
    O + C,
    O + C,
)


class Stop(Exception):
    pass


def require(ok, reason="check"):
    if not ok:
        raise Stop(reason)


def host_broker(connect, pins, users):
    proposal = review.plan(pins, users)
    require(review.digest([review.DOMAIN, proposal]) == COMMITMENT, "registry")
    registry = ColonyRegistry(
        proposal["manifest"], inventory_path=ROOT.parent / "role_inventory35.json"
    )
    verify = Authenticator(
        {k: bytes.fromhex(row[1]) for k, row in proposal["principals"].items()},
        audience=review.AUDIENCE,
        epoch=review.EPOCH,
        generation=1,
        manifest_digest=registry.digest,
    )
    bindings = {
        e.agent_id: Binding(e.agent_id, "general35_" + e.role, e.runtime_binding)
        for e in registry.list_agents()
    }
    b = Broker(connect, verify, registry, bindings)
    require(b.seal == proposal["seal"], "manifest")
    return b


@contextmanager
def inspect_db(conn, broker):
    """Read as the restricted broker, inside a read-only transaction."""
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
        conn.execute("SET LOCAL ROLE general35_broker")
        require(
            conn.execute("""SELECT session_user='general35_host' AND current_database()='general_lab'
            AND current_user='general35_broker' AND EXISTS (SELECT 1 FROM pg_roles WHERE
            rolname=session_user AND rolcanlogin AND NOT (rolinherit OR rolsuper OR rolbypassrls
            OR rolcreaterole OR rolcreatedb OR rolreplication))""").fetchone()
            == (True,),
            "role",
        )
        require(
            conn.execute(
                "SELECT generation,epoch,seal FROM general_colony35.broker_epoch"
            ).fetchall()
            == [(1, review.EPOCH, broker.seal)],
            "generation",
        )
        rows = conn.execute("""SELECT m.agent_id,m.principal,m.generation,m.revoked_at,i.authority
             FROM general_colony35.broker_member m FULL JOIN general_colony35.identity i
             USING (agent_id, principal)""").fetchall()
        require(
            len(rows) == 2
            and set(rows)
            == {
                (a, b.role, 1, None, "postgres-role")
                for a, b in broker.bindings.items()
            },
            "members",
        )
        yield conn


def before(conn, broker):
    with inspect_db(conn, broker):
        require(
            conn.execute("""SELECT NOT EXISTS (SELECT FROM general_colony35.session)
            AND NOT EXISTS (SELECT FROM general_colony35.message)
            AND NOT EXISTS (SELECT FROM general_colony35.ack)
            AND NOT EXISTS (SELECT FROM general_colony35.broker_receipt)""").fetchone()
            == (True,),
            "reconcile",
        )
    # The broker has no blanket SELECT on memory. Check each namespace under its own RLS.
    for role in ("general35_general", "general35_micelio"):
        with conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
            conn.execute("SET LOCAL ROLE " + role)
            require(
                conn.execute(
                    "SELECT NOT EXISTS (SELECT FROM general_colony35.memory)"
                ).fetchone()
                == (True,),
                "memory",
            )


def audit(conn, broker, task, frames):
    require(
        len(frames) == len(STEPS) and len({s for s, _ in frames}) == len(STEPS),
        "session_count",
    )
    expected = set()
    for n, (session, replies) in enumerate(frames):
        actor = task.coordinator if STEPS[n][0] == "general" else task.reviewer
        require(tuple(p["receipt"]["action"] for p in replies) == ACTIONS[n], "actions")
        require(
            check_memory(task, replies[1]["data"])
            == ("empty" if n < 2 else "restored"),
            "memory_read",
        )
        if n >= 2:
            require(
                check_messages(task, replies[-2]["data"])
                == {task.question: True, task.answer: True},
                "acks",
            )
        for p in replies:
            r = p["receipt"]
            require(
                r["session_id"] == session
                and r["agent_id"] == actor
                and not r["repeated"],
                "receipt",
            )
            expected.add(
                (
                    session,
                    actor,
                    r["action"],
                    r["subject"],
                    r["request_sha256"],
                    r["result_sha256"],
                    r["receipt_id"],
                )
            )
    require(len(expected) == sum(map(len, ACTIONS)), "receipt_count")
    with inspect_db(conn, broker):
        actual = conn.execute("""SELECT session_id::text,agent_id,action,subject,request_sha256,
            result_sha256,receipt_id::text FROM general_colony35.broker_receipt
            WHERE generation=1 AND NOT repeated""").fetchall()
        require(
            set(actual) == expected and len(actual) == len(expected), "receipt_readback"
        )
        require(
            conn.execute("""SELECT (SELECT count(*) FROM general_colony35.session),
            (SELECT count(*) FROM general_colony35.session WHERE closed_at IS NULL),
            (SELECT count(*) FROM general_colony35.broker_receipt),
            (SELECT count(*) FROM general_colony35.message),
            (SELECT count(*) FROM general_colony35.ack)""").fetchone()
            == (5, 0, len(expected), 2, 2),
            "readback",
        )
    return {
        "state": "PAIR35_RESTORED",
        "members": 2,
        "generation": 1,
        "sessions_closed": 5,
        "messages": 2,
        "acks": 2,
        "memory_restored_by": 2,
        "offline_preparations": 2,
        "cases_per_preparation": 14,
        "receipts": len(expected),
        "provider_calls": 0,
        "public_gets": 0,
        "receipt_digest": sha256(
            "".join(sorted(r[-1] for r in expected)).encode()
        ).hexdigest(),
    }


def cycle(conn, broker, pins, channel):
    before(conn, broker)
    task = Task.load(
        pins["general"]["actor"], pins["micelio"]["actor"], MISSION, broker.seal, ROOT
    )
    tools = ColonyTools(broker, allowed=frozenset({TOOL}))
    frames = []
    for role, goal in STEPS:
        actor = pins[role]["actor"]
        link = Link(
            broker,
            tools,
            task,
            actor=actor,
            verified_runtime=broker.bindings[actor].runtime_binding,
        )
        replies = []
        with channel(role) as (receive, send):

            def record(raw, replies=replies, send=send):
                data = json.loads(raw)
                if "receipt" in data:
                    replies.append(data)
                send(raw)

            require(drive(link, receive, record) == goal, "worker_result")
        frames.append((link.challenge, replies))
    return audit(conn, broker, task, frames)


# The privileged WSL parent runs only the reviewed inventory and drops to a fixed
# uid/gid before the installed worker loads its own signer. Never forward host env.
STEP_WORKER = """import os,sys
app,role,peer=sys.argv[1:]
if os.geteuid()==0 or os.getgroups() or os.access(peer,os.X_OK):
    raise PermissionError
sys.path.insert(0,app)
from general_executor.worker35 import main
main("step",role,".")
"""
BOOT = r"""
def activate(role,commitment,worker):
    pins,users=read_host()
    require(digest([DOMAIN,plan(pins,users)])==commitment)
    if role=="inventory":
        print(canonical([pins,users]).decode("ascii"))
        return
    require(role in ACCOUNTS)
    uid,gid=users[role]
    other=next(r for r in ACCOUNTS if r!=role)
    subprocess.run(["/usr/bin/python3","-I","-B","-c",worker,str(BASE/"source"),role,str(BASE/other)],
        cwd=BASE/role,user=uid,group=gid,extra_groups=[],umask=0o077,
        env={"LANG":"C.UTF-8","PATH":"/usr/bin:/bin"},timeout=100,check=True)
    require(read_host()==(pins,users))
"""
# Only one public bootstrap line is consumed here. No buffered read-ahead into a worker's frame.
SHIM = "import base64,sys;exec(compile(base64.b64decode(sys.stdin.buffer.raw.readline(61000),validate=False),'<boot>','exec'))"


class WindowsPair:
    def __init__(self):
        require(sys.platform == "win32", "windows")
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "SYSTEMROOT",
                "SYSTEMDRIVE",
                "WINDIR",
                "USERPROFILE",
                "LOCALAPPDATA",
                "TEMP",
                "TMP",
                "USERNAME",
                "COMPUTERNAME",
            }
        }
        home = Path(os.environ["SystemRoot"]) / "System32"
        self.env["PATH"] = str(home)
        self.exe = str(home / "wsl.exe")
        raw = subprocess.run(
            [self.exe, "--list", "--quiet"],
            env=self.env,
            input=b"",
            capture_output=True,
            check=True,
            timeout=25,
        ).stdout
        names = (
            raw.decode("utf-16-le" if b"\0" in raw else "utf-8")
            .lstrip("\ufeff")
            .splitlines()
        )
        distro = next((n for n in ("Ubuntu-24.04", "Ubuntu") if n in names), None)
        require(distro, "distro")
        self.cmd = [
            self.exe,
            "--distribution",
            distro,
            "--cd",
            "/",
            "--user",
            "root",
            "--exec",
            "/usr/bin/env",
            "-i",
            "LANG=C.UTF-8",
            "PATH=/usr/bin:/bin",
            "/usr/bin/python3",
            "-I",
            "-B",
            "-c",
            SHIM,
        ]

    def source(self, role, worker=STEP_WORKER):
        import base64

        require(role in (*review.ACCOUNTS, "inventory"))
        code = Path(review.__file__).read_bytes().replace(b"\r\n", b"\n")
        require(
            sha256(code).hexdigest()
            == "b8c1a9b6d6311ac453b2c2eaa7b7f40039c55aae2f49f870d47c33c79c5e1113"
        )
        line = base64.b64encode(
            code
            + BOOT.encode()
            + (
                "\nactivate("
                + repr(role)
                + ","
                + repr(COMMITMENT)
                + ","
                + repr(worker)
                + ")\n"
            ).encode()
        )
        require(len(line) < 60000)
        return line + b"\n"

    def read(self):
        out = subprocess.run(
            self.cmd,
            env=self.env,
            input=self.source("inventory"),
            capture_output=True,
            timeout=32,
            check=True,
        )
        require(not out.stderr and 0 < len(out.stdout) < 4096, "inventory")
        pins, users = json.loads(out.stdout, object_pairs_hook=review.unique)
        require(
            review.digest([review.DOMAIN, review.plan(pins, users)]) == COMMITMENT,
            "commitment",
        )
        return pins, users

    @contextmanager
    def channel(self, role, worker=STEP_WORKER):
        with subprocess.Popen(
            self.cmd,
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as p:
            timer = threading.Timer(110, p.kill)

            def send(line):
                p.stdin.write(line)
                p.stdin.flush()

            try:
                timer.start()
                send(self.source(role, worker))
                yield p.stdout.readline, send
                p.stdin.close()
                require(p.wait(12) == 0 and not p.stdout.read(1), "worker_exit")
            finally:
                timer.cancel()
                if p.poll() is None:
                    p.kill()
                    p.wait(6)


class Lease:
    """One request per transaction, retaining a session-level lock until disconnect."""

    def __init__(self, conn):
        self.conn = conn

    def __getattr__(self, name):
        return getattr(self.conn, name)

    @property
    def autocommit(self):
        return self.conn.autocommit

    @autocommit.setter
    def autocommit(self, value):
        self.conn.autocommit = value

    def close(self):
        self.conn.autocommit = True


def exclusive(conn):
    require(
        conn.autocommit
        and conn.execute("""SELECT pg_try_advisory_lock(350026,350035)
      WHERE session_user='general35_host' AND current_user=session_user
      AND current_database()='general_lab'""").fetchone()
        == (True,),
        "busy",
    )


def connect_host(host, password):
    require(
        host
        and re.fullmatch(r"[a-z0-9.-]+\.neon\.tech", host)
        and sha256(host.encode("ascii")).hexdigest() == HOST_PIN
        and password,
        "destination",
    )
    from importlib.metadata import version

    import certifi
    import psycopg

    require(
        psycopg.pq.version() >= 170000 and version("certifi") == "2026.10.23", "driver"
    )
    ca = Path(certifi.where()).resolve(strict=True)
    require(Path(sys.prefix).resolve() in ca.parents, "trust")
    for name in list(os.environ):
        if name.upper().startswith(("PG", "SSL_CERT_", "OPENSSL_")):
            del os.environ[name]
    os.environ["SSL_CERT_FILE"] = str(ca)
    conn = psycopg.connect(
        host=host,
        port=5432,
        dbname="general_lab",
        user="general35_host",
        password=password,
        sslmode="verify-full",
        sslrootcert="system",
        channel_binding="require",
        gssencmode="disable",
        prepare_threshold=None,
        connect_timeout=12,
        autocommit=True,
        options="-c statement_timeout=15000 -c lock_timeout=5000",
        application_name="GENERAL35-broker-lab",
    )
    try:
        require(
            conn.pgconn.ssl_in_use
            and conn.info.host == host
            and conn.info.port == 5432
            and conn.info.user == "general35_host"
            and conn.info.dbname == "general_lab",
            "transport",
        )
        return conn
    except BaseException:
        conn.close()
        raise


def launch():
    stage = "bootstrap"
    try:
        host, password = os.environ.pop("PGHOST"), os.environ.pop("PGPASSWORD")
        require(
            sys.platform == "win32"
            and sys.flags.isolated
            and sys.flags.dont_write_bytecode,
            "platform",
        )
        stage = "inventory"
        pair = WindowsPair()
        pins, users = pair.read()
        stage = "tls"
        with connect_host(host, password) as conn:
            del password
            exclusive(conn)
            stage = "binding"
            broker = host_broker(lambda: Lease(conn), pins, users)
            from scripts.general35_public_lab import mission

            stage = "public"
            report = mission(
                conn,
                broker,
                pins,
                pair.channel,
                Path(os.environ["LOCALAPPDATA"])
                / "GENERAL"
                / "territory35-20261226.sqlite",
            )
            require(pair.read() == (pins, users), "registry_changed")
            print(json.dumps(report, sort_keys=True), flush=True)
        return 0
    except Exception as exc:  # noqa: BLE001 - report only fixed failure codes
        print(
            "GENERAL35_STOP",
            stage,
            str(exc) if type(exc) is Stop else "private_check_failed",
        )
        return 1
