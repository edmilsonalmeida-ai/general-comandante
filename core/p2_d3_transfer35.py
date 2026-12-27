"""GENERAL #35 D3 host-only candidate. No model, network or broker invocation.

The trusted host must supply a verified prior, roster, fenced private journal
and independent observations of the isolated processes. This contract does
not grant a session, sign a response, or attest to the trustworthiness of
callbacks. Only the per-slot prompt may be sent to a model. Never export the
journal, captures, process identifiers, reviewer map, commitments or keys.
"""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from secrets import SystemRandom, token_hex
from threading import Lock
from types import MappingProxyType
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from core import p2_d3_prior35 as entry, p2_d3_rubric35 as rubric, p2_delivery35 as delivery
from core.colony_postgres_broker import canonical
from core.p2_coordinator35 import stable_snapshot
from core.p2_retention_rows35 import validate_rows
from core.p2_retention_actor35 import check_result
from core.ring9_runtime import ROLES, HASH, digest, require

DOMAIN = 'general35-d3-transfer-v1'
COUNT = len(ROLES)


def _hash(s):
    return type(s) is str and HASH.fullmatch(s) is not None and s != '0'*64


@dataclass(frozen=True)
class Runtime:
    engine: str
    model: str
    parameters: str

    def __post_init__(self):
        pins = (self.engine, self.model, self.parameters)
        require(all(_hash(x) for x in pins) and len(set(pins)) == 3)


@dataclass(frozen=True, repr=False)
class Capture:
    """From the independent host monitor, not from the signer or a chat."""
    instance: str
    input_sha256: str
    runtime: Runtime
    stdout: bytes
    exit_code: int
    isolated: bool
    provider_calls: int


@dataclass(frozen=True, repr=False)
class Phase:
    ring: object
    sessions: object


def _binding(meta, runtime, instance, output):
    return canonical({'domain': DOMAIN, 'task': meta, 'runtime': vars(runtime),
                      'instance': instance, 'output_sha256': sha256(output).hexdigest()})


def _keys(cards, salt):
    return digest([DOMAIN, salt, [[sha256(c.public).hexdigest(),
                                   sha256(c.key).hexdigest()] for c in cards]])


def _time(value):
    require(type(value) is datetime and value.utcoffset() is not None)
    return value.astimezone(timezone.utc)


class Collection:
    """One sealed batch. Fail closed on uncertain admission. No retry method.

    journal.append must durably compare-and-append the exact bytes under the
    lease and enforce uniqueness across restarts, including challenge nonces,
    sessions and process instances. journal.read must independently reopen the
    private record. There is deliberately no default or live adapter here.
    """
    def __init__(self, prior, public, runtime, journal, *, lease, clock, readback):
        require(type(prior) is entry.Prior and prior.snapshot == entry.SNAPSHOT
                and prior.chain == entry.CHAIN and len(prior.old_sessions) == 45
                and len(prior.old_assessments) == 27 and len(prior.legacy) == COUNT)
        require(len(prior.spaces) == len(set(prior.spaces)) == COUNT
                and all(_hash(x) for x in prior.spaces) and callable(readback))
        self._reader = readback
        self._receipts = []
        require(type(runtime) is Runtime and set(public) == set(prior.ring.actors.values())
                and len(set(public.values())) == COUNT and all(_hash(x) for x in public.values()))
        self.prior = prior
        self._public = MappingProxyType(dict(public))
        self._runtime = runtime
        self._journal, self._lease, self._clock = journal, lease, clock
        self._lock = Lock()
        self._stop = False
        self._batch = token_hex(32)
        self._salt = token_hex(32)
        self._cards = rubric.paired_cards()
        self._commit = _keys(self._cards, self._salt)
        self._phases = tuple(Phase(prior.ring, MappingProxyType(
            {r: str(uuid4()) for r in ROLES})) for _ in range(2))
        sessions = [s for phase in self._phases for s in phase.sessions.values()]
        self._nonces = tuple(token_hex(32) for _ in sessions)
        require(len(set(sessions)) == len(set(self._nonces)) == 2*COUNT
                and not prior.old_sessions.intersection(sessions))
        self._seen = set()
        self._evidence = []
        self._log = []
        self._last = prior.last_close
        self._sealed = False
        self._guard()
        require(digest(stable_snapshot(self._reader())) == prior.snapshot)
        self._record('commit', {'domain': DOMAIN, 'snapshot': prior.snapshot,
                                'chain': prior.chain, 'roster': digest(dict(self._public)),
                                'runtime': vars(runtime), 'commitment': self._commit,
                                'sessions': sessions, 'nonces': self._nonces})

    def _guard(self):
        require(not self._stop and self._lease() is True)

    def _record(self, kind, value):
        self._guard()
        n = len(self._log)
        previous = self._log[-1] if n else self.prior.snapshot
        raw = canonical([self._batch, n, previous, kind, value])
        require(self._journal.append(self._batch, n, previous, raw) is True)
        self._guard()
        require(self._journal.read(self._batch, n) == raw)
        self._log.append(sha256(raw).hexdigest())

    def _check_archive(self):
        self._guard()
        require(_keys(self._cards, self._salt) == self._commit)
        require(self._log)
        for i, pin in enumerate(self._log):
            raw = self._journal.read(self._batch, i)
            require(type(raw) is bytes and sha256(raw).hexdigest() == pin)
            if i == 0:
                root = json.loads(raw)
                require(root[:4] == [self._batch, 0, self.prior.snapshot, 'commit']
                        and root[4]['commitment'] == self._commit
                        and root[4]['runtime'] == vars(self._runtime)
                        and root[4]['roster'] == digest(dict(self._public))
                        and root[4]['nonces'] == list(self._nonces)
                        and root[4]['sessions'] == [s for phase in self._phases
                                                  for s in phase.sessions.values()])
        self._guard()

    def _mark(self, *ids):
        require(len(set(ids)) == len(ids) and self._seen.isdisjoint(ids)
                and self.prior.old_assessments.isdisjoint(ids))
        self._seen.update(ids)

    def _receipt(self, phase, role, op, record):
        q, result = record
        delivery._scope(phase, role, q, op, {})
        require(q['space'] == self.prior.spaces[ROLES.index(role)])
        # Use the D2 receipt contract. D1 only permits message reads.
        signed_body = {'frame': {k: q[k] for k in delivery.FRAME_KEYS}}
        data, stamp = check_result(signed_body, phase.ring.member(role),
                                   phase.sessions[role], result)
        receipt = result['receipt']
        stamp = _time(stamp)
        require(self._last <= stamp <= _time(self._clock()) and
                q['issued'] <= int(stamp.timestamp()) < q['expires'])
        self._last = stamp
        self._mark(q['nonce'], q['request_sha256'], receipt['receipt_id'])
        if op == 'read_memory':
            validate_rows(data, self.prior.lesson_key, delivery.LESSON_REF,
                          self.prior.legacy[ROLES.index(role)])
        self._receipts.append(canonical(receipt))
        return receipt['receipt_id']

    def _reconcile(self):
        """Compare an independent PG readback, including unchanged historical state."""
        self._guard()
        require(len(self._receipts) == 5*COUNT)
        observed = stable_snapshot(self._reader())
        sessions = [{'session_id': phase.sessions[r], 'agent_id': phase.ring.member(r),
                     'closed': True} for phase in self._phases for r in ROLES]
        for table, added, field in (('sessions', sessions, 'session_id'),
                                    ('receipts', list(map(json.loads, self._receipts)), 'receipt_id')):
            expected = {x[field]: x for x in added}
            require(len(expected) == len(added))
            original = []
            for row in observed[table]:
                if row[field] in expected:
                    require(canonical(row) == canonical(expected.pop(row[field])))
                else:
                    original.append(row)
            require(not expected)
            observed[table] = original
        require(digest(observed) == self.prior.snapshot)
        self._guard()

    def _collect(self, host):
        n = len(self._evidence)
        require(n < 2*COUNT and not self._sealed)
        self._check_archive()
        role = ROLES[n % COUNT]
        phase = self._phases[n // COUNT]
        actor, session = phase.ring.member(role), phase.sessions[role]
        meta = {'batch': self._batch, 'ordinal': n, 'role': role, 'actor': actor,
                'session': session, 'nonce': self._nonces[n], 'commitment': self._commit,
                'card': sha256(self._cards[n].public).hexdigest()}
        cid = digest([DOMAIN, meta])
        self._mark(cid, meta['nonce'], session)
        self._record('reserve', meta)
        # Only trusted, prospectively admitted host channels supply receipts.
        # No actor-selected public key, session, question, evidence or runtime.
        meta['open'] = self._receipt(phase, role, 'open', host.open(role, session))
        prompt = {'tarefa': json.loads(self._cards[n].public)}
        if n >= COUNT:
            self._guard()
            evidence, source = host.own_read(role, session, self.prior.lesson_key)
            meta['read'] = self._receipt(phase, role, 'read_memory', evidence)
            require(type(source) is bytes and len(source) <= 4096 and
                    'sha256:' + sha256(source).hexdigest() == delivery.LESSON_REF)
            # No prior responses, evidence links, identifiers or answer key.
            lesson = json.loads(source)
            prompt['licao'] = {k: lesson[k] for k in ('year', 'table', 'variable', 'unit', 'scope')}
        raw = canonical(prompt)
        issued = _time(self._clock())
        require(issued >= self._last)
        meta.update(challenge=cid, issued_at=issued.isoformat(), input_sha256=sha256(raw).hexdigest())
        self._record('issued', meta)
        # The engine sees only raw. The host observes its stdout before the
        # independent signed evidence is read. Signing a supplied answer is not an API.
        observed = host.capture(canonical(meta), raw)
        self._guard()
        require(type(observed) is Capture and observed.isolated is True
                and type(observed.exit_code) is int and observed.exit_code == 0
                and type(observed.provider_calls) is int and observed.provider_calls == 0
                and type(observed.runtime) is Runtime and observed.runtime == self._runtime
                and _hash(observed.instance) and observed.input_sha256 == meta['input_sha256']
                and type(observed.stdout) is bytes and 0 < len(observed.stdout) <= 4096)
        self._mark(observed.instance)
        message = _binding(meta, self._runtime, observed.instance, observed.stdout)
        self._record('captured', {'body': message.hex(), 'stdout': observed.stdout.hex()})
        signature = host.signature(cid)
        require(type(signature) is bytes and len(signature) == 64)
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(self._public[actor])).verify(signature, message)
        self._guard()
        self._last = _time(self._clock())
        require(issued <= self._last <= issued + timedelta(minutes=15))
        closed = self._receipt(phase, role, 'close', host.close(role, session))
        self._record('closed', {'challenge': cid, 'signature': signature.hex(), 'close': closed})
        self._evidence.append((cid, observed.stdout))
        if len(self._evidence) == 2*COUNT:
            self._check_archive()
            self._reconcile()
            # Only the protected audit store receives the opening, after
            # reconciliation and the last signature. Never include it in review.
            self._record('sealed', self._opening())
            self._sealed = True

    def _opening(self):
        return {'evidence': [[k, sha256(v).hexdigest()] for k, v in self._evidence],
                'salt': self._salt, 'cards': [[c.public.hex(), c.key.hex()] for c in self._cards],
                'receipts': [json.loads(x) for x in self._receipts]}

    def collect_next(self, host):
        with self._lock:
            try:
                self._collect(host)
            except BaseException:
                self._stop = True
                raise PermissionError('D3_STOP_RECONCILE_ONLY') from None

    def _complete(self):
        require(self._sealed and len(self._evidence) == 2*COUNT)
        self._check_archive()
        raw = self._journal.read(self._batch, len(self._log)-1)
        require(type(raw) is bytes and sha256(raw).hexdigest() == self._log[-1]
                and raw == canonical([self._batch, len(self._log)-1, self._log[-2],
                                      'sealed', self._opening()]))
        self._guard()

    def blind_review(self):
        """No identities, session metadata, round, keys, lesson projection or scores."""
        with self._lock:
            self._complete()
            review = []
            for i, (cid, raw) in enumerate(self._evidence):
                blind = digest(['blind', self._salt, cid])
                question = self._cards[i].public
                review.append({'id': blind, 'seal': self._log[-1],
                               'question_sha256': sha256(question).hexdigest(),
                               'answer_sha256': sha256(raw).hexdigest(),
                               'question': json.loads(question), 'answer': rubric.parse(raw)})
            SystemRandom().shuffle(review)
            return review

    def compare(self, reviewed):
        """Private analysis after external blind review. Never an attestation.

        A trusted independent review adapter must authenticate both raters,
        check conflicts (including self-review) and the exact sealed record.
        Each of two raters judges the concept and the arithmetic rationale
        separately. Disagreement stops scoring, including partial credit.
        """
        with self._lock:
            self._complete()
            verdicts = {}
            order = list(range(2*COUNT))
            SystemRandom().shuffle(order)
            for i in order:
                cid, raw = self._evidence[i]
                votes = reviewed(digest(['blind', self._salt, cid]), self._log[-1],
                                 sha256(raw).hexdigest(), sha256(self._cards[i].public).hexdigest())
                require(type(votes) is tuple and len(votes) == 2 and
                        all(type(v) is tuple and len(v) == 2 and
                            all(type(x) is bool for x in v) for v in votes)
                        and votes[0] == votes[1])
                verdicts[i] = votes[0]
            scores = []
            for i, (_, raw) in enumerate(self._evidence):
                check = rubric._score(self._cards[i], raw)
                concept, calculation = verdicts[i]
                scores.append((*check[:4], concept, check[4] and calculation))
            self._complete()
            by_role = {r: rubric.comparison(scores[i], scores[i+COUNT]) for i, r in enumerate(ROLES)}
            return {'originator': by_role.pop('micelio'), 'recipients': dict(Counter(by_role.values())),
                    'status': 'D3_PAIRED_ANALYSIS_ONLY', 'independent_review_proven': False,
                    'semantic_learning_proven': False, 'plugins_proven': False,
                    'operational_go': False, 'global_homologation': False}
