"""Transport checks on synthetic signers. No network or DB calls."""

import hashlib
import io
import os
import subprocess
import tempfile
import textwrap
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import test_broker35_native as native
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from test_general35_pair_review import ENV

from scripts import general35_pair_review as g
from scripts import general35_pair_transfer as t
from scripts.general35_pair_source import ROOT


class TestTransport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=3072)

    def setUp(self):
        self.signers = {r: ed25519.Ed25519PrivateKey.generate() for r in t.ROLES}
        self.pins = {
            r: {
                "actor": "new35-" + uuid4().hex,
                "public": k.public_key().public_bytes_raw().hex(),
            }
            for r, k in self.signers.items()
        }
        self.users = {"general": (301, 302), "micelio": (401, 402)}
        self.p = g.plan(self.pins, self.users)
        self.config = {
            "commitment": g.digest([g.DOMAIN, self.p]),
            "receiver": self.key.public_key()
            .public_bytes(
                serialization.Encoding.DER,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .hex(),
            "challenge": "1" * 64,
            "run": ENV["GITHUB_RUN_ID"],
            "commit": ENV["GITHUB_SHA"],
        }
        self.enterContext(
            patch.object(g, "read_host", return_value=(self.pins, self.users))
        )
        self.enterContext(
            patch.object(
                g, "invoke", side_effect=lambda r, ids, f: self.signers[r].sign(f)
            )
        )

    def test_roundtrip_and_different_encodings(self):
        packet = t.seal(g, self.config)
        self.assertEqual(len(packet), 1436)
        self.assertEqual(t.open_for_owner(g, self.config, self.key, packet), self.p)
        self.assertNotEqual(t.seal(g, self.config), packet)
        for values in self.pins.values():
            for item in values.values():
                self.assertNotIn(item.encode(), packet)

    def test_mismatch_and_staleness(self):
        packet = t.seal(g, self.config)
        for name, value in (
            ("commit", "b" * 40),
            ("challenge", "c" * 64),
            ("run", "654321"),
            ("commitment", "1" * 64),
        ):
            with self.assertRaises(InvalidTag):
                t.open_for_owner(g, {**self.config, name: value}, self.key, packet)
        with self.assertRaises(InvalidTag):
            t.open_for_owner(
                g, self.config, self.key, packet[:-1] + bytes([packet[-1] ^ 1])
            )
        with self.assertRaises(PermissionError):
            t.open_for_owner(g, self.config, self.key, packet[:300])
        with (
            patch.object(time, "time", return_value=time.time() + 720),
            self.assertRaises(PermissionError),
        ):
            t.open_for_owner(g, self.config, self.key, packet)
        with self.assertRaises(PermissionError):
            t.seal(g, {**self.config, "commitment": "0" * 64})
        with (
            patch.object(
                g,
                "invoke",
                side_effect=lambda r, ids, f: self.signers["general"].sign(f),
            ),
            self.assertRaises(InvalidSignature),
        ):
            t.seal(g, self.config)

    def test_job_separation_and_exact_sources(self):
        raw = (ROOT / ".github/workflows/general35-pair-handoff.yml").read_text()
        win, ubuntu = raw.split("\n  relay:\n")
        self.assertIn("permissions: {}", win)
        self.assertEqual(raw.count("environment: lab"), 2)
        self.assertNotIn("secrets.", win)
        self.assertNotIn("uses:", raw)
        self.assertNotIn("inputs:", raw)
        self.assertIn("ubuntu-24.04", ubuntu)
        self.assertIn("PGSSLMODE=verify-full", ubuntu)
        self.assertNotIn("general_colony35", ubuntu)
        self.assertNotIn("postgres://", raw)
        self.assertIn("general35_intake.sealed_record", ubuntu)
        shell = textwrap.dedent(ubuntu.split("        run: |\n")[1])
        subprocess.run(["bash", "-n"], input=shell, text=True, check=True)
        src = textwrap.dedent(win.split("        run: |\n")[1])
        ns = {"__name__": "test"}
        exec(compile(src, "<verify>", "exec"), ns)  # noqa: S102
        t._context(
            g, dict(ns["CONFIG"], commit=ENV["GITHUB_SHA"], run=ENV["GITHUB_RUN_ID"])
        )
        ns["CONFIG"] = {
            k: self.config[k] for k in ("commitment", "challenge", "receiver")
        }

        def pinned(sha, name, pin):
            code = (ROOT / "scripts" / name).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(code).hexdigest(), pin)
            return code

        ns["pinned"] = pinned

        def run(cmd, **kw):
            if cmd[-1] == "--quiet":
                return subprocess.CompletedProcess(cmd, 0, b"Ubuntu-24.04\n")
            program = kw["input"].decode("utf-8")
            head, call = program.split("\nprint(seal(gate,")
            scope = {"__name__": "test"}
            exec(compile(head, "<host>", "exec"), scope)  # noqa: S102
            scope["gate"].invoke = g.invoke
            scope["gate"].read_host = g.read_host
            with redirect_stdout(io.StringIO()) as stream:
                exec(compile("print(seal(gate," + call, "<host>", "exec"), scope)  # noqa: S102
            return subprocess.CompletedProcess(
                cmd, 0, stream.getvalue().encode("ascii")
            )

        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "out"
            with (
                patch.dict(os.environ, {**ENV, "GITHUB_OUTPUT": str(f)}, clear=True),
                patch.object(Path, "is_file", return_value=True),
                patch.object(subprocess, "run", side_effect=run),
                patch.object(time, "time", return_value=1798200000),
                redirect_stdout(io.StringIO()) as log,
            ):
                ns["launch"]()
                value = f.read_text()
                self.assertRegex(value, r"^sealed=[0-9a-f]{2872}\n\Z")
                packet = bytes.fromhex(value.split("=")[1])
                self.assertEqual(
                    t.open_for_owner(g, self.config, self.key, packet), self.p
                )
                self.assertEqual(
                    log.getvalue().strip(),
                    "OPERATOR_PACKET_SHA256 " + hashlib.sha256(packet).hexdigest(),
                )


class Inbox(native.PostgreSQLTests):
    def check_channel(self, admin, connect):
        import psycopg

        template = (ROOT / "sql/general35_intake_once.sql").read_text()
        with self.assertRaises(psycopg.Error):
            admin.execute(template)
        statement = template.replace("__REVIEWED_SHA__", "e" * 40).replace(
            "2026-12-25 15:45:00+00", "2099-01-01 00:00:00+00"
        )
        admin.execute(statement)
        with connect() as host:
            host.autocommit = True
            insert = "INSERT INTO general35_intake.sealed_record(run_id,source_sha,ciphertext) VALUES (42,%s,%s)"
            with self.assertRaises(psycopg.Error):
                host.execute(insert, ("b" * 40, b"x" * 1436))
            with self.assertRaises(psycopg.Error):
                host.execute(insert, ("e" * 40, b"x"))
            host.execute(insert, ("e" * 40, b"x" * 1436))
            for action in [
                "SELECT * FROM general35_intake.sealed_record",
                "UPDATE general35_intake.sealed_record SET run_id=1",
                "INSERT INTO general_colony35.broker_epoch VALUES(1,'x',repeat('a',64))",
            ]:
                with self.assertRaises(psycopg.Error):
                    host.execute(action)
            with self.assertRaises(psycopg.Error):
                host.execute(insert, ("e" * 40, b"y" * 1436))
        self.assertEqual(
            admin.execute(
                "SELECT run_id,octet_length(ciphertext) FROM general35_intake.sealed_record"
            ).fetchall(),
            [(42, 1436)],
        )
        self.assertEqual(
            admin.execute("SELECT count(*) FROM general_colony35.identity").fetchone(),
            (0,),
        )
