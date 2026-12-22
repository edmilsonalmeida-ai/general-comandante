import hashlib
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from time import time
from unittest.mock import patch

from general_executor.lab_dispatch_authority import Denied, Intent, LabAuthority, PAID, QUOTA


class AuthorityTest(unittest.TestCase):
    def setUp(self):
        self.payload = b"GENERAL synthetic fixture"
        self.a = LabAuthority(settled_micro_usd=957, legacy_held_micro_usd=0,
                              quota_turns=1, fixture_tariff="lab-fixture")
        self.addCleanup(self.a.close)

    def intent(self, key="one", mode=PAID, maximum=2000):
        return Intent(key, "runner-a", mode, hashlib.sha256(self.payload).hexdigest(),
                      maximum, "quota-only" if mode == QUOTA else "lab-fixture")

    def approve(self, intent):
        self.a.approve_fixture(intent, intent.digest(), int(time()) + 60)

    def reserve(self, intent):
        return self.a.reserve_before_transport_fixture(intent, "runner-a", self.payload)

    def test_denies_unapproved(self):
        with self.assertRaises(Denied):
            self.reserve(self.intent())

    def test_terms_checked(self):
        i = self.intent()
        self.approve(i)
        for bad in (replace(i, max_micro_usd=1000), replace(i, tariff_revision="old")):
            with self.assertRaises(Denied):
                self.reserve(bad)
        for principal, payload in (("runner-b", self.payload), ("runner-a", b"altered")):
            with self.assertRaises(Denied):
                self.a.reserve_before_transport_fixture(i, principal, payload)
        self.assertTrue(self.reserve(i))

    def test_expires_even_if_approved(self):
        i = self.intent()
        self.approve(i)
        with patch("general_executor.lab_dispatch_authority.time", return_value=time()+61):
            with self.assertRaises(Denied):
                self.reserve(i)

    def test_no_api_fallback_or_bool_amount(self):
        for i in (self.intent(mode="openai_api"), self.intent(maximum=True),
                  self.intent(mode=QUOTA, maximum=1), self.intent(maximum=0)):
            with self.assertRaises(Denied):
                i.digest()

    def test_shared_boundary_and_actual_settlement(self):
        over = self.intent("over", maximum=1_999_044)
        self.approve(over)
        with self.assertRaises(Denied):
            self.reserve(over)
        edge = self.intent("edge", maximum=1_999_043)
        self.approve(edge)
        token = self.reserve(edge)
        with self.assertRaises(Denied):
            self.a.settle_fixture("edge", "runner-other", token, 88, "receipt")
        with self.assertRaises(Denied):
            self.a.settle_fixture("edge", "runner-a", token, 1_999_044, "receipt")
        self.a.settle_fixture("edge", "runner-a", token, 88, "receipt")
        with self.assertRaises(Denied):
            self.a.settle_fixture("edge", "runner-a", token, 88, "receipt")
        second = self.intent("after", maximum=1_998_955)
        self.approve(second)
        self.assertTrue(self.reserve(second))

    def test_unknown_paid_preserved_quota_separate(self):
        original, later = self.intent(), self.intent("two")
        for i in (original, later):
            self.approve(i)
        self.reserve(original)
        for i in (original, later):
            with self.assertRaises(Denied):
                self.reserve(i)
        first_q, second_q = (self.intent(x, QUOTA, 0) for x in ("q1", "q2"))
        for i in (first_q, second_q):
            self.approve(i)
        with self.assertRaises(Denied):
            self.a.settle_fixture("q1", "runner-a", self.reserve(first_q), 1, "session")
        with self.assertRaises(Denied):
            self.reserve(second_q)

    def test_legacy_hold_blocks_paid(self):
        other = LabAuthority(settled_micro_usd=957, legacy_held_micro_usd=1,
                             quota_turns=1, fixture_tariff="lab-fixture")
        self.addCleanup(other.close)
        i = self.intent()
        other.approve_fixture(i, i.digest(), int(time()) + 60)
        with self.assertRaises(Denied):
            other.reserve_before_transport_fixture(i, "runner-a", self.payload)

    def test_receipt_replay_keeps_hold(self):
        x, y, z = (self.intent(k) for k in ("x", "y", "z"))
        for i in x, y, z:
            self.approve(i)
        self.a.settle_fixture("x", "runner-a", self.reserve(x), 10, "same-receipt")
        token = self.reserve(y)
        with self.assertRaises(Denied):
            self.a.settle_fixture("y", "runner-a", token, 10, "same-receipt")
        with self.assertRaises(Denied):
            self.reserve(z)

    def test_approval_replay_never_extends_validity(self):
        i = self.intent()
        self.approve(i)
        with self.assertRaises(Denied):
            self.approve(i)

    def test_two_claimants_cannot_get_both_permits(self):
        one, two = (self.intent(i, maximum=1_100_000) for i in ("one", "two"))
        for i in one, two:
            self.approve(i)
        barrier = Barrier(2)
        def run(i):
            barrier.wait(timeout=2)
            try:
                return bool(self.reserve(i))
            except Denied:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(1, sum(pool.map(run, (one, two))))


if __name__ == "__main__":
    unittest.main()
