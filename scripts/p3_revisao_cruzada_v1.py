"""P3 / GEN-23 — revisão cruzada técnica offline dos marcadores públicos G4, em general.recibo.v1.

Reutiliza o candidato do PR #171 (`core/p3_public_review35.py`) para recalcular os
critérios técnicos dos quatro marcadores públicos do run 52436555886 (engenharia,
ciencias, operacoes, governanca) e ancora a cadeia no PILOT2 (run 52431580349).
Converte os recibos de origem com `adapt_g4_pilot_or_ring6` e emite um recibo de
revisão por par (revisor pretendido, alvo) no formato `general.recibo.v1`, validado
por `contracts/missao-recibo-v1/validar.py`.

Limites explícitos:
- Não carrega chaves, não abre sessão, não fala com o broker nem com o Neon.
- Não atribui parecer a vigia/conselho: os recibos de revisão saem como
  OBSERVATION_ONLY, com reviewer.independent=false e autoria autenticada pendente.
- Sem rede, sem chamadas pagas, sem escrita em disco (saída apenas em stdout).

LAB_ONLY | OPERATIONAL_GO=false | WRITE_ESCOLAR=NO_GO | paid_usd=0
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import p3_public_review35 as p3  # noqa: E402  (candidato PR #171)


def _load_contract():
    path = ROOT / "contracts" / "missao-recibo-v1" / "validar.py"
    spec = importlib.util.spec_from_file_location("general_contrato_missao_recibo_v1", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


v1 = _load_contract()

MISSION_ID = "GEN-23/p3-revisao-cruzada"
REVIEWERS = ("vigia", "conselho")
TARGETS = ("engenharia", "ciencias", "operacoes", "governanca")

# Horários públicos dos jobs (UTC), lidos da API de Actions.
RING6_RUN, RING6_JOB = 52436555886, 162208970704
RING6_START, RING6_END = "2026-12-29T02:54:22Z", "2026-12-29T04:31:03Z"
RING6_SHA = "f531b01309d30372dc64d84dcaa65019a792ae98"
PILOT2_RUN, PILOT2_JOB = 52431580349, 162192158646
PILOT2_START, PILOT2_END = "2026-12-29T02:16:54Z", "2026-12-29T02:34:00Z"
PILOT2_SHA = "d9c2ad2013709e3dbea99f676776446d70a51057"
PILOT2_WORKFLOW = "6607ef6e38ef83e40a9f1d956639a5a8805331f074d39dda559a86df3b8e3d83"
PILOT2_PACKAGE = "7186b6970089c91e0ca51282dd5199b099a3be43f8d8c8ed7dbb483d49aabbec"
# Instante da autorização do titular (#35 issuecomment-8175501817), usado como
# recorded_at fixo para que a saída seja determinística e reproduzível.
AUTHORIZED_AT = "2026-12-29T05:29:39Z"

RUN_URL = "https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/{run}/job/{job}"

# Marcador público exato do PILOT2 (forrageiras), do log do job 162192158646.
PILOT2_MARKER: dict[str, Any] = {
    "actor_plugin_grant": False,
    "actual_actor_channel_verified": True,
    "actual_public_get_calls": 1,
    "approval_transport_sha256": "238e5d0a3ee71b605ec58ceb99a476db5bcb3e1417f9d42cd0543e28d81b7890",
    "broker_receipts_new": 4,
    "final_snapshot_sha256": "364625eb55377777d83c61cb1f6761cc97caa9ee31ef1cb142b0dc99d7e1a691",
    "journal_chain_sha256": "ba87702b2d9d8500c64f04fe5dc2df577cf16e92159d6b506d4e09ab511454b7",
    "journal_identity_sha256": "9e926b336cfb13acd22e6f9104de577725117e521669d24d959f08d687f99b24",
    "lease_released": True,
    "native_durable_fence_verified": True,
    "new_memory_refs": 2,
    "new_sessions": 1,
    "normalized_sha256": "020b37d5be08e8161c89cfa49881fe99ff4ef0d8ed63add961a4747012e58d73",
    "operational_go": False,
    "paid_usd": 0,
    "prior_gen2_preserved": 267,
    "prior_historical_preserved": 77,
    "provider_calls": 0,
    "raw_sha256": "0501fb0648ef4d802e66d3f94f16593f320fea04f455f48614c2a4da01d1be73",
    "review_sha256": "e12dc1cba5d2e0600c7f7e99a5c5f04aebb50da9e40f9d69716dd065fa0ce987",
    "reviewed_workflow_sha256": PILOT2_WORKFLOW,
    "selected_ci_predicates_unchanged": True,
    "semantic_learning_proven": False,
    "signed_client_manifest_sha256": "02c7da04927d3a507d297665aecb65c5c22aa2f5aa2295eb77a6f314f7018672",
    "source_package_sha256": PILOT2_PACKAGE,
    "source_sha": PILOT2_SHA,
    "status": "G4_FORRAGEIRAS_PILOT2_NATIVE_MATCH",
}

# Marcador público exato do lote ring6 (job 162208970704).
BATCH_MARKER: dict[str, Any] = {
    "actual_public_get_calls": 6,
    "broker_receipts_new": 24,
    "completed_roles": ["engenharia", "ciencias", "operacoes", "governanca", "vigia", "conselho"],
    "final_snapshot_sha256": "beb33cac5cfe48fdd6b422c0f548cc78cfe7adb0cd5ea70183b1bad764cdb70e",
    "lease_released": True,
    "new_memory_refs": 12,
    "new_sessions": 6,
    "operational_go": False,
    "paid_usd": 0,
    "prior_gen2_preserved": 271,
    "prior_historical_preserved": 77,
    "provider_calls": 0,
    "reviewed_workflow_sha256": p3.WORKFLOW,
    "selected_ci_predicates_unchanged": True,
    "semantic_learning_proven": False,
    "signed_client_manifest_sha256": "02c7da04927d3a507d297665aecb65c5c22aa2f5aa2295eb77a6f314f7018672",
    "source_package_sha256": p3.PACKAGE,
    "source_sha": RING6_SHA,
    "status": "G4_RING6_BATCH_NATIVE_MATCH",
}


class ReviewDenied(PermissionError):
    pass


def need(ok: bool, reason: str) -> None:
    if not ok:
        raise ReviewDenied("P3_CROSS_REVIEW_DENIED:" + reason)


def check_pilot2_anchor(pilot2: dict[str, Any], records: list[dict[str, Any]]) -> str:
    """O PILOT2 antecede o ring6: seu snapshot final é o before do primeiro papel."""
    need(pilot2 == PILOT2_MARKER, "pilot2_marker_mismatch")
    need(pilot2["final_snapshot_sha256"] == p3.FIRST, "pilot2_anchor_mismatch")
    need(records[0]["before_snapshot_sha256"] == pilot2["final_snapshot_sha256"], "chain_start_mismatch")
    need(pilot2["prior_gen2_preserved"] + pilot2["broker_receipts_new"] == records[0]["prior_gen2_preserved"],
         "pilot2_receipt_count_mismatch")
    need(pilot2["paid_usd"] == 0 and pilot2["provider_calls"] == 0, "pilot2_cost")
    need(pilot2["operational_go"] is False and pilot2["lease_released"] is True, "pilot2_gates")
    return v1.canonical_sha256(pilot2)


def check_batch(batch: dict[str, Any], records: list[dict[str, Any]]) -> None:
    need(batch == BATCH_MARKER, "batch_marker_mismatch")
    need(batch["completed_roles"][:4] == list(TARGETS), "batch_targets")
    need(set(REVIEWERS) <= set(batch["completed_roles"]), "batch_reviewers_present")
    need(batch["broker_receipts_new"] == 4 * 6 and batch["new_sessions"] == 6, "batch_counts")
    need(batch["paid_usd"] == 0 and batch["provider_calls"] == 0 and batch["lease_released"] is True, "batch_cost")


def adapted_sources(manifest: dict[str, Any], pilot2: dict[str, Any]) -> list[dict[str, Any]]:
    out = [v1.adapt_g4_pilot_or_ring6(
        pilot2, mission_id=MISSION_ID, receipt_id="g4-pilot2/forrageiras",
        started_at_utc=PILOT2_START, finished_at_utc=PILOT2_END,
        run_url=RUN_URL.format(run=PILOT2_RUN, job=PILOT2_JOB), run_id=PILOT2_RUN, job_id=PILOT2_JOB,
        attempt=1, commit_sha=PILOT2_SHA,
    )]
    for rec in manifest["records"]:
        out.append(v1.adapt_g4_pilot_or_ring6(
            rec, mission_id=MISSION_ID, receipt_id="g4-ring6/" + rec["role"],
            started_at_utc=RING6_START, finished_at_utc=RING6_END,
            run_url=RUN_URL.format(run=RING6_RUN, job=RING6_JOB), run_id=RING6_RUN, job_id=RING6_JOB,
            attempt=1, commit_sha=RING6_SHA,
        ))
    for r in out:
        v1.assert_valid("recibo", r)
    return out


def review_receipt(reviewer: str, target: str, finding: dict[str, Any], source_v1: dict[str, Any],
                   manifest_sha256: str, pilot2_sha256: str) -> dict[str, Any]:
    need(reviewer in REVIEWERS, "reviewer_not_allowed")
    need(target in TARGETS, "target_not_allowed")
    need(reviewer != target, "self_review")
    need(finding["role"] == target, "finding_target_mismatch")
    need(source_v1["member"] == target and source_v1["verdict"] == "PASS", "source_receipt_mismatch")
    body = {
        "domain": "general35-p3-cross-review-v1-offline",
        "intended_reviewer": reviewer,
        "target": target,
        "reviewed_marker_sha256": finding["evidence_sha256"],
        "reviewed_source_receipt_v1_sha256": v1.canonical_sha256(source_v1),
        "manifest_sha256": manifest_sha256,
        "pilot2_anchor_sha256": pilot2_sha256,
    }
    receipt = {
        "schema_version": "general.recibo.v1",
        "receipt_id": f"p3-revisao-cruzada/{reviewer}/{target}",
        "mission_id": MISSION_ID,
        "member": reviewer,
        "scope": "LAB_ONLY",
        "gates": {
            "OPERATIONAL_GO": False,
            "WRITE_ESCOLAR": "NO_GO",
            "actor_plugin_grant": False,
            "semantic_learning_proven": False,
        },
        "verdict": "OBSERVATION_ONLY",
        "stop_reason": None,
        "inputs_sha256": finding["evidence_sha256"],
        "budget": {"currency": "USD", "paid_usd": 0.0, "provider_calls": 0, "cost_micro_usd": 0},
        "timestamps": {
            "started_at_utc": RING6_START,
            "finished_at_utc": RING6_END,
            "recorded_at_utc": AUTHORIZED_AT,
        },
        "run": {
            "run_url": RUN_URL.format(run=RING6_RUN, job=RING6_JOB),
            "run_id": RING6_RUN,
            "job_id": RING6_JOB,
            "attempt": 1,
            "commit_sha": RING6_SHA,
            "runner": "GENERAL-LAB-WINDOWS",
        },
        "evidence_digests": {
            "reviewed_marker_sha256": finding["evidence_sha256"],
            "reviewed_source_receipt_v1_sha256": body["reviewed_source_receipt_v1_sha256"],
            "manifest_sha256": manifest_sha256,
            "pilot2_anchor_sha256": pilot2_sha256,
        },
        "reviewer": {
            "reviewed": True,
            "independent": False,
            "reviewer_id": "offline-deterministico-nao-autenticado",
            "review_ref": f"intended:{reviewer}; subject:{target}; actor_channel:false; signed_opinion:false",
            "review_sha256": v1.canonical_sha256(body),
        },
        "source_format": "native_v1",
        "summary": (
            f"Revisao tecnica offline preparada para {reviewer} sobre o marcador publico de {target} "
            f"(ring6 52436555886). Criterios de estrutura, cadeia, escopo, custo zero e contagens conferidos. "
            f"Autoria autenticada de {reviewer} NAO comprovada: sem canal de ator nem parecer assinado."
        ),
    }
    v1.assert_valid("recibo", receipt)
    return receipt


def build(manifest: dict[str, Any] | None = None, pilot2: dict[str, Any] | None = None,
          batch: dict[str, Any] | None = None) -> dict[str, Any]:
    manifest = p3.public_manifest() if manifest is None else manifest
    pilot2 = dict(PILOT2_MARKER) if pilot2 is None else pilot2
    batch = dict(BATCH_MARKER) if batch is None else batch
    checked = p3.evaluate(manifest)  # candidato PR #171: levanta PermissionError se divergir
    pilot2_sha = check_pilot2_anchor(pilot2, manifest["records"])
    check_batch(batch, manifest["records"])
    sources = adapted_sources(manifest, pilot2)
    by_member = {s["member"]: s for s in sources}
    findings = {f["role"]: f for f in checked["findings"]}
    reviews = []
    for reviewer in REVIEWERS:
        for target in TARGETS:
            reviews.append(review_receipt(reviewer, target, findings[target], by_member[target],
                                          checked["manifest_sha256"], pilot2_sha))
    ids = [r["receipt_id"] for r in reviews]
    need(len(ids) == 8 and len(set(ids)) == 8, "review_count")
    need(len({r["reviewer"]["review_sha256"] for r in reviews}) == 8, "review_digest_distinct")
    return {
        "scope": "LAB_ONLY",
        "operational_go": False,
        "write_escolar": "NO_GO",
        "paid_usd": 0,
        "provider_calls": 0,
        "db_writes": 0,
        "technical_checks": "PASS",
        "authenticated_cross_review": False,
        "pending": "parecer assinado por vigia/conselho via canal de ator GEN2 no host protegido",
        "manifest_sha256": checked["manifest_sha256"],
        "pilot2_anchor_sha256": pilot2_sha,
        "source_receipts_v1": sources,
        "review_receipts_v1": reviews,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--summary", action="store_true", help="Imprime só o resumo, sem os recibos.")
    args = parser.parse_args(argv)
    try:
        result = build()
    except (ReviewDenied, PermissionError, v1.ValidationError) as exc:
        print(json.dumps({"ok": False, "stop": str(exc)[:200]}, ensure_ascii=False))
        return 1
    if args.summary:
        result = {k: v for k, v in result.items() if not k.endswith("_v1")} | {
            "source_receipts_v1": len(result["source_receipts_v1"]),
            "review_receipts_v1": len(result["review_receipts_v1"]),
        }
    print(json.dumps({"ok": True, **result}, ensure_ascii=False, sort_keys=True, indent=None if args.summary else 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
