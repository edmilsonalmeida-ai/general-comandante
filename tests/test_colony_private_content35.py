import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from core.colony_content_resolver35 import (
    ContentScope, MAX_BYTES, MAX_ROWS, read_private_content,
)
from core.colony_postgres_broker import Broker
from core.colony_private_content35 import PrivateContentStore


class PrivateContentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "private.sqlite"
        self.store = PrivateContentStore(self.path)
        self.value = b"synthetic lesson"
        self.ref = self.store.put(self.value)
        self.scope = ContentScope("general-fixture", "session-1", 1,
                                  "read_memory", "lesson", self.ref)

    def test_persistence_and_default_deny(self):
        with self.assertRaises(PermissionError):
            self.store.resolve_batch([self.scope])
        self.store.grant(self.scope)
        reopened = PrivateContentStore(self.path)
        self.assertEqual(reopened.resolve_batch([self.scope]), (self.value,))
        reopened.revoke(self.scope)
        with self.assertRaises(PermissionError):
            self.store.resolve_batch([self.scope])

    def test_scope_isolation(self):
        self.store.grant(self.scope)
        for changes in ({"actor": "micelio-fixture"}, {"session": "session-2"},
                        {"generation": 2}, {"action": "read_messages"},
                        {"subject": "other"}):
            with self.subTest(changes=changes), self.assertRaises(PermissionError):
                self.store.resolve_batch([replace(self.scope, **changes)])

    def test_no_partial_batch(self):
        self.store.grant(self.scope)
        with self.assertRaises(PermissionError):
            self.store.resolve_batch([self.scope, replace(self.scope, subject="other")])

    def test_limits(self):
        with self.assertRaises(ValueError):
            self.store.put(b"x" * (MAX_BYTES + 1))
        self.store.grant(self.scope)
        with self.assertRaises(PermissionError):
            self.store.resolve_batch([self.scope] * (MAX_ROWS + 1))
        ref = self.store.put(b"x" * MAX_BYTES)
        big = replace(self.scope, reference=ref)
        self.store.grant(big)
        with self.assertRaises(PermissionError):
            self.store.resolve_batch([big] * 5)

    def test_broker_read_integration_and_live_revocation(self):
        self.store.grant(self.scope)
        broker = object.__new__(Broker)
        parameter = {"actor": self.scope.actor, "session": self.scope.session,
                     "generation": 1, "action": "read_memory"}
        result = {"receipt": {"fixture": True},
                  "data": [["lesson", 1, {"ref": self.ref}]]}
        with patch.object(Broker, "prepare", return_value=parameter), \
             patch.object(Broker, "_execute", return_value=result):
            got = read_private_content(broker, {}, self.store, lambda _: True)
            self.assertEqual(got["resolved"][0][1], self.value)
            checks = iter([True, False])
            with self.assertRaises(PermissionError):
                read_private_content(broker, {}, self.store, lambda _: next(checks))
            self.store.revoke(self.scope)
            with self.assertRaises(PermissionError):
                read_private_content(broker, {}, self.store, lambda _: True)


if __name__ == "__main__":
    unittest.main()
