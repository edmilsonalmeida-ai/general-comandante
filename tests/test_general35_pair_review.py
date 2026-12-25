"""Review is an offline proof. No credentials, enrollment or network."""

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from core.colony_postgres_broker import Authenticator, Binding, Broker
from core.colony_registry import ColonyRegistry
from general_executor.worker35 import _directory, _key
from scripts import general35_pair_review as r
from scripts.general35_pair_source import ROOT, build

SCRIPT = ROOT / "scripts/general35_pair_review.py"
YAML = ROOT / ".github/workflows/general35-wsl-pair-review.yml"
RUN = "123456"
ENV = {
    "RUNNER_NAME": "GENERAL-LAB-WINDOWS",
    "GITHUB_ACTOR": "edmilsonalmeida-ai",
    "GITHUB_REF": "refs/heads/main",
    "GITHUB_REPOSITORY": "edmilsonalmeida-ai/general-comandante",
    "GITHUB_EVENT_NAME": "workflow_dispatch",
    "GITHUB_RUN_ATTEMPT": "1",
    "GITHUB_RUN_ID": RUN,
    "GITHUB_SHA": "1" * 40,
    "SystemRoot": "mock",
}


class Review(unittest.TestCase):
    def setUp(self):
        self.keys = {role: Ed25519PrivateKey.generate() for role in r.ACCOUNTS}
        self.pins = {
            role: {
                "actor": "new35-" + uuid4().hex,
                "public": key.public_key().public_bytes_raw().hex(),
            }
            for role, key in self.keys.items()
        }
        self.users = {"general": (910, 910), "micelio": (911, 911)}
        self.seen = []

    def sign(self, role, account, frame):
        self.assertEqual(account, self.users[role])
        self.seen.append(json.loads(frame))
        return self.keys[role].sign(frame)

    def test_seal_matches_existing_broker_and_approved_scopes(self):
        p = r.plan(self.pins, self.users)
        registry = ColonyRegistry(
            p["manifest"], inventory_path=ROOT / "docs/missoes/role_inventory35.json"
        )
        pins = {a: bytes.fromhex(row[1]) for a, row in p["principals"].items()}
        auth = Authenticator(
            pins,
            audience=r.AUDIENCE,
            epoch=r.EPOCH,
            generation=1,
            manifest_digest=registry.digest,
        )
        bindings = {
            e.agent_id: Binding(e.agent_id, "general35_" + e.role, e.runtime_binding)
            for e in registry.list_agents()
        }
        b = Broker(lambda: self.fail("db reached"), auth, registry, bindings)
        self.assertEqual(p["seal"], b.seal)
        for e in registry.list_agents():
            self.assertEqual(
                set(e.capabilities),
                {
                    "broker35",
                    "fontes44.deepseek_preparar",
                    "fontes44.ibge_municipality_get",
                    "fontes44.sidra_population_2022_get",
                },
            )
        self.assertEqual(len({e.memory_ref for e in registry.list_agents()}), 2)

    def test_freshness_and_output(self):
        a, b = r.review(self.pins, self.users, RUN, self.sign)
        c, d = r.review(self.pins, self.users, RUN, self.sign)
        self.assertEqual(a, c)
        self.assertNotEqual(b, d)
        self.assertEqual(len({f["nonce"] for f in self.seen}), 8)
        self.assertEqual(
            [f["purpose"] for f in self.seen[:4]],
            ["possession"] * 2 + ["local-check"] * 2,
        )
        for f in self.seen:
            self.assertEqual(
                (f["epoch"], f["audience"], f["generation"], f["commitment"], f["run"]),
                (r.EPOCH, r.AUDIENCE, 1, a, RUN),
            )
        with (
            patch.object(r, "read_host", return_value=(self.pins, self.users)),
            patch.object(r, "invoke", self.sign),
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            r.main(RUN)
        self.assertRegex(out.getvalue(), r"^REVIEW35_OK [0-9a-f]{64} [0-9a-f]{64}\n\Z")
        for row in self.pins.values():
            self.assertFalse(any(val in out.getvalue() for val in row.values()))

    def test_deny_swap_replay_wrong_role_wrong_epoch_timeout(self):
        for field, wrong in [
            ("role", "micelio"),
            ("epoch", "old"),
            ("audience", "other"),
            ("generation", 2),
            ("nonce", "a" * 64),
            ("commitment", "b" * 64),
            ("run", "1"),
        ]:

            def tamper(role, account, frame, field=field, wrong=wrong):
                return self.keys[role].sign(
                    r.canonical({**json.loads(frame), field: wrong})
                )

            with self.assertRaises(InvalidSignature):
                r.review(self.pins, self.users, RUN, tamper)
        with self.assertRaises(InvalidSignature):
            r.review(
                self.pins,
                self.users,
                RUN,
                lambda role, account, f: self.keys["micelio"].sign(f),
            )
        with (
            patch.object(r.time, "monotonic", side_effect=[0, 100]),
            self.assertRaises(PermissionError),
        ):
            r.review(self.pins, self.users, RUN, self.sign)

    def test_invalid_or_changed_record(self):
        for field in ["public", "actor"]:
            pins = deepcopy(self.pins)
            pins["micelio"][field] = pins["general"][field]
            with self.assertRaises(PermissionError):
                r.plan(pins, self.users)
        for ids in ((910, 922), (922, 910), (0, 912)):
            with self.assertRaises(PermissionError):
                r.plan(self.pins, dict(self.users, micelio=ids))
        for value in ("not-numeric", "0", "1\n", "1); exit()"):
            with self.assertRaises(PermissionError):
                r.review(self.pins, self.users, value, self.sign)
        with self.assertRaises(PermissionError):
            json.loads('{"k":"a","k":"b"}', object_pairs_hook=r.unique)
        with (
            patch.object(
                r, "read_host", side_effect=[(self.pins, self.users), ({}, self.users)]
            ),
            patch.object(r, "invoke", self.sign),
            self.assertRaises(PermissionError),
        ):
            r.main(RUN)

    @unittest.skipUnless(
        os.name == "posix" and os.getuid() != 0, "unprivileged fixture"
    )
    def test_actual_child_uses_only_the_pinned_package_and_existing_key(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            app = tmp / "source"
            for path, value in json.loads(build()).items():
                target = app / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(value, encoding="utf-8")
            child = (
                "from unittest.mock import patch\nwith patch('os.getgroups',return_value=[]):\n"
                + textwrap.indent(r.CHILD, "    ")
            )
            actor_keys = {}
            for idx, role in enumerate(r.ACCOUNTS):
                home = tmp / role
                home.mkdir(mode=0o700)
                fd = _directory(home)
                try:
                    actor, key = _key(fd, role, create=True)
                finally:
                    os.close(fd)
                actor_keys[role] = {
                    "actor": actor,
                    "public": key.public_key().public_bytes_raw().hex(),
                }

            def child_call(role, account, frame):
                # CI uses one UID. Test frame contents and process separation only.
                f = json.loads(frame)
                f.update(uid=os.getuid(), gid=os.getgid())
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-B",
                        "-c",
                        child,
                        str(app),
                        role,
                        str(tmp / "absent"),
                    ],
                    env={},
                    cwd=tmp / role,
                    capture_output=True,
                    input=r.canonical(f),
                    check=True,
                    timeout=15,
                )
                self.assertRegex(proc.stdout, rb"^[0-9a-f]{128}\n\Z")
                from cryptography.hazmat.primitives.asymmetric.ed25519 import (
                    Ed25519PublicKey,
                )

                key = Ed25519PublicKey.from_public_bytes(
                    bytes.fromhex(actor_keys[role]["public"])
                )
                key.verify(bytes.fromhex(proc.stdout.decode("ascii")), r.canonical(f))

            for role in r.ACCOUNTS:
                for purpose in ("possession", "local-check"):
                    child_call(
                        role,
                        None,
                        r.canonical(
                            {
                                **actor_keys[role],
                                "domain": r.DOMAIN,
                                "role": role,
                                "audience": r.AUDIENCE,
                                "generation": 1,
                                "expected": r.PREPARED,
                                "purpose": purpose,
                            }
                        ),
                    )


class Launcher(unittest.TestCase):
    def setUp(self):
        self.header, body = YAML.read_text(encoding="utf-8").split("        run: |\n")
        self.ns = {"__name__": "test_only"}
        exec(compile(textwrap.dedent(body), "<review>", "exec"), self.ns)  # noqa: S102
        self.code = SCRIPT.read_bytes().replace(b"\r\n", b"\n")

    def test_manual_only_and_no_credentials_or_reinstallation(self):
        self.assertEqual(hashlib.sha256(self.code).hexdigest(), self.ns["PIN"])
        for word in (
            "workflow_dispatch:",
            "permissions: {}",
            "environment: lab",
            "github.actor_id ==",
            "github.ref == 'refs/heads/main'",
            "github.actor == github.repository_owner",
            "github.run_attempt == '1'",
            "github.repository_id ==",
        ):
            self.assertIn(word, self.header)
        for word in (
            "secrets.",
            "uses:",
            "inputs:",
            "pull_request",
            "schedule:",
            "push:",
        ):
            self.assertNotIn(word, YAML.read_text())
        for word in (
            b"create=True",
            b"useradd",
            b"psycopg",
            b"provision(",
            b"install(",
            b"os.chown",
        ):
            self.assertNotIn(word, self.code)
        for k in (
            "GITHUB_ACTOR",
            "GITHUB_SHA",
            "GITHUB_RUN_ID",
            "GITHUB_EVENT_NAME",
            "GITHUB_RUN_ATTEMPT",
            "GITHUB_REF",
            "GITHUB_REPOSITORY",
            "RUNNER_NAME",
        ):
            with (
                patch.dict(os.environ, {**ENV, k: "invalid"}, clear=True),
                patch("urllib.request.build_opener") as network,
                self.assertRaises(PermissionError),
            ):
                self.ns["launch"]()
            network.assert_not_called()

    def launch(self, output, code):
        opener = MagicMock()
        rsp = opener.open.return_value.__enter__.return_value
        rsp.status = 200
        rsp.geturl.return_value = (
            "https://raw.githubusercontent.com/"
            + ENV["GITHUB_REPOSITORY"]
            + "/"
            + ENV["GITHUB_SHA"]
            + "/scripts/general35_pair_review.py"
        )
        rsp.read.return_value = code

        def run(cmd, **kw):
            if cmd[-1] == "--quiet":
                return subprocess.CompletedProcess(cmd, 0, b"Ubuntu-24.04\n")
            self.assertEqual(cmd[-4:], ["/usr/bin/python3", "-I", "-B", "-"])
            self.assertEqual(kw["input"], code + b"\nmain('123456')\n")
            compile(kw["input"], "<review>", "exec")
            return subprocess.CompletedProcess(cmd, 0, output, b"private")

        with (
            patch.dict(os.environ, ENV, clear=True),
            patch.object(Path, "is_file", return_value=True),
            patch("urllib.request.build_opener", return_value=opener),
            patch.object(subprocess, "run", side_effect=run),
            contextlib.redirect_stdout(io.StringIO()) as buf,
        ):
            self.ns["launch"]()
        return json.loads(buf.getvalue())

    def test_digest_only_and_refuse_tamper(self):
        marker = b"REVIEW35_OK " + b"a" * 64 + b" " + b"b" * 64 + b"\n"
        report = self.launch(marker, self.code)
        self.assertFalse(report["binding_proven"])
        self.assertEqual(report["db_writes"], 0)
        self.assertNotIn("private", str(report))
        for bad in (marker + b"private", marker[:-3], marker.replace(b"b", b"a")):
            with self.assertRaises(PermissionError):
                self.launch(bad, self.code)
        with self.assertRaises(PermissionError):
            self.launch(marker, self.code + b"#")
