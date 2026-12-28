"""Disposable evidence only. No native store, broker effects or network."""
import copy
from contextlib import ExitStack
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core import p2_d3_prior35 as entry
from core import p2_retention_journal35 as d2, p2_retention_carry_journal35 as carry
from core.ring9_runtime import ROLES, digest
from core.p2_coordinator35 import stable_snapshot


class PriorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Reuse in-memory D2 journal helpers. Supply both legacy allowlists.
        import test_d2_carry_journal35 as fixture
        from test_p2_delivery35 import observed
        from core.p2_retention_rows35 import legacy_pin

        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        t = fixture.TestCarry()
        stack.callback(t.doCleanups)
        t.setUp()
        extra = [['old.c', 1, {'ref': 'opaque-third'}], ['old.d', 1, {'ref': 'opaque-fourth'}]]
        t.opaque['micelio'] = frozenset(map(legacy_pin, extra))
        t.challenge = carry.possession_challenge(t.c, t.after, t.f.read_result, t.opaque, 'b'*64)
        t.proof = {'challenge': t.challenge, 'signature': t.key.sign(carry.canonical(t.challenge)).hex()}

        def observe(c, role, q, data, now, serial):
            if role == 'micelio' and q['action'] == 'read_memory':
                data = data + extra
            return observed(c, role, q, data, now, serial)

        with patch.object(fixture, 'observed', observe):
            t.test_two_carried_and_34_new_composite()
        cls.data = d2.audit(t.store.conn)
        cls.f = t
        cls.state = stable_snapshot(t.after)
        pins = dict(D2_CHAIN=cls.data[3], D2_RECEIPTS=entry.journal.unpack(cls.data[7])['receipt_set_digest'],
                    D2_CARRIED=cls.data[0]['carry']['admission']['pending_receipt_set_sha256'],
                    CURRENT_PIN=digest(cls.state),
                    CURRENT_RECEIPTS=digest(sorted(cls.state['receipts'], key=lambda r: r['receipt_id'])))
        stack.enter_context(patch.multiple(entry.anchor, **pins))

    def check(self, **overrides):
        origin = SimpleNamespace(d2_audit=overrides.pop('stopped', self.f.f.orig),
                                 file_digest=self.f.f.file_digest, identity_digest=self.f.f.id_digest)
        args = dict(cycle=self.f.c, origin=origin, data=self.data, opaque=self.f.opaque,
                    identity=['fixture'], current=self.state, spaces=tuple(map(digest, ROLES)))
        args.update(overrides)
        return entry._verify(**args)

    def test_no_reexecution_or_prior_answers_released(self):
        result = self.check()
        self.assertEqual(set(result.ring.actors), set(ROLES))
        self.assertEqual((len(result.old_assessments), len(result.old_sessions)), (27, 45))
        self.assertFalse(hasattr(result, 'source'))
        self.assertFalse(hasattr(result, 'answers'))

    def test_equal_counts_wrong_content(self):
        for table in ('receipts', 'memories', 'acks', 'messages', 'sessions'):
            state = copy.deepcopy(self.state)
            state[table][0]['changed'] = True
            with self.subTest(table=table), self.assertRaises(PermissionError):
                self.check(current=state)

    def test_missing_or_altered_boundary(self):
        for i, value in ((2, 'ACTIVE'), (3, 'c'*64), (4, {}), (5, self.data[5][1:]),
                         (6, True), (7, b'{}')):
            b = list(self.data)
            b[i] = value
            with self.subTest(i=i), self.assertRaises(PermissionError):
                self.check(data=b)
        with self.assertRaises(PermissionError):
            self.check(identity=['other'])
        altered = copy.deepcopy(self.f.f.orig)
        altered[5][1][0]['parameter']['nonce'] = '9'*48
        with self.assertRaises(PermissionError):
            self.check(stopped=altered)

    def test_external_file_identity_and_legacy_pins(self):
        entry.check_pins(entry.FILE, entry.IDENTITY)
        for pins in ((entry.FILE, '0'*64), ('0'*64, entry.IDENTITY)):
            with self.assertRaises(PermissionError):
                entry.check_pins(*pins)
        wrong = dict(self.f.opaque, micelio=self.f.opaque['general'])
        with self.assertRaises(PermissionError):
            self.check(opaque=wrong)

    def test_missing_lease_or_broker_refused(self):
        with self.assertRaisesRegex(PermissionError, 'D3_PRIOR_STOP'):
            entry.read_prior(None, None, lease=lambda: False)
