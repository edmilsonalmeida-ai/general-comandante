import unittest
from types import SimpleNamespace
from uuid import uuid4
from core.colony_postgres_broker import Broker, Binding

class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.registry = SimpleNamespace(digest="fixture", get=lambda _: SimpleNamespace(status="BOUND", runtime_binding="fixture"))
        self.binding = Binding("a","general35_a","fixture")
    def connect(self):
        self.fail("Denied request must not connect")
    def test_unverified(self):
        b = Broker(self.connect, lambda *a, **kw: False, self.registry, {"a":self.binding})
        with self.assertRaises(PermissionError):
            b.read_memory("fixture","a",uuid4())
    def test_unknown(self):
        b = Broker(self.connect, lambda *a, **kw: True, self.registry, {"a":self.binding})
        with self.assertRaises(PermissionError):
            b.read_messages("fixture","b",uuid4())
    def test_role_injection(self):
        with self.assertRaises(ValueError):
            Broker(self.connect, None, self.registry, {"a":Binding("a",'general35_a";RESET ROLE',"fixture")})
    def test_shared_role(self):
        with self.assertRaises(ValueError):
            Broker(self.connect, None, self.registry, {"a":self.binding,"b":Binding("b","general35_a","other")})
    def test_runtime_mismatch(self):
        b = Broker(self.connect, lambda *a, **kw: True, self.registry, {"a":Binding("a","general35_a","other")})
        with self.assertRaises(PermissionError):
            b.read_memory("fixture","a",uuid4())
