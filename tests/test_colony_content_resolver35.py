import unittest
from hashlib import sha256
from unittest.mock import Mock, patch

from core.colony_postgres_broker import Broker
from core.colony_content_resolver35 import (
    ContentScope, MAX_BYTES, read_content, resolve_content,
)


class ResolverTests(unittest.TestCase):
    def setUp(self):
        self.value = b"synthetic LAB content"
        self.ref = "sha256:" + sha256(self.value).hexdigest()
        self.scope = ContentScope("synthetic-general", "session", 1,
                                  "read_messages", "message", self.ref)

    def test_authorized_digest(self):
        self.assertEqual(resolve_content(self.scope, lambda _: True,
                                         lambda _: self.value), self.value)

    def test_default_deny_before_lookup(self):
        lookup = Mock()
        with self.assertRaises(PermissionError):
            resolve_content(self.scope, lambda _: False, lookup)
        lookup.assert_not_called()

    def test_reject_arbitrary_reference(self):
        scope = ContentScope("a", "s", 1, "read_memory", "k", "../private")
        lookup = Mock()
        with self.assertRaises(PermissionError):
            resolve_content(scope, lambda _: True, lookup)
        lookup.assert_not_called()

    def test_digest_mismatch(self):
        with self.assertRaises(PermissionError):
            resolve_content(self.scope, lambda _: True, lambda _: b"other")

    def test_oversize(self):
        with self.assertRaises(PermissionError):
            resolve_content(self.scope, lambda _: True,
                            lambda _: b"x" * (MAX_BYTES + 1))

    def test_revocation_before_release(self):
        with self.assertRaises(PermissionError):
            resolve_content(self.scope, Mock(side_effect=[True, False]),
                            lambda _: self.value)

    def test_scope_derived_from_broker_read(self):
        broker = object.__new__(Broker)
        parameter = {"actor": "synthetic-general", "session": "session",
                     "generation": 1, "action": "read_messages"}
        result = {"receipt": {"fixture": True}, "data": [
            {"message_id": "message", "payload": {"ref": self.ref}}]}
        authorize = Mock(return_value=True)
        lookup = Mock(return_value=self.value)
        with patch.object(Broker, "prepare", return_value=parameter), \
             patch.object(Broker, "_execute", return_value=result) as execute:
            output = read_content(broker, {}, authorize, lookup)
            execute.assert_called_once_with(parameter)
        lookup.assert_called_once_with(self.scope)
        self.assertEqual(output["resolved"][0][1], self.value)
        self.assertEqual(output["reference_receipt"], result["receipt"])

    def test_non_read_rejected_without_dispatch(self):
        broker = object.__new__(Broker)
        with patch.object(Broker, "prepare", return_value={"action": "send"}), \
             patch.object(Broker, "_execute") as execute:
            with self.assertRaises(PermissionError):
                read_content(broker, {}, Mock(), Mock())
            execute.assert_not_called()

    def test_fake_broker_denied(self):
        with self.assertRaises(PermissionError):
            read_content(object(), {}, Mock(), Mock())


if __name__ == "__main__":
    unittest.main()
