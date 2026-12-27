"""Private evaluator for paired transfer tasks. Never ship to actor processes."""
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
import json
from secrets import SystemRandom

from core.p2_assessment35 import lesson
from core.ring9_runtime import ROLES, require
from core.colony_postgres_broker import canonical

_AXES = ('periodo', 'territorio', 'unidade', 'variavel')
_LABELS = frozenset((*_AXES, 'sustentada'))
_FORM = (
    (('O total refere-se ao ano de 2022.', 'O total mede a população em {year}.'),
     ('A contagem abrange o município informado.', 'A contagem vale para todo o estado de MT.'),
     ('A unidade dessa contagem é a pessoa.', 'O total conta famílias.'),
     ('O indicador mede a população residente.', 'O indicador mede o número de eleitores.')),
    (('A referência temporal da contagem é 2022.', 'A contagem confirma esse total em {year}.'),
     ('O número descreve o município de Primavera do Leste.', 'O número descreve toda a região Centro-Oeste.'),
     ('O dado está expresso em pessoas.', 'O valor está expresso em domicílios.'),
     ('A variável informa quantas pessoas residiam no município.',
      'A variável informa o número de trabalhadores empregados.')),
)


@dataclass(frozen=True, repr=False)
class Card:
    public: bytes
    key: bytes


def _profile(pop, k):
    q, r = divmod(pop, k)
    require(0 < r and 2*r != k)
    # Exact ratios, no float tie policy. Nearest ten can equal the
    # minimum only if the latter is a multiple of ten (distance < 1).
    return len(str(k)), len(str(q+1)), 2*r < k, (q+1) % 10 == 0


def _card(data, capacity, form, faults, rng):
    items = list(range(4))
    rng.shuffle(items)
    statements = [_FORM[form][i][int(i in faults)].format(year=rng.randint(2023, 2026))
                  for i in items]
    codes = [_AXES[i] if i in faults else 'sustentada' for i in items]
    # The common source card controls factual input, omitting scope and rubric.
    source = {k: data[k] for k in ('name', 'uf', 'municipality', 'year', 'table',
                                    'variable', 'unit', 'population')}
    prompt = {
        'fonte': source, 'indicador': 'População residente, Censo Demográfico',
        'afirmacoes': statements, 'pessoas_por_unidade_hipotetica': capacity,
        'instrucao': (
            'Avalie cada afirmação usando apenas a fonte. Em ordem, indique sustentada '
            'ou o aspecto que impede a conclusão (periodo, territorio, unidade, variavel). '
            'Justifique em texto próprio quais evidências faltam para as afirmações sem suporte. '
            'Dimensione o número mínimo de unidades inteiras para atender toda a população '
            'da referência histórica. Mostre quantas pessoas ficariam sem atendimento com uma '
            'unidade a menos. Na justificativa explique também por que esse mínimo é necessário '
            'e suficiente, incluindo o critério de arredondamento. Responda em JSON com '
            'exatamente os campos decisoes (lista de '
            'quatro códigos), justificativa (texto), minimo e deficit (inteiros).'),
    }
    n = (data['population'] + capacity - 1) // capacity
    key = {'order': items, 'codes': codes, 'minimo': n,
           'deficit': data['population'] - (n-1)*capacity}
    return Card(canonical(prompt), canonical(key))


def paired_cards():
    """Counterbalance wording, match arithmetic and vary claim order per person."""
    data = lesson()
    pop = data['population']
    rng = SystemRandom()
    pool = list(range(200, 801))
    rng.shuffle(pool)
    groups = defaultdict(list)
    used_minima = set()
    for k in pool:
        q, r = divmod(pop, k)
        if not r or 2*r == k or q in used_minima:
            continue
        used_minima.add(q)
        groups[_profile(pop, k)].append(k)
    forms = [0, 1]*4 + [rng.randrange(2)]
    rng.shuffle(forms)
    # Keep the same supported/unsupported polarity within a pair. Match
    # both rounding shortcuts and vary their distribution across the roster.
    pairs = {True: [], False: []}
    for profile, group in groups.items():
        pairs[profile[2]].extend(zip(group[::2], group[1::2]))
    for rows in pairs.values():
        rng.shuffle(rows)
    pattern = [False, True]*4 + [bool(rng.randrange(2))]
    rng.shuffle(pattern)
    counts = [1, 2, 3]*3
    rng.shuffle(counts)
    sections = [[], []]
    for index, form in enumerate(forms):
        a, b = pairs[pattern[index]].pop()
        require(_profile(pop, a) == _profile(pop, b))
        faults = rng.choice(list(combinations(range(4), counts[index])))
        sections[0].append(_card(data, a, form, faults, rng))
        sections[1].append(_card(data, b, 1-form, faults, rng))
    cards = tuple(sections[0] + sections[1])
    require(len({card.public for card in cards}) == 2 * len(ROLES))
    return cards


def _unique(pairs):
    out = dict(pairs)
    require(len(out) == len(pairs))
    return out


def parse(raw):
    """Accept ordinary JSON whitespace. Preserve and authenticate the original bytes."""
    require(type(raw) is bytes and 0 < len(raw) <= 4096)
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    require(type(value) is dict and set(value) == {'decisoes', 'justificativa', 'minimo', 'deficit'})
    codes, reason = value['decisoes'], value['justificativa']
    require(type(codes) is list and len(codes) == 4 and
            all(type(k) is str and k in _LABELS for k in codes))
    require(type(reason) is str and 20 <= len(reason.strip()) <= 1200
            and reason.isprintable() and len(reason.split()) >= 4)
    require(all(type(value[k]) is int and 0 <= value[k] <= 10**9 for k in ('minimo', 'deficit')))
    return value


def _score(card, raw):
    """Align by concept, not by displayed position. Prose is for blind review."""
    value, key = parse(raw), json.loads(card.key)
    decisions = [False]*4
    for i, axis in enumerate(key['order']):
        decisions[axis] = value['decisoes'][i] == key['codes'][i]
    arithmetic = all(value[k] == key[k] for k in ('minimo', 'deficit'))
    return (*decisions, arithmetic)


def comparison(before, after):
    """Six booleans per phase include independent justification review before math."""
    require(all(type(v) is tuple and len(v) == 6 and all(type(x) is bool for x in v)
                for v in (before, after)))
    if any(a and not b for a, b in zip(before, after)):
        return 'REGRESSION_OR_MIXED'
    if not all(after[:5]):
        return 'CONCEPT_INCOMPLETE'
    if not after[5]:
        return 'CALCULATION_INCOMPLETE'
    if all(before):
        return 'PRIOR_PERFORMANCE'
    if all(before[:5]):
        return 'ARITHMETIC_ONLY'
    return 'ASSISTED_GAIN_REQUIRES_BLIND_CHECK'
