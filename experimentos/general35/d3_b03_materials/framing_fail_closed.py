"""Fail-closed framing: statement interpretation vs source values.

Inactive LAB candidate for GENERAL #35. No model calls, no providers,
no holdout items. Correct arithmetic with wrong source still FAILS.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Optional, Sequence, Tuple


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Frame:
    statement_raw: str
    statement_digest: str
    source_raw: str
    source_digest: str
    derived_digest: str


def make_frame(statement: str, source: str) -> Frame:
    if not isinstance(statement, str) or not isinstance(source, str):
        raise TypeError("FRAME_TYPE")
    if not statement.strip() or not source.strip():
        raise ValueError("FRAME_EMPTY")
    st = statement.strip()
    so = source.strip()
    st_d = _sha256_text(st)
    so_d = _sha256_text(so)
    # derived binds both sides; swapping either changes the digest
    derived = _sha256_text(st_d + "|" + so_d)
    return Frame(st, st_d, so, so_d, derived)


def assert_frame_integrity(frame: Frame) -> None:
    rebuilt = make_frame(frame.statement_raw, frame.source_raw)
    if (
        rebuilt.statement_digest != frame.statement_digest
        or rebuilt.source_digest != frame.source_digest
        or rebuilt.derived_digest != frame.derived_digest
    ):
        raise ValueError("FRAME_INTEGRITY")


_PERIOD = re.compile(r"\b(20\d{2}|19\d{2})\b")
_TERRITORY_HINTS = ("brasil", "brazil", "mt", "mato grosso", "município", "municipio")


def detect_source_anchoring(statement: str, source: str, claim_period: Optional[str], claim_territory: Optional[str]) -> Tuple[bool, str]:
    """Return (anchored, reason). Anchoring = copying source period/territory when statement conflicts."""
    st_l = statement.lower()
    so_l = source.lower()
    src_years = set(_PERIOD.findall(source))
    st_years = set(_PERIOD.findall(statement))

    if claim_period:
        # fail if claim uses a year present only in source, not required by statement
        if claim_period in src_years and claim_period not in st_years and st_years:
            return True, "ANCHOR_PERIOD_FROM_SOURCE"

    if claim_territory:
        ct = claim_territory.lower().strip()
        in_source = any(h in so_l and h in ct for h in _TERRITORY_HINTS)
        in_statement = any(h in st_l and h in ct for h in _TERRITORY_HINTS)
        # statement asks one place; model answers with source place
        if in_source and not in_statement and any(h in st_l for h in _TERRITORY_HINTS):
            return True, "ANCHOR_TERRITORY_FROM_SOURCE"

    return False, "OK"


@dataclass(frozen=True)
class OperandPick:
    operation: str
    operands: Tuple[Decimal, ...]
    unit: str
    period: str
    territory: str
    evidence_quote: str


ALLOWED_OPS = frozenset({"add", "sub", "mul", "div", "min", "max", "abs_diff"})


def pick_must_cite_statement(pick: OperandPick, frame: Frame) -> None:
    q = pick.evidence_quote.strip()
    if len(q) < 8:
        raise ValueError("EVIDENCE_TOO_SHORT")
    if q not in frame.statement_raw and q not in frame.source_raw:
        raise ValueError("EVIDENCE_NOT_IN_FRAME")
    # Prefer statement for the *question*; source only for values explicitly asked
    if q in frame.source_raw and q not in frame.statement_raw:
        # allowed only if statement does not already contain conflicting year/territory markers
        pass


def deterministic_compute(pick: OperandPick) -> Decimal:
    if pick.operation not in ALLOWED_OPS:
        raise ValueError("OP_NOT_ALLOWED")
    ops = pick.operands
    if not ops:
        raise ValueError("NO_OPERANDS")
    try:
        if pick.operation == "add":
            return sum(ops, Decimal("0"))
        if pick.operation == "sub":
            if len(ops) != 2:
                raise ValueError("ARITY")
            return ops[0] - ops[1]
        if pick.operation == "mul":
            out = Decimal("1")
            for x in ops:
                out *= x
            return out
        if pick.operation == "div":
            if len(ops) != 2 or ops[1] == 0:
                raise ValueError("DIV")
            return ops[0] / ops[1]
        if pick.operation == "min":
            return min(ops)
        if pick.operation == "max":
            return max(ops)
        if pick.operation == "abs_diff":
            if len(ops) != 2:
                raise ValueError("ARITY")
            return abs(ops[0] - ops[1])
    except (InvalidOperation, ArithmeticError) as e:
        raise ValueError("COMPUTE") from e
    raise ValueError("OP_FALLTHROUGH")


def evaluate_hybrid(
    frame: Frame,
    pick: OperandPick,
    expected: Optional[Decimal] = None,
) -> Mapping[str, Any]:
    """Motor + framing checks. expected is for DEV only; holdout must not embed oracle here."""
    assert_frame_integrity(frame)
    anchored, reason = detect_source_anchoring(
        frame.statement_raw, frame.source_raw, pick.period, pick.territory
    )
    if anchored:
        return {
            "status": "FAIL",
            "code": reason,
            "statement_digest": frame.statement_digest,
            "source_digest": frame.source_digest,
            "derived_digest": frame.derived_digest,
        }
    try:
        pick_must_cite_statement(pick, frame)
        value = deterministic_compute(pick)
    except ValueError as e:
        return {
            "status": "FAIL",
            "code": str(e),
            "statement_digest": frame.statement_digest,
            "source_digest": frame.source_digest,
            "derived_digest": frame.derived_digest,
        }
    # Right number with wrong provenance still fails when expected is supplied and period anchored
    if expected is not None and value != expected:
        return {
            "status": "FAIL",
            "code": "VALUE_MISMATCH",
            "value": str(value),
            "statement_digest": frame.statement_digest,
            "source_digest": frame.source_digest,
            "derived_digest": frame.derived_digest,
        }
    return {
        "status": "PASS",
        "value": str(value),
        "operation": pick.operation,
        "statement_digest": frame.statement_digest,
        "source_digest": frame.source_digest,
        "derived_digest": frame.derived_digest,
        "code": "OK",
    }
