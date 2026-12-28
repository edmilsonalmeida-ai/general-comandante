"""D3 hybrid DEV-only adapter. No broker, oracle, model, network or signing.

A separately trusted caller supplies the public development bundle's exact hash.
This does not authenticate the represented upstream publisher. The interpreter
must extract literal assertions from pinned prose and choose evidence IDs; a
verbatim quote binds each proposal to the claim, but does not establish
faithful semantic interpretation. An independent evaluator is still required.
"""
import hashlib
import json
import re
from dataclasses import dataclass
from fractions import Fraction

AXES = ("periodo", "territorio", "unidade", "variavel")
MAX_VALUE = 10**9
HASH = re.compile(r"[0-9a-f]{64}\Z")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,95}\Z")


class Refused(ValueError):
    pass


def need(ok, code):
    if not ok:
        raise Refused(code)


def _unique(rows):
    out = dict(rows)
    need(len(out) == len(rows), "DUPLICATE_KEY")
    return out


def _parse(raw, cap):
    need(type(raw) is bytes and 0 < len(raw) <= cap, "INPUT_SIZE_TYPE")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                          parse_constant=lambda _: _fail_constant(),
                          parse_float=lambda _: _fail_constant())
    except Refused:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise Refused("INPUT_JSON") from None


def _fail_constant():
    raise Refused("NON_INTEGER_NUMBER")


def _fields(obj, keys):
    need(type(obj) is dict and set(obj) == set(keys), "FIELDS")


def _token(v):
    need(type(v) is str and TOKEN.fullmatch(v), "TOKEN")
    return v


def _hash(v):
    need(type(v) is str and HASH.fullmatch(v) and v != "0"*64, "PIN")
    return v


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _text(v, minimum=3, maximum=400):
    need(type(v) is str and minimum <= len(v) <= maximum and v.isprintable()
         and v.strip() == v, "TEXT_TYPE")
    return v


def _scope(obj):
    _fields(obj, AXES)
    return tuple(_token(obj[a]) for a in AXES)


@dataclass(frozen=True)
class Evidence:
    id: str
    role: str
    scope: tuple
    value: int
    source: str
    source_sha256: str
    revision: int
    active: bool

    @property
    def slot(self):
        return self.role, self.scope


def _record(obj):
    _fields(obj, ("id", "role", "scope", "value", "source", "source_sha256",
                  "revision", "active"))
    role = _token(obj["role"])
    need(role in ("quantity", "capacity"), "ROLE")
    value, revision, active = obj["value"], obj["revision"], obj["active"]
    need(type(value) is int and 0 <= value <= MAX_VALUE and
         type(revision) is int and 1 <= revision <= MAX_VALUE and
         type(active) is bool, "RECORD_TYPE")
    need(role != "capacity" or value > 0, "CAPACITY_ZERO")
    return Evidence(_token(obj["id"]), role, _scope(obj["scope"]), value,
                    _token(obj["source"]), _hash(obj["source_sha256"]),
                    revision, active)


def _bundle(raw, expected):
    _hash(expected)
    need(type(raw) is bytes and digest(raw) == expected, "BUNDLE_PIN")
    obj = _parse(raw, 32768)
    _fields(obj, ("schema", "target_scope", "claims", "capacity_unit", "records"))
    need(obj["schema"] == "d3-hybrid-dev-v2", "SCHEMA")
    target = _scope(obj["target_scope"])
    capunit = _token(obj["capacity_unit"])
    # Typed count-per-unit relation, not a unit conversion guess.
    need(capunit == target[2] + "/unit", "CAPACITY_UNIT")
    claims = obj["claims"]
    need(type(claims) is list and len(claims) == 4, "CLAIM_COUNT")
    bound = []
    for claim in claims:
        _fields(claim, ("id", "text"))
        bound.append((_token(claim["id"]), _text(claim["text"])))
    need(len({i for i, _ in bound}) == len({v for _, v in bound}) == 4,
         "CLAIM_ID_OR_PROSE_DUP")
    rows = obj["records"]
    need(type(rows) is list and 1 <= len(rows) <= 48, "RECORD_COUNT")
    records = {}
    latest = {}
    for row in map(_record, rows):
        need(row.id not in records, "DUPLICATE_ID")
        records[row.id] = row
        latest.setdefault(row.slot, []).append(row)
    # For any slot, the one active revision must be the highest observed
    # revision. Ambiguous publishers/active rows refuse, rather than choosing.
    for rows in latest.values():
        current = [x for x in rows if x.active]
        need(len(current) <= 1, "CONFLICT_ACTIVE")
        if current:
            newest = max(row.revision for row in rows)
            need(current[0].revision == newest and
                 sum(row.revision == newest for row in rows) == 1, "STALE_ACTIVE")
    return target, capunit, tuple(bound), records


def _select(records, id, role, scope):
    row = records.get(_token(id))
    need(row is not None and row.active, "MISSING_OR_OBSOLETE_EVIDENCE")
    need(row.role == role and row.scope == scope, "WRONG_EVIDENCE_SCOPE_ROLE")
    return row


def ceil_coverage(quantity, capacity):
    """Integer exact result; deficit is unmet demand with one fewer unit."""
    need(type(quantity) is int and 0 < quantity <= MAX_VALUE and
         type(capacity) is int and 0 < capacity <= MAX_VALUE, "OPERAND_DOMAIN")
    ratio = Fraction(quantity, capacity)
    minimum = -(-ratio.numerator // ratio.denominator)
    deficit = quantity - (minimum - 1) * capacity
    need((minimum - 1) * capacity < quantity <= minimum * capacity and
         0 < deficit <= capacity, "ARITHMETIC_INVARIANT")
    return minimum, deficit


def interpret(bundle_raw, plan_raw, *, bundle_sha256):
    """Return typed decisions/result only for a valid proposal.

    Input bytes, including model plan bytes, are bound in output; not signed.
    Upstream custodian must bind those bytes to the independently observed
    model/runtime/session. No ability to admit or attest a real D3 run.
    """
    target, capunit, expected_claims, rows = _bundle(bundle_raw, bundle_sha256)
    p = _parse(plan_raw, 8192)
    if type(p) is dict and p.get("schema") == "d3-hybrid-abstain-v2":
        _fields(p, ("schema", "bundle_sha256", "reason"))
        need(p["bundle_sha256"] == bundle_sha256, "PLAN_BINDING")
        need(p["reason"] in ("missing", "conflict", "ambiguous", "unsupported"),
             "ABSTAIN_REASON")
        raise Refused("MODEL_ABSTAIN")
    _fields(p, ("schema", "bundle_sha256", "claims", "operation"))
    need(p["schema"] == "d3-hybrid-plan-v2" and
         p["bundle_sha256"] == bundle_sha256, "PLAN_BINDING")
    claims = p["claims"]
    need(type(claims) is list and len(claims) == 4, "CLAIM_COUNT")
    seen = set()
    decisions = []
    refs = []
    for i, claim in enumerate(claims):
        _fields(claim, ("id", "axis", "literal", "evidence_id", "quote"))
        expected_id, prose = expected_claims[i]
        need(_token(claim["id"]) == expected_id, "CLAIM_ORDER_ID")
        quote = _text(claim["quote"], maximum=200)
        need(quote in prose, "QUOTE_NOT_IN_CLAIM")
        axis = _token(claim["axis"])
        need(axis in AXES and axis not in seen, "CLAIM_AXIS_DUP_OR_UNKNOWN")
        seen.add(axis)
        literal = _token(claim["literal"])
        row = _select(rows, claim["evidence_id"], "quantity", target)
        code = "sustentada" if literal == row.scope[AXES.index(axis)] else axis
        decisions.append(code)
        refs.append({"id": claim["id"], "axis": axis, "literal": literal,
                     "claim_sha256": digest(prose.encode("utf-8")), "quote": quote,
                     "evidence_id": row.id, "source": row.source,
                     "source_sha256": row.source_sha256, "revision": row.revision,
                     "decision": code})
    op = p["operation"]
    _fields(op, ("name", "quantity_id", "capacity_id"))
    need(op["name"] == "ceil_coverage", "OPERATION_NOT_ALLOWED")
    pop = _select(rows, op["quantity_id"], "quantity", target)
    capacity_scope = (target[0], target[1], capunit, target[3])
    cap = _select(rows, op["capacity_id"], "capacity", capacity_scope)
    need(pop.id != cap.id, "OPERAND_ALIAS")
    minimo, deficit = ceil_coverage(pop.value, cap.value)
    return {
        "status": "DEV_TYPED_EXECUTION_ONLY",
        "bundle_sha256": bundle_sha256,
        "plan_sha256": digest(plan_raw),
        "decisoes": decisions,
        "minimo": minimo, "deficit": deficit,
        "claims": refs,
        "operation": {"name": "ceil_coverage", "quantity_id": pop.id,
                      "capacity_id": cap.id, "quantity": pop.value,
                      "capacity": cap.value,
                      "quantity_source_sha256": pop.source_sha256,
                      "capacity_source_sha256": cap.source_sha256},
        "semantic_learning_proven": False,
        "independent_review_proven": False,
        "operational_go": False,
        "global_homologation": False,
        "provider_calls": 0,
    }


def run(bundle_raw, plan_raw, *, bundle_sha256):
    try:
        return interpret(bundle_raw, plan_raw, bundle_sha256=bundle_sha256)
    except Refused as error:
        return {"status": "ABSTAIN_DEV", "reason": str(error),
                "provider_calls": 0, "semantic_learning_proven": False,
                "operational_go": False, "global_homologation": False}
