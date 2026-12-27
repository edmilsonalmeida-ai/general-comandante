"""Offline protocol tests with disposable keys and in-memory test doubles."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from core import p2_d3_transfer35 as d3, p2_d3_prior35 as entry, p2_delivery35 as d1
from core.colony_postgres_broker import canonical
from core.ring9_runtime import ROLES, digest
from test_p2_delivery35 import cycle, param, observed, baseline_fixture

NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)
VOTES = ((True, True), (True, True))
ENGINE = d3.Runtime(digest('test-engine'), digest('test-model'), digest('test-parameters'))


class MemoryLog:
    def __init__(self):
        self.records = []
        self.refuse = None

    def append(self, batch, n, previous, raw):
        if n != len(self.records) or self.refuse == json.loads(raw)[3]:
            return False
        if n and previous != sha256(self.records[-1]).hexdigest():
            return False
        self.records.append(raw)
        return True

    def read(self, batch, n):
        return self.records[n]


class Fixture:
    """No process, authority or real actor. Only input for contract checks."""
    def __init__(self):
        c = cycle()
        self.ring = c.ring
        self.pg = baseline_fixture(c)
        self.pg['sessions'] = [{'session_id': str(UUID(int=i+1)), 'closed': True}
                               for i in range(45)]
        self.pg['receipts'] = [{'receipt_id': str(UUID(int=i+2000))} for i in range(267)]
        self.snapshot = digest(d3.stable_snapshot(self.pg))
        self.keys = {a: Ed25519PrivateKey.generate() for a in self.ring.actors.values()}
        self.public = {a: k.public_key().public_bytes_raw().hex() for a, k in self.keys.items()}
        self.prior = entry.Prior(
            self.ring, frozenset(str(UUID(int=i+1)) for i in range(45)),
            frozenset(digest(i) for i in range(27)), 'p2.lesson.'+digest('unit-test'),
            (frozenset(),)*9, NOW-timedelta(hours=1), self.snapshot, entry.CHAIN,
            tuple(map(digest, ROLES)))
        self.log = MemoryLog()
        self.now = NOW
        self.lease = True
        self.calls = []
        self.inputs = []
        self.fail = ''
        self.create()

    def create(self):
        with patch.object(entry, 'SNAPSHOT', self.snapshot):
            self.batch = d3.Collection(self.prior, self.public, ENGINE, self.log,
                                       lease=lambda: self.lease, clock=lambda: self.now,
                                       readback=lambda: self.pg)

    def event(self, role, sid, action, data):
        self.calls.append(action)
        n = len(self.calls)
        c = SimpleNamespace(ring=self.ring, sessions={role: sid})
        q = param(c, role, action, {}, self.now, 1 if self.fail == 'nonce' else n)
        q['space'] = digest(role) if self.fail != 'wrong_space' else 'a'*64
        result = observed(c, role, q, data, self.now, n+500)
        self.pg['receipts'].append(result['receipt'])
        if action == 'open':
            self.pg['sessions'].append({'session_id': sid, 'agent_id': self.ring.member(role),
                                        'closed': False})
        if action == 'close':
            self.pg['sessions'][-1]['closed'] = True
        if self.fail == 'receipt':
            result['receipt']['agent_id'] = 'unknown'
        return q, result

    def open(self, role, sid):
        return self.event(role, sid, 'open', sid)

    def close(self, role, sid):
        return self.event(role, sid, 'close', sid)

    def own_read(self, role, sid, key):
        rows = [[key, 1, {'ref': d1.LESSON_REF}]]
        if self.fail == 'wrong_ref':
            rows[0][2]['ref'] = 'sha256:'+'c'*64
        if self.fail == 'unknown_legacy':
            rows.append(['old', 1, {'ref': 'outside'}])
        if self.fail == 'wrong_scope':
            role = 'micelio'
        return self.event(role, sid, 'read_memory', rows), (
            b'wrong' if self.fail == 'source' else d1.lesson_bytes())

    def capture(self, descriptor, raw):
        assert json.loads(self.log.records[-1])[3] == 'issued'
        meta = json.loads(descriptor)
        self.inputs.append(json.loads(raw))
        n = meta['ordinal']
        # Fixture-only labels for exercising the score path, not inference.
        key = json.loads(self.batch._cards[n].key)
        codes = key['codes']
        if n == 0:
            codes = ['periodo']*4
        out = canonical(dict(decisoes=codes, minimo=key['minimo'] + int(n == 1),
                             deficit=key['deficit'], justificativa='Amostra textual apenas para testes isolados.'))
        if self.fail == 'old_formula':
            out = b'{"difference_people":1}'
        obs = d3.Capture(digest(['fixture', n]), sha256(raw).hexdigest(), ENGINE, out, 0, True, 0)
        if self.fail == 'lease':
            self.lease = False
        if self.fail == 'expired':
            self.now += timedelta(minutes=16)
        if self.fail == 'swap':
            signer = self.keys[self.ring.member('micelio')]
        else:
            signer = self.keys[meta['actor']]
        self.sig = signer.sign(d3._binding(meta, ENGINE, obs.instance, out))
        faults = {
            'tamper': dict(stdout=out+b' '), 'instance': dict(instance=digest(['fixture', 0])),
            'input': dict(input_sha256=digest('foreign')), 'exit': dict(exit_code=1),
            'model': dict(runtime=replace(ENGINE, model=digest('different'))),
            'engine': dict(runtime=replace(ENGINE, engine=digest('different'))),
            'parameters': dict(runtime=replace(ENGINE, parameters=digest('different'))),
            'provider': dict(provider_calls=1), 'no_isolation': dict(isolated=False),
            'missing': dict(stdout=b'')}
        if self.fail == 'absent':
            return None
        return replace(obs, **faults.get(self.fail, {}))

    def signature(self, cid):
        assert json.loads(self.log.records[-1])[3] == 'captured'
        return self.sig

    def collect(self, n):
        for _ in range(n):
            self.batch.collect_next(self)


class CollectionTests(unittest.TestCase):
    def test_nine_before_access_and_all_eighteen_before_grading(self):
        f = Fixture()
        with patch.object(d3.rubric, '_score', side_effect=AssertionError):
            f.collect(9)
            self.assertEqual(f.calls, ['open', 'close']*9)
            self.assertTrue(all(set(x) == {'tarefa'} for x in f.inputs))
            f.collect(8)
            with self.assertRaises(PermissionError):
                f.batch.compare(lambda *args: VOTES)
            with self.assertRaises(PermissionError):
                f.batch.blind_review()
            f.collect(1)
        self.assertEqual(f.calls[18:], ['open', 'read_memory', 'close']*9)
        self.assertTrue(all(set(x) == {'tarefa', 'licao'} for x in f.inputs[9:]))
        self.assertTrue(all('scope' not in str(x) for x in f.inputs[:9]))
        self.assertEqual({x[1] for x in map(json.loads, f.log.records)}, set(range(74)))
        self.assertEqual(json.loads(f.log.records[0])[3], 'commit')
        self.assertEqual(json.loads(f.log.records[-1])[3], 'sealed')
        review = f.batch.blind_review()
        self.assertEqual(len({v['id'] for v in review}), 18)
        for v in review:
            self.assertFalse({'role', 'session', 'nonce', 'phase', 'codes', 'score'}.intersection(v))
            self.assertNotIn('licao', v['question'])
        self.assertNotIn(f.batch._salt, str(f.inputs))
        self.assertNotIn(f.batch._salt, str(review))
        self.assertNotIn(f.batch._salt.encode(), b''.join(f.log.records[:-1]))
        opening = json.loads(f.log.records[-1])[-1]
        self.assertEqual(len(opening['receipts']), 45)
        cards = tuple(d3.rubric.Card(bytes.fromhex(q), bytes.fromhex(a)) for q, a in opening['cards'])
        self.assertEqual(d3._keys(cards, opening['salt']), json.loads(f.log.records[0])[-1]['commitment'])
        pending = {(v['id'], v['seal'], v['answer_sha256'], v['question_sha256']) for v in review}
        def verdict(*binding):
            pending.remove(binding)
            return VOTES
        result = f.batch.compare(verdict)
        self.assertFalse(pending)
        self.assertEqual(result['originator'], 'ARITHMETIC_ONLY')
        self.assertEqual(result['recipients'], {'ASSISTED_GAIN_REQUIRES_BLIND_CHECK': 1,
                                                'PRIOR_PERFORMANCE': 7})
        for label in ('semantic_learning_proven', 'global_homologation', 'operational_go',
                      'plugins_proven', 'independent_review_proven'):
            self.assertIs(result[label], False)

    def test_signature_origin_and_runtime_negatives(self):
        for fault in ('tamper', 'swap', 'input', 'engine', 'model', 'parameters', 'missing',
                      'absent', 'provider', 'exit', 'no_isolation', 'expired', 'lease', 'receipt',
                      'nonce', 'wrong_space'):
            f = Fixture()
            f.fail = fault
            with self.subTest(fault=fault), self.assertRaisesRegex(PermissionError, 'D3_STOP'):
                f.collect(1)
            history = list(f.calls)
            f.fail, f.lease = '', True
            with self.assertRaises(PermissionError):
                f.collect(1)
            self.assertEqual(f.calls, history)

    def test_source_or_scope_must_match_own_memory(self):
        for fault in ('source', 'wrong_ref', 'wrong_scope', 'unknown_legacy'):
            f = Fixture()
            f.collect(9)
            f.fail = fault
            with self.subTest(fault=fault), self.assertRaises(PermissionError):
                f.collect(1)
            self.assertEqual(len(f.inputs), 9)

    def test_refused_reservation_never_starts_actor(self):
        f = Fixture()
        f.log.refuse = 'reserve'
        with self.assertRaises(PermissionError):
            f.collect(1)
        self.assertEqual(f.calls, [])

    def test_reject_lost_capture_without_close_or_replay(self):
        f = Fixture()
        f.log.refuse = 'captured'
        for _ in range(2):
            with self.assertRaises(PermissionError):
                f.collect(1)
        self.assertEqual(f.calls, ['open'])
        self.assertEqual(len(f.inputs), 1)

    def test_shared_public_key_and_session_reuse(self):
        f = Fixture()
        f.log = MemoryLog()
        with patch.object(d3, 'uuid4', return_value=UUID(int=1)), self.assertRaises(PermissionError):
            f.create()
        f.public = dict.fromkeys(f.public, next(iter(f.public.values())))
        with self.assertRaises(PermissionError):
            f.create()
        self.assertEqual(f.log.records, [])

    def test_no_reuse_of_nonce_or_instance(self):
        f = Fixture()
        f.log = MemoryLog()
        with patch.object(d3, 'token_hex', return_value='a'*64), self.assertRaises(PermissionError):
            f.create()
        f = Fixture()
        f.collect(1)
        f.fail = 'instance'
        with self.assertRaises(PermissionError):
            f.collect(1)

    def test_failed_seal_or_old_formula_cannot_reach_review(self):
        for fault in ('seal', 'old_formula'):
            f = Fixture()
            f.fail = fault
            if fault == 'seal':
                f.log.refuse = 'sealed'
                with self.assertRaises(PermissionError):
                    f.collect(18)
            else:
                f.collect(18)
            with self.assertRaises(PermissionError):
                f.batch.blind_review()

    def test_disputed_missing_or_altered_reviews(self):
        f = Fixture()
        f.collect(18)
        for vote in ((True, False), (1, 1), (None, None), (True,), None,
                     ((True, True), (True, False)), ((1, True), (1, True))):
            with self.subTest(vote=vote), self.assertRaises(PermissionError):
                f.batch.compare(lambda *args: vote)
        f.log.records[3] += b' '
        with self.assertRaises(PermissionError):
            f.batch.blind_review()

    def test_independent_readback_refuses_partial_or_unexpected_state(self):
        for change in ('missing', 'history', 'open', 'extra', 'changed'):
            f = Fixture()
            f.collect(17)
            if change == 'missing':
                f.pg['receipts'].pop()
            if change == 'history':
                f.pg['memories'].pop()
            if change == 'open':
                f.pg['sessions'][-1]['closed'] = False
            if change == 'extra':
                f.pg['sessions'].append(f.pg['sessions'][0].copy())
            if change == 'changed':
                f.pg['receipts'][-1]['subject'] = 'changed'
            with self.subTest(change=change), self.assertRaises(PermissionError):
                f.collect(1)
            with self.assertRaises(PermissionError):
                f.batch.blind_review()

    def test_commitment_and_rubric_cannot_be_replaced_together(self):
        f = Fixture()
        f.collect(18)
        f.batch._cards = d3.rubric.paired_cards()
        f.batch._commit = d3._keys(f.batch._cards, f.batch._salt)
        with self.assertRaises(PermissionError):
            f.batch.blind_review()

    def test_bad_math_reasoning_does_not_count_as_conceptual_loss(self):
        f = Fixture()
        f.collect(18)
        received = f.batch.compare(lambda *args: ((True, False),)*2)
        self.assertEqual(received['recipients'], {'CALCULATION_INCOMPLETE': 8})
        self.assertEqual(received['originator'], 'CALCULATION_INCOMPLETE')

    def test_tampered_key_or_evidence(self):
        for item in ('key', 'answer'):
            f = Fixture()
            f.collect(18)
            if item == 'key':
                f.batch._salt = 'b'*64
            else:
                f.batch._evidence[0] = f.batch._evidence[1]
            with self.assertRaises(PermissionError):
                f.batch.compare(lambda *args: VOTES)
