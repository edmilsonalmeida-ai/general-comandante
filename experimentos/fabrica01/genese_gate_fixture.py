"""FÁBRICA-01: isolated decision-contract fixture, not an authorization service.
No network, credentials, execution, installation, or runtime registration.
All inputs below are synthetic; production requires independently verified policy.
"""
from dataclasses import dataclass
from enum import Enum
from itertools import product
import unittest


class Catalog(Enum):
    READY = 'ready'
    MISSING = 'missing'
    INCOMPATIBLE = 'incompatible'
    UNAVAILABLE = 'unavailable'
    UNKNOWN = 'unknown'


class Grant(Enum):
    ALLOW = 'allow'
    DENY = 'deny'
    EXPIRED = 'expired'
    UNKNOWN = 'unknown'


class Environment(Enum):
    LAB = 'lab'
    PRODUCTION = 'production'
    UNKNOWN = 'unknown'


class Data(Enum):
    SYNTHETIC = 'synthetic'
    PRIVATE = 'private'


class Decision(Enum):
    HOLD = 'hold'
    REUSE_PROPOSAL = 'reuse_proposal'
    CREATE_CANDIDATE_PROPOSAL = 'create_candidate_proposal'
    ADAPT_CANDIDATE_PROPOSAL = 'adapt_candidate_proposal'
    REVIEW_CATALOG = 'review_catalog'
    RETRY_REVIEW = 'retry_review'


@dataclass(frozen=True)
class Request:
    catalog: Catalog
    grant: Grant
    environment: Environment
    data: Data
    creation_grant: Grant = Grant.DENY
    budget_ok: bool = False


def classify(r: Request) -> Decision:
    if type(r) is not Request:
        return Decision.HOLD
    expected = ((r.catalog, Catalog), (r.grant, Grant),
                (r.environment, Environment), (r.data, Data),
                (r.creation_grant, Grant), (r.budget_ok, bool))
    if any(type(value) is not kind for value, kind in expected):
        return Decision.HOLD
    if (r.environment is not Environment.LAB or r.data is not Data.SYNTHETIC
            or r.grant is not Grant.ALLOW or not r.budget_ok):
        return Decision.HOLD
    if r.catalog is Catalog.READY:
        return Decision.REUSE_PROPOSAL
    if r.catalog is Catalog.UNKNOWN:
        return Decision.REVIEW_CATALOG
    if r.catalog is Catalog.UNAVAILABLE:
        return Decision.RETRY_REVIEW
    if r.creation_grant is not Grant.ALLOW:
        return Decision.HOLD
    return {Catalog.MISSING: Decision.CREATE_CANDIDATE_PROPOSAL,
            Catalog.INCOMPATIBLE: Decision.ADAPT_CANDIDATE_PROPOSAL}.get(
                r.catalog, Decision.HOLD)


class ContractTest(unittest.TestCase):
    def test_matrix_120(self):
        # Positive rows explicitly enumerated, remaining rows must HOLD.
        positive = {
            Catalog.READY: Decision.REUSE_PROPOSAL,
            Catalog.MISSING: Decision.CREATE_CANDIDATE_PROPOSAL,
            Catalog.INCOMPATIBLE: Decision.ADAPT_CANDIDATE_PROPOSAL,
            Catalog.UNAVAILABLE: Decision.RETRY_REVIEW,
            Catalog.UNKNOWN: Decision.REVIEW_CATALOG,
        }
        count = 0
        for c, g, e, d in product(Catalog, Grant, Environment, Data):
            with self.subTest(catalog=c, grant=g, environment=e, data=d):
                key = (g, e, d)
                expected = positive[c] if key == (
                    Grant.ALLOW, Environment.LAB, Data.SYNTHETIC) else Decision.HOLD
                self.assertIs(classify(Request(c, g, e, d, Grant.ALLOW, True)), expected)
                count += 1
        self.assertEqual(count, 120)

    def test_creation_scope_6(self):
        for c, g in product((Catalog.MISSING, Catalog.INCOMPATIBLE),
                            (Grant.DENY, Grant.EXPIRED, Grant.UNKNOWN)):
            with self.subTest(c=c, g=g):
                self.assertIs(classify(Request(c, Grant.ALLOW, Environment.LAB,
                                              Data.SYNTHETIC, g, True)), Decision.HOLD)

    def test_budget_5(self):
        for c in Catalog:
            with self.subTest(c=c):
                self.assertIs(classify(Request(c, Grant.ALLOW, Environment.LAB,
                                              Data.SYNTHETIC, Grant.ALLOW, False)), Decision.HOLD)

    def test_invalid_8(self):
        good = [Catalog.MISSING, Grant.ALLOW, Environment.LAB, Data.SYNTHETIC,
                Grant.ALLOW, True]
        for i, bad in enumerate(('missing', 'allow', 'lab', 'synthetic', 'allow', 1)):
            with self.subTest(index=i):
                args = good.copy()
                args[i] = bad
                self.assertIs(classify(Request(*args)), Decision.HOLD)
        self.assertIs(classify(None), Decision.HOLD)
        self.assertIs(classify({'grant': 'allow'}), Decision.HOLD)

    def test_reuse_without_creation_scope(self):
        self.assertIs(classify(Request(Catalog.READY, Grant.ALLOW, Environment.LAB,
                                      Data.SYNTHETIC, Grant.DENY, True)),
                      Decision.REUSE_PROPOSAL)


if __name__ == '__main__':
    unittest.main(verbosity=2)
