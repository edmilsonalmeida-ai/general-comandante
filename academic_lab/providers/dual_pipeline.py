"""Producer stub/GPT + DeepSeek reviewer ACCEPT|REVISE|REFUSE. Default fail-closed."""
from __future__ import annotations

import json
import os
import re
from typing import Any

from .deepseek_client import chat_completion, gate_allows_call

VERDICTS = {"ACCEPT", "REVISE", "REFUSE"}


def _budget(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, str(default))))
    except ValueError:
        return default


def classify_task(intent: str) -> str:
    intent = (intent or "").strip().lower()
    if intent in {
        "relatorio", "parecer", "report", "document_production",
        "producao_documento", "revisao_textual", "oficio",
    }:
        return "document_production"
    if intent in {"analise_leve", "light_check", "marker_check"}:
        return "light_check"
    return "simple_query"


def producer_stub(inputs: dict[str, Any]) -> str:
    title = inputs.get("title", "Documento")
    points = inputs.get("points") or []
    body = "\n".join(f"- {p}" for p in points) if points else "- (sem tópicos)"
    return f"# {title}\n\n## Minuta (produtor stub)\n\n{body}\n"


def parse_reviewer_verdict(text: str) -> dict[str, Any]:
    text = text.strip()
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        return {"verdict": "REFUSE", "reasons": ["UNPARSEABLE_REVIEW"], "must_fix": [], "evidence_gaps": []}
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {"verdict": "REFUSE", "reasons": ["INVALID_JSON"], "must_fix": [], "evidence_gaps": []}
    verdict = str(data.get("verdict", "REFUSE")).upper()
    if verdict not in VERDICTS:
        verdict = "REFUSE"
        data.setdefault("reasons", []).append("INVALID_VERDICT")
    return {
        "verdict": verdict,
        "reasons": list(data.get("reasons") or []),
        "must_fix": list(data.get("must_fix") or []),
        "evidence_gaps": list(data.get("evidence_gaps") or []),
        "independent": False,
        "academic_approval": False,
        "l4_homologation": False,
    }


def review_draft_with_deepseek(draft: str, *, domain: str = "GENERAL", criteria: str = "clareza, evidência, riscos") -> dict[str, Any]:
    allowed, reason = gate_allows_call(domain=domain)
    if not allowed:
        return {
            "verdict": "REFUSE", "reasons": [reason], "model_calls": 0,
            "skipped": True, "skip_reason": reason,
            "independent": False, "academic_approval": False, "l4_homologation": False,
        }
    system = (
        "You are a critical reviewer. Reply with ONLY one JSON object: "
        '{"verdict":"ACCEPT"|"REVISE"|"REFUSE","reasons":[],"must_fix":[],"evidence_gaps":[]}. '
        "REFUSE if draft is empty, fabricated, or unsafe. Never grant academic approval."
    )
    result = chat_completion(
        [{"role": "system", "content": system}, {"role": "user", "content": f"Criteria: {criteria}\n\nDRAFT:\n{draft[:12000]}"}],
        domain=domain, max_tokens=512,
    )
    if not result.get("ok"):
        return {
            "verdict": "REFUSE", "reasons": [result.get("skip_reason") or "CALL_FAILED"],
            "model_calls": result.get("model_calls", 0), "skipped": True,
            "skip_reason": result.get("skip_reason"),
            "independent": False, "academic_approval": False, "l4_homologation": False,
        }
    parsed = parse_reviewer_verdict(result["content"] or "")
    parsed["model_calls"] = result.get("model_calls", 1)
    parsed["skipped"] = False
    parsed["model"] = result.get("model")
    return parsed


def run_dual_mission(inputs: dict[str, Any], *, intent: str = "parecer", domain: str = "GENERAL", producer_draft: str | None = None) -> dict[str, Any]:
    task = classify_task(intent)
    receipt: dict[str, Any] = {
        "domain": domain, "intent": intent, "task_class": task,
        "model_role": None, "model_calls": 0, "producer": None, "review": None,
        "operational_homologation": False, "academic_approval": False,
        "l4_homologation": False, "promoted": False,
    }
    if task != "document_production":
        receipt["skip_reason"] = "NOT_DOCUMENT_PRODUCTION"
        receipt["model_role"] = "none"
        return receipt
    draft = producer_draft if producer_draft is not None else producer_stub(inputs)
    receipt["producer"] = {"source": "provided" if producer_draft is not None else "stub", "draft_chars": len(draft)}
    if _budget("SUPERLAB_MODEL_MAX_CALLS", 3) < 1:
        receipt["skip_reason"] = "BUDGET_ZERO"
        receipt["review"] = {"verdict": "REFUSE", "reasons": ["BUDGET_ZERO"], "model_calls": 0}
        return receipt
    review = review_draft_with_deepseek(draft, domain=domain)
    receipt["review"] = review
    receipt["model_calls"] = int(review.get("model_calls") or 0)
    receipt["model_role"] = "document_production"
    receipt["ready_for_human"] = review.get("verdict") == "ACCEPT" and not review.get("skipped")
    receipt["blocked"] = review.get("verdict") == "REFUSE"
    return receipt
