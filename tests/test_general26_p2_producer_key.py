"""Synthetic tests for the isolated P2 producer. No live host or secrets."""
import ast
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import textwrap
import unittest
from unittest.mock import patch

from scripts import general26_p2_producer_key as producer

ROOT = Path(__file__).resolve().parents[1]
FLOW = ROOT / ".github/workflows/general26-p2-producer-key-lab.yml"


class ProducerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "producer.ed25519.key"

    def test_create_reread_and_reuse(self):
        record = producer.public_record(self.path, False, lambda: None)
        original = self.path.read_bytes()
        self.assertEqual(set(record), {"status", "public_key_hex", "public_key_sha256"})
        self.assertEqual(record["status"], "CREATED")
        self.assertEqual(len(bytes.fromhex(record["public_key_hex"])), 32)
        self.assertNotIn(original.decode().strip(), json.dumps(record))
        self.assertNotIn(str(self.path), json.dumps(record))
        with patch.object(producer.keys, "generate_keypair_to_file", side_effect=AssertionError):
            again = producer.public_record(self.path, True, lambda: None)
        self.assertEqual(again, dict(record, status="REUSED"))
        self.assertTrue(self.path.read_bytes() == original)

    def test_exclusive_create_refuses_race(self):
        self.path.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            producer.public_record(self.path, False, lambda: None)
        self.assertEqual(self.path.read_bytes(), b"existing")

    def test_invalid_existing_file_never_replaced(self):
        self.path.write_bytes(b"abcd")
        with self.assertRaises(ValueError):
            producer.public_record(self.path, True, lambda: None)
        self.assertEqual(self.path.read_bytes(), b"abcd")

    def test_acl_rejection_precedes_read(self):
        with patch.object(producer.keys, "load_public_from_key_file") as read:
            with self.assertRaises(PermissionError):
                producer.public_record(self.path, True, lambda: producer.store.need(False, "FILE_ACL"))
            read.assert_not_called()

    def test_reject_wrong_fingerprint(self):
        fake = {"public_key_hex": "01" * 32, "public_key_sha256": "00" * 32}
        with patch.object(producer.keys, "load_public_from_key_file", return_value=fake):
            with self.assertRaises(ValueError):
                producer.public_record(self.path, True, lambda: None)

    def test_failure_does_not_echo_path(self):
        out = StringIO()
        with patch.object(producer, "private_target", side_effect=OSError(str(self.path))), redirect_stdout(out):
            self.assertEqual(producer.main(), 1)
        self.assertEqual(out.getvalue().strip(), "P2_PRODUCER_STOP NATIVE_ERROR")

    def test_manual_lab_and_pinned_sources(self):
        source = FLOW.read_text(encoding="utf-8")
        for flag in ("on:\n  workflow_dispatch:\npermissions: {}", "environment: lab",
                     "github.ref == 'refs/heads/main'", "github.run_attempt == '1'",
                     "github.actor == github.repository_owner", "GENERAL-LAB-WINDOWS"):
            self.assertIn(flag, source)
        for bad in ("secrets.", "upload-artifact", "recovery-init", "pull_request:", "push:", "inputs:"):
            self.assertNotIn(bad, source)
        tree = ast.parse(textwrap.dedent(source.split("run: |\n", 1)[1]))
        pins = ast.literal_eval(next(x.value for x in tree.body if isinstance(x, ast.Assign)
                                     and x.targets[0].id == "PINS"))
        self.assertEqual(len(pins), 5)
        for name, expected in pins.items():
            normalized = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(normalized).hexdigest(), expected, name)
