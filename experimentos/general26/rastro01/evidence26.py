"""Private offline projections for RASTRO-01. No credentials, storage or network.

Only the aggregate preflight is suitable for public output. Even sanitized
correlation references returned by history() and completion() stay private.
"""
import hashlib
import json
from pathlib import Path
import re

from general_executor import legacy_receipts26 as legacy
from general_executor import connectors_l4 as l4
from experimentos.general26.pilot_stage1_candidate.core import pilot8_authority as pilot
from . import rastro01 as r

AGENDA = "afadffab14dc7aae74736c86dd49dc612c06bc25f17d4d3d2e9fbab9300b72fc"
WIRE_SET = "a8c6f8c23ef2527a237dc7dfc2220ecfea6c7ab567bee130ecd26b0bfed3db86"
PREFIX = b"GENERAL/LAB/RASTRO-01/request-id/v1|"


def provider_ref(ident):
    r.require(legacy.okstr(ident, legacy.IDENT), "PROVIDER_ID")
    return hashlib.sha256(PREFIX + ident.encode("ascii")).hexdigest()


def history(rows, stages):
    """Translate one already supplied and bounded snapshot. Never open a ledger."""
    r.require(type(rows) is list and len(rows) == 3 and type(stages) is list
              and len(stages) == 5, "HISTORY_COUNT")
    result = legacy.audit_snapshot(rows, stages)
    r.require(result["internal_snapshot_consistent"] is True
              and result["valid_settled"] == 3 and result["valid_holds"] == 0
              and result["reserved_micro_usd"] == 0
              and result["known_exposure_micro_usd"] == r.HISTORICAL_MICRO, "BASE_CHANGED")
    by_id = {row[0]: row for row in rows}
    output = []
    for local, pair in zip((legacy.M, legacy.L + ":1", legacy.L + ":3"), r.HISTORY):
        _, _, actual, raw = by_id[local]
        d = legacy.read(raw)
        r.require((d["input_tokens"], d["output_tokens"]) == pair, "HISTORY_CHANGED")
        ident = d["provider_id" if local == legacy.M else "id"]
        output.append(dict(provider_ref=provider_ref(ident), model=d["model"],
                           input=pair[0], output=pair[1], estimate_micro=actual))
    # Bind the three canonical calls and all five stages, including their bytes.
    base = json.dumps([sorted(rows), sorted(stages)], separators=(",", ":"),
                      ensure_ascii=True).encode("ascii")
    return dict(history=output, stages=5, prior_held_micro=result["reserved_micro_usd"],
                historical_ledger=hashlib.sha256(base).hexdigest())


def parse(raw):
    r.require(type(raw) is bytes and 0 < len(raw) <= 262144, "SIZE")
    try:
        d = legacy.read(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise r.Stop("JSON_INVALID") from None
    r.require(type(d) is dict, "JSON_OBJECT")
    return d


def nano(value):
    # Never round an official amount to the ledger's microUSD precision.
    r.require(type(value) is str and re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,9})?",value),
              "AMOUNT_UNREPRESENTABLE")
    whole, _, fraction = value.partition(".")
    return int(whole) * 10**9 + int(fraction.ljust(9, "0"))


def available_usd(raw):
    d = parse(raw)
    r.fields(d, "is_available balance_infos")
    r.require(d["is_available"] is True and type(d["balance_infos"]) is list
              and len(d["balance_infos"]) == 1, "SINGLE_USD_REQUIRED")
    info = d["balance_infos"][0]
    r.fields(info, "currency total_balance granted_balance topped_up_balance")
    out = dict(currency=info["currency"], total_nusd=nano(info["total_balance"]),
               granted_nusd=nano(info["granted_balance"]),
               topped_up_nusd=nano(info["topped_up_balance"]))
    r.balance(out)
    return out


def completion(raw, before, received_utc):
    """Format one receipt. Any failure leaves the reservation frozen."""
    r.reserve_check(before)
    d = parse(raw)
    r.require(d.get("object") == "chat.completion" and "error" not in d
              and type(d.get("usage")) is dict, "RECEIPT_FORMAT")
    u = d["usage"]
    result = dict(run=before["run"],binding=before["binding"],
                  request_sha256=before["request_sha256"],provider_ref=provider_ref(d.get("id")),
                  model=d.get("model"),created_utc=d.get("created"),received_utc=received_utc,
                  input=u.get("prompt_tokens"),output=u.get("completion_tokens"),
                  hit=u.get("prompt_cache_hit_tokens"),miss=u.get("prompt_cache_miss_tokens"),
                  total=u.get("total_tokens"),raw_sha256=hashlib.sha256(raw).hexdigest())
    r.require(r.outcome_check(result,before), "UNPROVEN_RECEIPT")
    return result


def prepare_l4():
    """Recheck the frozen agenda and the eight existing T2 bodies. No transport."""
    agenda = l4.agenda()
    r.require(l4.digest(agenda) == AGENDA and len(agenda["stages"]) == 5, "AGENDA_CHANGED")
    wires = Path(__file__).resolve().parents[1] / "pilot_stage1_candidate" / "wires"
    manifest = {}
    for case in pilot.CASES:
        raw = (wires / (case + "_T2.json")).read_bytes()
        pilot.inspect_wire_body(raw,case)
        manifest[case] = hashlib.sha256(raw).hexdigest()
    r.require(len(manifest) == 8 and l4.digest(manifest) == WIRE_SET, "WIRES_CHANGED")
    return dict(agenda_sha256=AGENDA, t2_manifest_sha256=WIRE_SET,
                pilot_cases=len(manifest), agenda_stages=len(agenda["stages"]),
                pilot_reserve_each_micro=pilot.RESERVE, rastro_cap_micro=r.CAP_MICRO,
                interchangeable=False, l4_authorized=False, operational_go=False, provider_calls=0,
                pending=["official_reconciliation","specific_approval_and_quota",
                         "authenticated_executors_and_plugins","held_out_learning",
                         "provider_export_and_finance_evidence","recovery_without_replay",
                         "independent_review_same_run_sha","human_decision"])


if __name__ == "__main__":
    print(json.dumps(prepare_l4(),sort_keys=True))
