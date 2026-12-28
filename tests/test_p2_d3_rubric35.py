"""Analytical controls for D3. These checks do not exercise any identities."""
from itertools import combinations, product
import json
import unittest

from core import p2_d3_rubric35 as rubric
from core.colony_postgres_broker import canonical
from core.p2_assessment35 import lesson
from core.p2_solver35 import solve


class RubricTests(unittest.TestCase):
    def test_matched_calculations_and_hidden_order(self):
        pop = lesson()['population']
        for _ in range(35):
            cards = rubric.paired_cards()
            self.assertEqual(len(set(c.public for c in cards)), 18)
            self.assertEqual(len({json.loads(c.key)['minimo'] for c in cards}), 18)
            caps = []
            for card in cards:
                p = json.loads(card.public)
                key = json.loads(card.key)
                self.assertEqual(len(set(p['afirmacoes'])), 4)
                self.assertIn(key['codes'].count('sustentada'), (1, 2, 3))
                self.assertEqual(sorted(key['order']), [0, 1, 2, 3])
                self.assertNotIn('scope', p['fonte'])
                self.assertNotIn('difference_people', str(p))
                k = p['pessoas_por_unidade_hipotetica']
                caps.append(k)
                self.assertLess((key['minimo']-1)*k, pop)
                self.assertLessEqual(pop, key['minimo']*k)
                self.assertEqual(key['deficit'], pop-(key['minimo']-1)*k)
                with self.assertRaises(ValueError):
                    solve(p, lesson())
            self.assertEqual(len(set(caps)), 18)
            keys = [json.loads(c.key) for c in cards]
            self.assertEqual(sorted(k['codes'].count('sustentada') for k in keys[:9]), [1]*3+[2]*3+[3]*3)
            for first, last in zip(keys[:9], keys[9:]):
                self.assertEqual(dict(zip(first['order'], first['codes'])),
                                 dict(zip(last['order'], last['codes'])))
            for a, b in zip(caps[:9], caps[9:]):
                self.assertEqual(rubric._profile(pop, a), rubric._profile(pop, b))
                for digits in (0, -1):
                    self.assertEqual(round(pop/a, digits) == -(-pop//a),
                                     round(pop/b, digits) == -(-pop//b))

    def test_counterexample_and_full_arithmetic_range(self):
        p = lesson()['population']
        self.assertNotEqual(rubric._profile(p, 209), rubric._profile(p, 211))
        self.assertEqual([round(p/k) == -(-p//k) for k in (209, 211)], [False, True])
        profiles = {}
        for k in range(200, 801):
            q, r = divmod(p, k)
            if not r or 2*r == k:
                with self.assertRaises(PermissionError):
                    rubric._profile(p, k)
                continue
            outcomes = tuple(n == -(-p//k) for n in (q, q+1, round(p/k), round(p/k, -1)))
            tag = rubric._profile(p, k)
            self.assertEqual(profiles.setdefault(tag, outcomes), outcomes)

    def test_regression_nearest_ten_across_all_admissible_pairs(self):
        pop = lesson()['population']
        table = []
        for k in range(200, 801):
            q, r = divmod(pop, k)
            if r and 2*r != k:
                table.append((rubric._profile(pop, k), round(pop/k) == q+1, round(pop/k, -1) == q+1))
        prior = flips = matched = wrong = 0
        for (a, x, y), (b, u, v) in combinations(table, 2):
            if a[:-1] == b[:-1]:
                prior += 1
                flips += y != v
            if a == b:
                matched += 1
                wrong += (x, y) != (u, v)
        self.assertEqual((prior, flips, matched, wrong), (89473, 15438, 74035, 0))

    def test_wrong_type_duplicate_key_and_old_format(self):
        data = dict(decisoes=['sustentada']*4, justificativa='Uma justificativa enviada para revisão cega.',
                    minimo=400, deficit=3)
        bad = [canonical(dict(data, **{k: v})) for k, v in (
            ('minimo', True), ('minimo', 400.0), ('deficit', -3), ('justificativa', 'ok'),
            ('decisoes', ['sustentada']*3), ('decisoes', ['ok']*4), ('extra', 5))]
        bad.extend((b'{"minimo":5,'+canonical(data)[1:], b'{"difference_people":14854}',
                    b'{"x": "invalid"', b'X'*4097))
        for raw in bad:
            with self.assertRaises((ValueError, PermissionError)):
                rubric.parse(raw)

    def test_compare_by_axis_even_when_shuffled(self):
        for card in rubric.paired_cards():
            key = json.loads(card.key)
            raw = dict(decisoes=key['codes'], justificativa='Teste isolado, não vale como avaliação.',
                       minimo=key['minimo'], deficit=key['deficit'])
            self.assertEqual(rubric._score(card, canonical(raw)), (True,)*5)
            for i, concept in enumerate(key['order']):
                wrong = list(key['codes'])
                wrong[i] = 'sustentada' if wrong[i] != 'sustentada' else 'periodo'
                got = rubric._score(card, canonical(dict(raw, decisoes=wrong)))
                self.assertEqual(got, tuple(j != concept for j in range(5)))

    def test_all_4096_patterns_and_no_implicit_gain(self):
        flags = tuple(product((True, False), repeat=6))
        for pre, post in product(flags, repeat=2):
            state = rubric.comparison(pre, post)
            self.assertEqual(state == 'ASSISTED_GAIN_REQUIRES_BLIND_CHECK',
                             all(post) and not all(pre[:5]))
            self.assertEqual(state == 'REGRESSION_OR_MIXED',
                             any(a > b for a, b in zip(pre, post)))
        yes = (True,)*6
        self.assertEqual(rubric.comparison(yes, yes), 'PRIOR_PERFORMANCE')
        self.assertEqual(rubric.comparison((*yes[:5], False), yes), 'ARITHMETIC_ONLY')
        for bad in ((True,)*5, (1,)*6, (None,)*6, list(yes)):
            with self.assertRaises(PermissionError):
                rubric.comparison(bad, yes)
