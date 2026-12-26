"""Run the complete host protocol against a disposable Unix-socket cluster."""

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import test_broker35_native as native
import test_connectors_ibge44 as ibge
from test_colony_pair35 import WORKER, provision

from scripts import general35_pair_owner as owner
from scripts import general35_pair_review as review
from scripts import general35_public_lab as public
from scripts import general35_resume_lab as resume
from scripts import general35_session_lab as lab


class Gates(unittest.TestCase):
    def test_no_freeform_arguments(self):
        self.assertEqual(public.task.validated("5107040"), 5107040)
        for raw in (
            "5107040\n",
            "0",
            "../5107040",
            "5107040; echo",
            "５１０７０４０",
            "9900000",
            5107040,
            None,
        ):
            with self.assertRaises((ValueError, ibge.ibge.ConnectorError)):
                public.task.validated(raw)

    def test_unknown_endpoint_rejected_before_login(self):
        for endpoint in ("localhost", "wrong.neon.tech", ""):
            with self.assertRaises(lab.Stop):
                lab.connect_host(endpoint, "not-a-password")

    def test_transport_preserves_input(self):
        import base64

        request = b'{"case":7}\n'
        p = subprocess.run(
            [sys.executable, "-I", "-B", "-c", lab.SHIM],
            input=base64.b64encode(
                b"import sys;sys.stdout.buffer.write(sys.stdin.buffer.readline())"
            )
            + b"\n"
            + request,
            check=True,
            capture_output=True,
            timeout=5,
        )
        self.assertEqual(p.stdout, request)
        instance = lab.WindowsPair.__new__(lab.WindowsPair)
        for role in ("inventory", "general", "micelio"):
            source = instance.source(role)
            self.assertLess(len(source), 60001)
            compile(base64.b64decode(source), "<test>", "exec")
        with self.assertRaises(lab.Stop):
            instance.source("other")

    def test_no_credentials_in_worker(self):
        self.assertNotIn("PGPASSWORD", lab.STEP_WORKER + lab.BOOT)
        self.assertNotIn("create=True", lab.STEP_WORKER)
        self.assertNotIn("enroll", lab.BOOT)
        self.assertEqual(sum(map(len, lab.ACTIONS)), 33)


class LiveProtocolFixture(native.PostgreSQLTests):
    def check_channel(self, admin, connect):
        with tempfile.TemporaryDirectory() as tmp, connect() as conn:
            conn.autocommit = True
            root = Path(tmp)
            pins, users = {}, {}
            for n, role in enumerate(("general", "micelio")):
                actor, pub = provision(root, role)
                pins[role] = {"actor": actor, "public": pub.hex()}
                users[role] = (800 + n, 900 + n)
            pin = review.digest([review.DOMAIN, review.plan(pins, users)])
            with self.assertRaises(lab.Stop):
                lab.host_broker(connect, pins, users)
            with patch.object(lab, "COMMITMENT", pin):
                broker = lab.host_broker(lambda: lab.Lease(conn), pins, users)
            with self.assertRaises(lab.Stop):
                lab.before(conn, broker)
            lab.exclusive(conn)
            with connect() as other:
                other.autocommit = True
                with self.assertRaises(lab.Stop):
                    lab.exclusive(other)

            def prove(role, account, frame):
                from cryptography.hazmat.primitives.asymmetric.ed25519 import (
                    Ed25519PrivateKey,
                )

                raw = (root / role / "worker35.key").read_bytes()
                return Ed25519PrivateKey.from_private_bytes(raw[-32:]).sign(frame)

            owner.enroll_first(
                admin,
                expected_pin=pin,
                run_id="42",
                read_private=lambda: (pins, users),
                invoke_private=prove,
            )
            pids = []

            @contextmanager
            def channel(role, worker=None):
                cmd = [*WORKER, "step", role, "."]
                if worker is not None:
                    if worker == resume.FINISH:
                        self.assertEqual(role, "general")
                    else:
                        self.assertEqual(worker, public.executable())
                    code = worker.replace(
                        "os.geteuid()==0 or os.getgroups() or os.access(peer,os.X_OK)",
                        "False",
                    )
                    cmd = [
                        sys.executable,
                        "-I",
                        "-B",
                        "-c",
                        code,
                        str(Path(__file__).resolve().parents[1]),
                        role,
                        "unused",
                    ]
                with subprocess.Popen(
                    cmd,
                    cwd=root / role,
                    env={},
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                ) as p:
                    try:
                        pids.append(p.pid)

                        def send(frame):
                            if (
                                getattr(self, "interrupt", False)
                                and len(pids) == 3
                                and json.loads(frame).get("receipt", {}).get("action")
                                == "read_memory"
                            ):
                                raise InterruptedError("after_commit_19")
                            p.stdin.write(frame)
                            p.stdin.flush()

                        yield p.stdout.readline, send
                        self.assertEqual(p.wait(10), 0)
                    finally:
                        if p.poll() is None:
                            p.kill()

            if getattr(self, "interrupt", False):
                with self.assertRaisesRegex(InterruptedError, "after_commit_19"):
                    lab.cycle(conn, broker, pins, channel)
                rows = admin.execute(
                    "SELECT receipt_id::text FROM general_colony35.broker_receipt"
                ).fetchall()
                self.assertEqual(len(rows), 19)
                with self.assertRaisesRegex(lab.Stop, "wrong_prefix"):
                    resume.run_recovery(conn, broker, pins, channel)
                with patch.object(resume, "PREFIX", resume.receipt_digest(rows)):
                    recovery = resume.run_recovery(conn, broker, pins, channel)
                    self.assertEqual(recovery["receipts"], 37)
                    self.assertEqual(recovery["new_preparations"], 0)
                    with self.assertRaisesRegex(lab.Stop, "wrong_prefix"):
                        resume.run_recovery(conn, broker, pins, channel)
                    if getattr(self, "use_sources", False):
                        responses = {
                            ibge.LOCAL_URL: ibge.LOCAL,
                            ibge.SIDRA_URL: [ibge.ibge.SIDRA_HEADER, ibge.SIDRA_ROW],
                        }

                        def fetch(url):
                            if getattr(self, "transport_error", False):
                                raise ibge.ibge.ConnectorError("transport_tls")
                            return ibge.fixture(url, responses[url])

                        path = root / "territory35-20261226.sqlite"
                        with (
                            patch.object(public, "PRIOR", recovery["receipt_digest"]),
                            patch.object(
                                ibge.ibge, "_https_get", side_effect=fetch
                            ) as fake,
                        ):
                            if getattr(self, "transport_error", False):
                                with self.assertRaisesRegex(
                                    lab.Stop, "public_get_transport_tls"
                                ):
                                    public.mission(conn, broker, pins, channel, path)
                                self.assertEqual(fake.call_count, 1)
                                self.assertEqual(
                                    admin.execute(
                                        "SELECT count(*) FROM general_colony35.session WHERE closed_at IS NULL"
                                    ).fetchone(),
                                    (0,),
                                )
                                return
                            got = public.mission(conn, broker, pins, channel, path)
                            self.assertEqual(got["receipts"], 69)
                            self.assertEqual(got["comparison"]["residents"], 85146)
                            with self.assertRaises(lab.Stop):
                                public.mission(conn, broker, pins, channel, path)
                            self.assertEqual(
                                [a.args[0] for a in fake.call_args_list],
                                [ibge.LOCAL_URL, ibge.SIDRA_URL],
                            )
                            self.assertEqual(
                                admin.execute(
                                    "SELECT count(*) FROM general_colony35.memory"
                                ).fetchone(),
                                (12,),
                            )
                            self.assertEqual(len(pids), 12)
                            with patch.object(public, "ANCHOR", got["receipt_digest"]):
                                reread = public.authorized(
                                    conn, broker, pins, channel, root, "5107040"
                                )
                                self.assertEqual(reread["state"], "PUBLIC35_RECALLED")
                                self.assertEqual(reread["receipts"], 77)
                                self.assertEqual(
                                    reread["comparison"], got["comparison"]
                                )
                                self.assertEqual(reread["public_gets"], 0)
                                self.assertEqual(fake.call_count, 2)
                                with self.assertRaisesRegex(
                                    lab.Stop, "missing_host_journal"
                                ):
                                    public.authorized(
                                        conn,
                                        broker,
                                        pins,
                                        channel,
                                        root / "general",
                                        "5107040",
                                    )
                                self.assertEqual(fake.call_count, 2)
                                responses[ibge.ibge.LOCAL + "5103403"] = {
                                    **ibge.LOCAL,
                                    "id": 5103403,
                                    "nome": "Cuiabá",
                                }
                                responses[
                                    ibge.ibge.SIDRA + "5103403" + ibge.ibge.SIDRA_END
                                ] = [
                                    ibge.ibge.SIDRA_HEADER,
                                    {
                                        **ibge.SIDRA_ROW,
                                        "D1C": "5103403",
                                        "D1N": "Cuiabá (MT)",
                                        "V": "123",
                                    },
                                ]
                                other = public.authorized(
                                    conn, broker, pins, channel, root, "5103403"
                                )
                                self.assertEqual(other["comparison"]["residents"], 123)
                                self.assertEqual(other["public_gets"], 2)
                                after = public.authorized(
                                    conn, broker, pins, channel, root, "5107040"
                                )
                                self.assertEqual(after["comparison"], got["comparison"])
                                self.assertEqual(after["public_gets"], 0)
                                self.assertEqual(fake.call_count, 4)
                            return
                self.assertEqual(len(pids), 7)
                self.assertEqual(
                    admin.execute(
                        "SELECT count(*) FROM general_colony35.session WHERE closed_at IS NULL"
                    ).fetchone(),
                    (0,),
                )
                self.assertEqual(
                    admin.execute(
                        "SELECT count(*) FROM general_colony35.broker_receipt WHERE repeated"
                    ).fetchone(),
                    (0,),
                )
                return
            out = lab.cycle(conn, broker, pins, channel)
            self.assertEqual(len(set(pids)), 5)
            self.assertEqual(out["receipts"], 33)
            self.assertEqual(out["memory_restored_by"], 2)
            self.assertEqual(out["offline_preparations"], 2)
            self.assertNotIn(pins["general"]["actor"], json.dumps(out))
            self.assertNotIn(pins["micelio"]["actor"], json.dumps(out))
            with self.assertRaisesRegex(lab.Stop, "reconcile"):
                lab.cycle(conn, broker, pins, channel)
            self.assertEqual(len(pids), 5)
            self.assertEqual(
                admin.execute(
                    "SELECT count(*) FROM general_colony35.memory"
                ).fetchone(),
                (4,),
            )
            self.assertEqual(
                admin.execute(
                    "SELECT count(*) FROM general_colony35.session WHERE closed_at IS NULL"
                ).fetchone(),
                (0,),
            )
            sql = "SELECT encode(sha256(convert_to(string_agg(receipt_id::text,'' ORDER BY receipt_id),'UTF8')),'hex') FROM general_colony35.broker_receipt"
            self.assertEqual(admin.execute(sql).fetchone()[0], out["receipt_digest"])


class InterruptedExchange(LiveProtocolFixture):
    interrupt = True


class PublicExchange(InterruptedExchange):
    use_sources = True


class UnavailableSource(PublicExchange):
    transport_error = True


class PackagedWorkflow(unittest.TestCase):
    def test_manual_guard_and_source_inventory(self):
        import ast
        import hashlib
        import textwrap

        from scripts.general35_pair_source import PATHS

        root = Path(__file__).resolve().parents[1]
        wf = (root / ".github/workflows/general35-sessions-lab.yml").read_text()
        policy, body = wf.split("        run: |\n")
        self.assertEqual(wf.count("secrets."), 2)
        self.assertIn("secrets.GENERAL_LAB_HOST_PASSWORD", policy)
        self.assertIn("secrets.GENERAL_LAB_PGHOST", policy)
        for term in (
            "workflow_dispatch",
            "github.repository_id == '1389293938'",
            "refs/heads/main",
            "github.actor_id == '334182461'",
            "github.run_attempt == '1'",
            "environment: lab",
            "permissions: {}",
            "runs-on: [self-hosted, Windows, X64, general-lab]",
        ):
            self.assertIn(term, policy)
        for term in (
            "pull_request",
            "schedule:",
            "uses:",
            "OWNER_PASSWORD",
            "secrets.GITHUB_TOKEN",
        ):
            self.assertNotIn(term, wf)
        self.assertIn("CITY35: " + chr(36) + "{{ inputs.municipio }}", policy)
        self.assertNotIn(chr(36) + "{{", body)
        src = textwrap.dedent(body)
        compile(src, "<workflow>", "exec")
        v = {
            s.targets[0].id: ast.literal_eval(s.value)
            for s in ast.parse(src).body
            if isinstance(s, ast.Assign)
        }
        self.assertEqual(
            sorted(
                [
                    *PATHS,
                    "core/colony_pipe35.py",
                    "scripts/general35_resume_lab.py",
                    "scripts/general35_public_lab.py",
                    "scripts/general35_public_task.py",
                    "core/colony_content_resolver35.py",
                    "core/colony_fontes_result35.py",
                    "core/colony_lifecycle_reconcile35.py",
                    "docs/missoes/role_inventory35.json",
                    "scripts/general35_pair_review.py",
                    "scripts/general35_session_lab.py",
                ]
            ),
            v["FILES"],
        )
        digest = hashlib.sha256()
        with tempfile.TemporaryDirectory() as d:
            for path in v["FILES"]:
                b = (root / path).read_bytes()
                digest.update(hashlib.sha256(b).digest())
                dest = Path(d) / path
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes(b)
            self.assertEqual(digest.hexdigest(), v["PIN"])
            for package in ("core", "general_executor", "scripts"):
                (Path(d) / package / "__init__.py").touch(exist_ok=False)
            p = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    "-c",
                    (
                        "import sys;sys.path.insert(0,sys.argv[1]);"
                        "from scripts.general35_session_lab import launch;from general_executor.worker35 import ROOT;"
                        "from core.colony_pair35 import verify_all;assert len(verify_all(ROOT))==4"
                    ),
                    d,
                ],
                check=False,
                cwd=d,
                env={},
                timeout=12,
                capture_output=True,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
