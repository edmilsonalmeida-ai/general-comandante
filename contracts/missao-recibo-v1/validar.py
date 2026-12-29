"""Validador offline e adaptadores do Contrato Único de Missão e Recibo v1 (GEN-26).

Apenas biblioteca padrão do Python 3. Sem rede, sem escrita em banco ou disco,
sem ampliação de privilégio. Proíbe segredos, SQLite, extratos e dados reais.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

SCHEMA_VERSION_MISSAO = "general.missao.v1"
SCHEMA_VERSION_RECIBO = "general.recibo.v1"

CANONICAL_MEMBERS = frozenset({
    "general",
    "micelio",
    "forrageiras",
    "engenharia",
    "ciencias",
    "operacoes",
    "governanca",
    "vigia",
    "conselho",
    "horus_anubs",
})

RECEIPT_MEMBERS = CANONICAL_MEMBERS | frozenset({"colonia_batch"})

CANONICAL_PLUGINS = frozenset({
    "general-ambiente",
    "general-bibliometria",
    "general-ciencia",
    "general-deepseek",
    "general-educacao",
    "general-juridico",
    "general-territorio",
})

VERDICTS = frozenset({"PASS", "STOP", "UNCERTAIN", "BLOCKED", "OBSERVATION_ONLY"})
STOP_VERDICTS = frozenset({"STOP", "UNCERTAIN", "BLOCKED"})
SOURCE_FORMATS = frozenset({
    "native_v1",
    "g4_pilot2",
    "g4_ring6_role",
    "g4_ring6_batch",
    "micelio_fontes_observation_v1",
    "fontes44_local_v1",
    "legacy_receipts26_manual",
    "legacy_receipts26_l4",
    "colony_postgres_broker_v1",
    "e26_pilot_credit_v1",
})

RE_SHA256 = re.compile(r"^[a-f0-9]{64}\Z")
RE_COMMIT = re.compile(r"^[a-f0-9]{40}\Z")
RE_IDENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{1,159}\Z")
RE_STOP_REASON = re.compile(r"^[A-Z0-9][A-Z0-9_.:-]{1,119}\Z")
RE_LINEAR = re.compile(r"^[A-Z]+-[1-9][0-9]*\Z")
RE_DIGEST_KEY = re.compile(r"^[a-z][a-z0-9_]{1,63}_sha256\Z")
RE_UTC_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)\Z")
RE_RUN_URL = re.compile(
    r"^https://github\.com/edmilsonalmeida-ai/general-comandante/"
    r"(?:actions/runs/[0-9]+(?:/job/[0-9]+)?|issues/[0-9]+(?:#issuecomment-[0-9]+)?)\Z"
)

FORBIDDEN_KEY_TOKENS = (
    "secret", "token", "password", "passwd", "api_key", "apikey",
    "private_key", "cookie", "authorization", "credential", "pem",
    "sqlite", "sqlite_bytes", "db_path", "raw_sql",
    "statement", "extrato", "bank_statement", "billing_statement",
    "cpf", "aluno", "estudante", "turma", "notas", "faltas",
    "dados_reais", "pii", "health_data",
)

FORBIDDEN_VALUE_PATTERNS = (
    ("segredo/token GitHub", re.compile(r"(?:ghp_|github_pat_|gho_|ghu_|ghs_)[A-Za-z0-9_]{10,}")),
    ("chave de API", re.compile(r"\bsk-[A-Za-z0-9_-]{12,}")),
    ("header Bearer", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{10,}")),
    ("chave privada PEM", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("cabeçalho SQLite", re.compile(r"SQLite format 3")),
    ("caminho local Windows/Unix", re.compile(r"(?:[A-Za-z]:\\Users\\|/Users/|/home/)")),
    ("CPF", re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")),
)

MAX_JSON_BYTES = 262_144


class ValidationError(ValueError):
    """Erro estruturado de validação do contrato v1."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Chave JSON duplicada: {k!r}")
        out[k] = v
    return out


def _reject_constant(token: str) -> Any:
    raise ValueError(f"Constante JSON não permitida: {token!r}")


def loads_strict(raw: str) -> Any:
    """Carrega JSON rejeitando chaves duplicadas, NaN/Infinity e tamanho excessivo."""
    if not isinstance(raw, str):
        raise ValidationError(["Entrada deve ser string JSON."])
    if len(raw.encode("utf-8")) > MAX_JSON_BYTES:
        raise ValidationError(["Payload JSON excede o limite de 256 KiB."])
    try:
        return json.loads(
            raw,
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except ValueError as exc:
        raise ValidationError([str(exc)]) from exc


def canonical_sha256(obj: Any) -> str:
    """Calcula SHA-256 canônico (chaves ordenadas, ASCII, sem NaN)."""
    encoded = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def _is_int(v: Any) -> bool:
    return type(v) is int


def _is_number(v: Any) -> bool:
    return type(v) in (int, float) and v == v and v not in (float("inf"), float("-inf"))


def _parse_utc(value: Any, field: str, errors: list[str]) -> datetime | None:
    if not isinstance(value, str) or not RE_UTC_ISO.fullmatch(value):
        errors.append(f"{field}: deve ser timestamp ISO-8601 em UTC (Z ou +00:00).")
        return None
    try:
        norm = value[:-1] + "+00:00" if value.endswith("Z") else value
        dt = datetime.fromisoformat(norm)
        if dt.tzinfo is None or dt.utcoffset() != timezone.utc.utcoffset(dt):
            errors.append(f"{field}: fuso horário deve ser UTC.")
            return None
        return dt
    except ValueError:
        errors.append(f"{field}: data/hora UTC inválida.")
        return None


def scan_forbidden(obj: Any, path: str = "$", errors: list[str] | None = None) -> list[str]:
    """Varre recursivamente chaves e strings proibidas (segredos, SQLite, extratos, dados reais)."""
    errs = errors if errors is not None else []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_lower = str(k).lower()
            cur = f"{path}.{k}"
            for tok in FORBIDDEN_KEY_TOKENS:
                if tok == key_lower or f"_{tok}" in key_lower or f"{tok}_" in key_lower:
                    errs.append(f"{cur}: chave proibida ({tok}).")
                    break
            scan_forbidden(v, cur, errs)
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            scan_forbidden(item, f"{path}[{idx}]", errs)
    elif isinstance(obj, str):
        for label, pat in FORBIDDEN_VALUE_PATTERNS:
            if pat.search(obj):
                errs.append(f"{path}: valor proibido detectado ({label}).")
    return errs


def _check_allowed_keys(obj: Any, required: set[str], optional: set[str], path: str, errors: list[str]) -> bool:
    if not isinstance(obj, dict):
        errors.append(f"{path}: esperado objeto JSON.")
        return False
    keys = set(obj.keys())
    missing = sorted(required - keys)
    extra = sorted(keys - (required | optional))
    if missing:
        errors.append(f"{path}: campos obrigatórios ausentes: {missing}.")
    if extra:
        errors.append(f"{path}: campos extras não permitidos: {extra}.")
    return not missing and not extra


def validate_missao(doc: Any) -> list[str]:
    """Valida um documento contra general.missao.v1. Retorna lista de erros (vazia se válido)."""
    errors: list[str] = []
    scan_forbidden(doc, "$", errors)
    req = {
        "schema_version", "mission_id", "correlation_id", "member", "scope",
        "gates", "operation", "inputs_sha256", "budget", "issued_at_utc", "references",
    }
    opt = {"plugin_ref", "expires_at_utc", "notes"}
    if not isinstance(doc, dict):
        return errors + ["$: raiz deve ser um objeto JSON."]
    _check_allowed_keys(doc, req, opt, "$", errors)

    if doc.get("schema_version") != SCHEMA_VERSION_MISSAO:
        errors.append(f"$.schema_version: esperado {SCHEMA_VERSION_MISSAO!r}.")
    for f in ("mission_id", "correlation_id", "operation"):
        v = doc.get(f)
        if not isinstance(v, str) or not RE_IDENT.fullmatch(v):
            errors.append(f"$.{f}: identificador sanitizado inválido.")
    if doc.get("member") not in CANONICAL_MEMBERS:
        errors.append("$.member: integrante fora da lista canônica.")
    pref = doc.get("plugin_ref")
    if pref is not None and pref not in CANONICAL_PLUGINS:
        errors.append("$.plugin_ref: plugin fora da lista registrada.")
    if doc.get("scope") != "LAB_ONLY":
        errors.append("$.scope: deve ser 'LAB_ONLY'.")
    inp = doc.get("inputs_sha256")
    if not isinstance(inp, str) or not RE_SHA256.fullmatch(inp):
        errors.append("$.inputs_sha256: esperado SHA-256 hex minúsculo de 64 chars.")

    gates = doc.get("gates")
    if _check_allowed_keys(gates, {"OPERATIONAL_GO", "WRITE_ESCOLAR", "actor_plugin_grant", "allow_external_api", "allow_paid_calls"}, set(), "$.gates", errors):
        if gates["OPERATIONAL_GO"] is not False:
            errors.append("$.gates.OPERATIONAL_GO: deve ser false em LAB_ONLY.")
        if gates["WRITE_ESCOLAR"] != "NO_GO":
            errors.append("$.gates.WRITE_ESCOLAR: deve ser 'NO_GO'.")
        for bf in ("actor_plugin_grant", "allow_external_api", "allow_paid_calls"):
            if type(gates[bf]) is not bool:
                errors.append(f"$.gates.{bf}: deve ser booleano.")

    budget = doc.get("budget")
    if _check_allowed_keys(budget, {"currency", "max_paid_usd", "max_provider_calls"}, set(), "$.budget", errors):
        if budget["currency"] != "USD":
            errors.append("$.budget.currency: deve ser 'USD'.")
        if not _is_number(budget["max_paid_usd"]) or budget["max_paid_usd"] < 0:
            errors.append("$.budget.max_paid_usd: deve ser número >= 0.")
        if not _is_int(budget["max_provider_calls"]) or budget["max_provider_calls"] < 0:
            errors.append("$.budget.max_provider_calls: deve ser inteiro >= 0.")

    issued = _parse_utc(doc.get("issued_at_utc"), "$.issued_at_utc", errors)
    if doc.get("expires_at_utc") is not None:
        expires = _parse_utc(doc.get("expires_at_utc"), "$.expires_at_utc", errors)
        if issued and expires and expires < issued:
            errors.append("$.expires_at_utc: não pode ser anterior a issued_at_utc.")

    refs = doc.get("references")
    ref_opt = {
        "github_issue", "linear_issue", "workflow_ref",
        "source_commit_sha", "source_package_sha256", "workflow_sha256",
    }
    if _check_allowed_keys(refs, set(), ref_opt, "$.references", errors):
        if refs.get("linear_issue") is not None:
            if not isinstance(refs["linear_issue"], str) or not RE_LINEAR.fullmatch(refs["linear_issue"]):
                errors.append("$.references.linear_issue: formato inválido (ex.: GEN-26).")
        if refs.get("source_commit_sha") is not None:
            if not isinstance(refs["source_commit_sha"], str) or not RE_COMMIT.fullmatch(refs["source_commit_sha"]):
                errors.append("$.references.source_commit_sha: esperado SHA-1 hex de 40 chars.")
        for df in ("source_package_sha256", "workflow_sha256"):
            if refs.get(df) is not None:
                if not isinstance(refs[df], str) or not RE_SHA256.fullmatch(refs[df]):
                    errors.append(f"$.references.{df}: esperado SHA-256 hex de 64 chars.")

    notes = doc.get("notes")
    if notes is not None and (not isinstance(notes, str) or len(notes) > 500):
        errors.append("$.notes: deve ser string de até 500 caracteres ou null.")
    return errors


def validate_recibo(doc: Any) -> list[str]:
    """Valida um documento contra general.recibo.v1. Retorna lista de erros (vazia se válido)."""
    errors: list[str] = []
    scan_forbidden(doc, "$", errors)
    req = {
        "schema_version", "receipt_id", "mission_id", "member", "scope", "gates",
        "verdict", "stop_reason", "inputs_sha256", "budget", "timestamps",
        "run", "evidence_digests", "reviewer", "source_format", "summary",
    }
    opt = {"members_completed"}
    if not isinstance(doc, dict):
        return errors + ["$: raiz deve ser um objeto JSON."]
    _check_allowed_keys(doc, req, opt, "$", errors)

    if doc.get("schema_version") != SCHEMA_VERSION_RECIBO:
        errors.append(f"$.schema_version: esperado {SCHEMA_VERSION_RECIBO!r}.")
    for f in ("receipt_id", "mission_id"):
        v = doc.get(f)
        if not isinstance(v, str) or not RE_IDENT.fullmatch(v):
            errors.append(f"$.{f}: identificador sanitizado inválido.")
    member = doc.get("member")
    if member not in RECEIPT_MEMBERS:
        errors.append("$.member: integrante fora da lista canônica.")
    mc = doc.get("members_completed")
    if mc is not None:
        if not isinstance(mc, list) or len(mc) != len(set(mc)) or not all(m in CANONICAL_MEMBERS for m in mc):
            errors.append("$.members_completed: deve ser lista única de integrantes canônicos.")
    if doc.get("scope") != "LAB_ONLY":
        errors.append("$.scope: deve ser 'LAB_ONLY'.")

    gates = doc.get("gates")
    if _check_allowed_keys(gates, {"OPERATIONAL_GO", "WRITE_ESCOLAR", "actor_plugin_grant", "semantic_learning_proven"}, set(), "$.gates", errors):
        if gates["OPERATIONAL_GO"] is not False:
            errors.append("$.gates.OPERATIONAL_GO: deve ser false em LAB_ONLY.")
        if gates["WRITE_ESCOLAR"] != "NO_GO":
            errors.append("$.gates.WRITE_ESCOLAR: deve ser 'NO_GO'.")
        for bf in ("actor_plugin_grant", "semantic_learning_proven"):
            if type(gates[bf]) is not bool:
                errors.append(f"$.gates.{bf}: deve ser booleano.")

    verdict = doc.get("verdict")
    stop_reason = doc.get("stop_reason")
    if verdict not in VERDICTS:
        errors.append("$.verdict: valor fora do enum permitido.")
    else:
        if verdict in STOP_VERDICTS:
            if not isinstance(stop_reason, str) or not RE_STOP_REASON.fullmatch(stop_reason):
                errors.append("$.stop_reason: obrigatório em formato código sanitizado para STOP/UNCERTAIN/BLOCKED.")
        elif stop_reason is not None:
            errors.append("$.stop_reason: deve ser null quando verdict for PASS ou OBSERVATION_ONLY.")

    inp = doc.get("inputs_sha256")
    if not isinstance(inp, str) or not RE_SHA256.fullmatch(inp):
        errors.append("$.inputs_sha256: esperado SHA-256 hex minúsculo de 64 chars.")

    budget = doc.get("budget")
    if _check_allowed_keys(budget, {"currency", "paid_usd", "provider_calls"}, {"cost_micro_usd"}, "$.budget", errors):
        if budget["currency"] != "USD":
            errors.append("$.budget.currency: deve ser 'USD'.")
        if not _is_number(budget["paid_usd"]) or budget["paid_usd"] < 0:
            errors.append("$.budget.paid_usd: deve ser número >= 0.")
        if not _is_int(budget["provider_calls"]) or budget["provider_calls"] < 0:
            errors.append("$.budget.provider_calls: deve ser inteiro >= 0.")
        cmu = budget.get("cost_micro_usd")
        if cmu is not None and (not _is_int(cmu) or cmu < 0):
            errors.append("$.budget.cost_micro_usd: deve ser inteiro >= 0 ou null.")

    ts = doc.get("timestamps")
    if _check_allowed_keys(ts, {"started_at_utc", "finished_at_utc", "recorded_at_utc"}, set(), "$.timestamps", errors):
        dt_s = _parse_utc(ts["started_at_utc"], "$.timestamps.started_at_utc", errors)
        dt_f = _parse_utc(ts["finished_at_utc"], "$.timestamps.finished_at_utc", errors)
        _parse_utc(ts["recorded_at_utc"], "$.timestamps.recorded_at_utc", errors)
        if dt_s and dt_f and dt_f < dt_s:
            errors.append("$.timestamps.finished_at_utc: anterior a started_at_utc.")

    run = doc.get("run")
    if _check_allowed_keys(run, {"run_url", "run_id", "job_id", "attempt", "commit_sha", "runner"}, set(), "$.run", errors):
        if run["run_url"] is not None:
            if not isinstance(run["run_url"], str) or not RE_RUN_URL.fullmatch(run["run_url"]):
                errors.append("$.run.run_url: URL fora do padrão oficial de general-comandante.")
        for intf in ("run_id", "job_id", "attempt"):
            if run[intf] is not None and (not _is_int(run[intf]) or run[intf] < 1):
                errors.append(f"$.run.{intf}: deve ser inteiro >= 1 ou null.")
        if run["commit_sha"] is not None:
            if not isinstance(run["commit_sha"], str) or not RE_COMMIT.fullmatch(run["commit_sha"]):
                errors.append("$.run.commit_sha: esperado SHA-1 hex de 40 chars ou null.")
        if run["runner"] is not None and (not isinstance(run["runner"], str) or len(run["runner"]) > 100):
            errors.append("$.run.runner: deve ser string <= 100 chars ou null.")

    digests = doc.get("evidence_digests")
    if not isinstance(digests, dict) or len(digests) < 1:
        errors.append("$.evidence_digests: deve ser objeto não vazio com digests *_sha256.")
    else:
        for dk, dv in digests.items():
            if not isinstance(dk, str) or not RE_DIGEST_KEY.fullmatch(dk):
                errors.append(f"$.evidence_digests.{dk}: chave deve terminar em _sha256.")
            if not isinstance(dv, str) or not RE_SHA256.fullmatch(dv):
                errors.append(f"$.evidence_digests.{dk}: valor deve ser SHA-256 hex de 64 chars.")

    rev = doc.get("reviewer")
    if _check_allowed_keys(rev, {"reviewed", "independent", "reviewer_id", "review_ref", "review_sha256"}, set(), "$.reviewer", errors):
        for bf in ("reviewed", "independent"):
            if type(rev[bf]) is not bool:
                errors.append(f"$.reviewer.{bf}: deve ser booleano.")
        if rev["reviewer_id"] is not None and (not isinstance(rev["reviewer_id"], str) or len(rev["reviewer_id"]) > 120):
            errors.append("$.reviewer.reviewer_id: inválido.")
        if rev["review_ref"] is not None and (not isinstance(rev["review_ref"], str) or len(rev["review_ref"]) > 240):
            errors.append("$.reviewer.review_ref: inválido.")
        if rev["review_sha256"] is not None:
            if not isinstance(rev["review_sha256"], str) or not RE_SHA256.fullmatch(rev["review_sha256"]):
                errors.append("$.reviewer.review_sha256: esperado SHA-256 hex de 64 chars ou null.")

    if doc.get("source_format") not in SOURCE_FORMATS:
        errors.append("$.source_format: formato de origem desconhecido.")
    summary = doc.get("summary")
    if not isinstance(summary, str) or not (1 <= len(summary) <= 500):
        errors.append("$.summary: deve ser string entre 1 e 500 caracteres.")
    return errors


def assert_valid(kind: str, doc: Any) -> None:
    """Lança ValidationError se o documento não atender ao schema v1."""
    if kind == "missao":
        errs = validate_missao(doc)
    elif kind == "recibo":
        errs = validate_recibo(doc)
    else:
        raise ValidationError([f"Tipo desconhecido: {kind!r}"])
    if errs:
        raise ValidationError(errs)


# ---------------------------------------------------------------------------
# Adaptadores puros (sem reescrever código legado)
# ---------------------------------------------------------------------------

def adapt_g4_pilot_or_ring6(
    raw: dict[str, Any],
    *,
    mission_id: str,
    receipt_id: str,
    started_at_utc: str,
    finished_at_utc: str,
    recorded_at_utc: str | None = None,
    run_url: str | None = None,
    run_id: int | None = None,
    job_id: int | None = None,
    attempt: int | None = 1,
    commit_sha: str | None = None,
    runner: str | None = "GENERAL-LAB-WINDOWS",
    inputs_sha256: str | None = None,
    independent_review: bool = False,
    review_ref: str | None = None,
    reviewer_id: str | None = None,
) -> dict[str, Any]:
    """Adapta recibo JSON de G4 PILOT2 ou G4 RING6 (role/batch) para general.recibo.v1."""
    status = str(raw.get("status", ""))
    if status == "G4_FORRAGEIRAS_PILOT2_NATIVE_MATCH":
        source_format = "g4_pilot2"
        member = str(raw.get("role", "forrageiras"))
        members_completed = None
        verdict, stop_reason = "PASS", None
    elif status == "G4_RING6_ROLE_NATIVE_MATCH":
        source_format = "g4_ring6_role"
        member = str(raw["role"])
        members_completed = None
        verdict, stop_reason = "PASS", None
    elif status == "G4_RING6_BATCH_NATIVE_MATCH":
        source_format = "g4_ring6_batch"
        member = "colonia_batch"
        members_completed = list(raw.get("completed_roles", []))
        verdict, stop_reason = "PASS", None
    else:
        source_format = "g4_ring6_role" if "role" in raw else "g4_ring6_batch"
        member = str(raw.get("role", "colonia_batch"))
        members_completed = list(raw["completed_roles"]) if "completed_roles" in raw else None
        verdict = "STOP"
        stop_reason = re.sub(r"[^A-Z0-9_.:-]", "_", status.upper()) or "G4_UNKNOWN_STOP"

    digests: dict[str, str] = {}
    for k in (
        "before_snapshot_sha256",
        "final_snapshot_sha256",
        "raw_sha256",
        "normalized_sha256",
        "journal_identity_sha256",
        "journal_chain_sha256",
        "approval_transport_sha256",
    ):
        v = raw.get(k)
        if isinstance(v, str) and RE_SHA256.fullmatch(v):
            digests[k] = v
    if not digests:
        digests["payload_sha256"] = canonical_sha256(raw)

    computed_inputs = inputs_sha256 or canonical_sha256({
        "mission_id": mission_id,
        "member": member,
        "operation": raw.get("operation"),
        "municipality": raw.get("municipality"),
        "completed_roles": members_completed,
    })

    recibo: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION_RECIBO,
        "receipt_id": receipt_id,
        "mission_id": mission_id,
        "member": member,
        "scope": "LAB_ONLY",
        "gates": {
            "OPERATIONAL_GO": bool(raw.get("operational_go", False)),
            "WRITE_ESCOLAR": "NO_GO",
            "actor_plugin_grant": bool(raw.get("actor_plugin_grant", False)),
            "semantic_learning_proven": bool(raw.get("semantic_learning_proven", False)),
        },
        "verdict": verdict,
        "stop_reason": stop_reason,
        "inputs_sha256": computed_inputs,
        "budget": {
            "currency": "USD",
            "paid_usd": float(raw.get("paid_usd", 0)),
            "provider_calls": int(raw.get("provider_calls", 0)),
            "cost_micro_usd": 0 if float(raw.get("paid_usd", 0)) == 0 else None,
        },
        "timestamps": {
            "started_at_utc": started_at_utc,
            "finished_at_utc": finished_at_utc,
            "recorded_at_utc": recorded_at_utc or finished_at_utc,
        },
        "run": {
            "run_url": run_url,
            "run_id": run_id,
            "job_id": job_id,
            "attempt": attempt,
            "commit_sha": commit_sha,
            "runner": runner,
        },
        "evidence_digests": digests,
        "reviewer": {
            "reviewed": bool(independent_review or raw.get("review_sha256")),
            "independent": bool(independent_review),
            "reviewer_id": reviewer_id,
            "review_ref": review_ref,
            "review_sha256": raw.get("review_sha256"),
        },
        "source_format": source_format,
        "summary": (
            f"{status}: member={member}, public_gets={raw.get('actual_public_get_calls', 0)}, "
            f"broker_receipts_new={raw.get('broker_receipts_new', 0)}, paid_usd={raw.get('paid_usd', 0)}"
        ),
    }
    if members_completed is not None:
        recibo["members_completed"] = members_completed
    assert_valid("recibo", recibo)
    return recibo


def adapt_micelio_fontes_observation(
    raw: dict[str, Any],
    *,
    member: str = "micelio",
    recorded_at_utc: str | None = None,
) -> dict[str, Any]:
    """Adapta recibo general.fontes.observation.v1 para general.recibo.v1."""
    if raw.get("schema") != "general.fontes.observation.v1":
        raise ValidationError(["Formato esperado: general.fontes.observation.v1."])
    mission_id = str(raw["mission"])
    observations = raw.get("observations", [])
    if not isinstance(observations, list) or not observations:
        raise ValidationError(["Recibo Micélio sem observações."])

    obs_times = [str(o["observed_at"]) for o in observations if isinstance(o, dict) and o.get("observed_at")]
    started = min(obs_times)
    finished = max(obs_times)

    digests: dict[str, str] = {
        "receipt_canonical_sha256": canonical_sha256(raw),
    }
    for idx, obs in enumerate(observations, start=1):
        rep = obs.get("reported_sha256")
        if isinstance(rep, str) and RE_SHA256.fullmatch(rep):
            digests[f"obs{idx}_reported_sha256"] = rep

    inputs_digest = canonical_sha256([
        {"tool": o.get("tool"), "source": o.get("source")} for o in observations
    ])

    recibo = {
        "schema_version": SCHEMA_VERSION_RECIBO,
        "receipt_id": f"{mission_id}:obs-v1",
        "mission_id": mission_id,
        "member": member,
        "scope": "LAB_ONLY",
        "gates": {
            "OPERATIONAL_GO": False,
            "WRITE_ESCOLAR": "NO_GO",
            "actor_plugin_grant": False,
            "semantic_learning_proven": False,
        },
        "verdict": "OBSERVATION_ONLY",
        "stop_reason": None,
        "inputs_sha256": inputs_digest,
        "budget": {
            "currency": "USD",
            "paid_usd": 0.0,
            "provider_calls": int(raw.get("paid_model_calls", 0)),
            "cost_micro_usd": 0,
        },
        "timestamps": {
            "started_at_utc": started,
            "finished_at_utc": finished,
            "recorded_at_utc": recorded_at_utc or finished,
        },
        "run": {
            "run_url": None,
            "run_id": None,
            "job_id": None,
            "attempt": None,
            "commit_sha": None,
            "runner": str(raw.get("executor") or "OBSERVATION_LOCAL"),
        },
        "evidence_digests": digests,
        "reviewer": {
            "reviewed": bool(raw.get("independent_review", False)),
            "independent": bool(raw.get("independent_review", False)),
            "reviewer_id": None,
            "review_ref": None,
            "review_sha256": None,
        },
        "source_format": "micelio_fontes_observation_v1",
        "summary": (
            f"Observação {mission_id} ({raw.get('classification', 'UNVERIFIED')}): "
            f"{len(observations)} fonte(s), bound={raw.get('bound', False)}, paid_model_calls={raw.get('paid_model_calls', 0)}"
        ),
    }
    assert_valid("recibo", recibo)
    return recibo


def adapt_fontes44_local(
    raw: dict[str, Any],
    *,
    member: str = "forrageiras",
    recorded_at_utc: str | None = None,
) -> dict[str, Any]:
    """Adapta um item de recibo de docs/missoes/RECIBOS-FONTES44.json para general.recibo.v1."""
    entry = raw["recibo"] if isinstance(raw.get("recibo"), dict) else raw
    mission_id = str(entry["missao"])
    operacao = str(entry["operacao"])
    ok = entry.get("status") == "OK"
    verdict = "PASS" if ok else "STOP"
    stop_reason = None if ok else f"FONTES44_{str(entry.get('status', 'ERR')).upper()}"
    paid = 0.0 if entry.get("custo_usd") is None else float(entry["custo_usd"])

    digests: dict[str, str] = {
        "resultado_sha256": str(entry["resultado_sha256"]),
        "recibo_sha256": str(entry["recibo_sha256"]),
    }
    for idx, f in enumerate(entry.get("fontes", []), start=1):
        if isinstance(f, dict) and isinstance(f.get("sha256"), str) and RE_SHA256.fullmatch(f["sha256"]):
            digests[f"fonte{idx}_sha256"] = f["sha256"]

    recibo = {
        "schema_version": SCHEMA_VERSION_RECIBO,
        "receipt_id": f"{mission_id}:{operacao}",
        "mission_id": mission_id,
        "member": member,
        "scope": "LAB_ONLY",
        "gates": {
            "OPERATIONAL_GO": False,
            "WRITE_ESCOLAR": "NO_GO",
            "actor_plugin_grant": False,
            "semantic_learning_proven": False,
        },
        "verdict": verdict,
        "stop_reason": stop_reason,
        "inputs_sha256": str(entry["entrada_sha256"]),
        "budget": {
            "currency": "USD",
            "paid_usd": paid,
            "provider_calls": 0,
            "cost_micro_usd": int(round(paid * 1_000_000)),
        },
        "timestamps": {
            "started_at_utc": str(entry["utc"]),
            "finished_at_utc": str(entry["fim_utc"]),
            "recorded_at_utc": recorded_at_utc or str(entry["fim_utc"]),
        },
        "run": {
            "run_url": None,
            "run_id": None,
            "job_id": None,
            "attempt": None,
            "commit_sha": None,
            "runner": "FONTES44_LOCAL_PILOT",
        },
        "evidence_digests": digests,
        "reviewer": {
            "reviewed": False,
            "independent": False,
            "reviewer_id": None,
            "review_ref": None,
            "review_sha256": None,
        },
        "source_format": "fontes44_local_v1",
        "summary": f"Fontes44 {operacao} v{entry.get('versao', '0.1.0')}: status={entry.get('status')}, fontes={len(entry.get('fontes', []))}",
    }
    assert_valid("recibo", recibo)
    return recibo


def adapt_legacy_receipt26(
    local_id: str,
    raw: dict[str, Any],
    *,
    started_at_utc: str,
    finished_at_utc: str,
    recorded_at_utc: str | None = None,
    member: str = "engenharia",
) -> dict[str, Any]:
    """Adapta snapshot sanitizado de general_executor/legacy_receipts26.py (manual ou L4)."""
    is_manual = "request_sha256" in raw
    source_format = "legacy_receipts26_manual" if is_manual else "legacy_receipts26_l4"
    inputs_sha256 = str(raw["request_sha256"] if is_manual else raw["prompt_sha256"])
    cost_micro = int(raw["cost_micro_usd"])
    sanitized_core = {
        "local_id": local_id,
        "model": raw.get("model"),
        "input_tokens": raw.get("input_tokens"),
        "output_tokens": raw.get("output_tokens"),
        "cost_micro_usd": cost_micro,
        "inputs_sha256": inputs_sha256,
    }
    recibo = {
        "schema_version": SCHEMA_VERSION_RECIBO,
        "receipt_id": local_id,
        "mission_id": str(raw.get("mission") or local_id),
        "member": member,
        "scope": "LAB_ONLY",
        "gates": {
            "OPERATIONAL_GO": False,
            "WRITE_ESCOLAR": "NO_GO",
            "actor_plugin_grant": False,
            "semantic_learning_proven": False,
        },
        "verdict": "PASS",
        "stop_reason": None,
        "inputs_sha256": inputs_sha256,
        "budget": {
            "currency": "USD",
            "paid_usd": round(cost_micro / 1_000_000, 9),
            "provider_calls": 1,
            "cost_micro_usd": cost_micro,
        },
        "timestamps": {
            "started_at_utc": started_at_utc,
            "finished_at_utc": finished_at_utc,
            "recorded_at_utc": recorded_at_utc or finished_at_utc,
        },
        "run": {
            "run_url": None,
            "run_id": None,
            "job_id": None,
            "attempt": None,
            "commit_sha": None,
            "runner": "LEGACY_E26_SNAPSHOT",
        },
        "evidence_digests": {
            "legacy_core_sha256": canonical_sha256(sanitized_core),
        },
        "reviewer": {
            "reviewed": False,
            "independent": False,
            "reviewer_id": None,
            "review_ref": None,
            "review_sha256": None,
        },
        "source_format": source_format,
        "summary": f"Legacy E26 ({source_format}): model={raw.get('model')}, cost_micro_usd={cost_micro}",
    }
    assert_valid("recibo", recibo)
    return recibo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validador offline do contrato missão-recibo v1.")
    parser.add_argument("--kind", choices=("missao", "recibo"), help="Valida arquivo nativo v1.")
    parser.add_argument("--adapt", choices=("micelio_fontes", "fontes44"), help="Adapta e valida recibo legado.")
    parser.add_argument("path", type=Path, help="Caminho para o arquivo JSON.")
    args = parser.parse_args(argv)
    if bool(args.kind) == bool(args.adapt):
        parser.error("Informe exatamente um entre --kind e --adapt.")
    raw = loads_strict(args.path.read_text(encoding="utf-8"))
    try:
        if args.kind:
            assert_valid(args.kind, raw)
            print(json.dumps({"ok": True, "kind": args.kind, "path": str(args.path)}, ensure_ascii=False))
        elif args.adapt == "micelio_fontes":
            out = adapt_micelio_fontes_observation(raw)
            print(json.dumps({"ok": True, "adapted": out}, ensure_ascii=False, sort_keys=True))
        elif args.adapt == "fontes44":
            out = adapt_fontes44_local(raw)
            print(json.dumps({"ok": True, "adapted": out}, ensure_ascii=False, sort_keys=True))
        return 0
    except ValidationError as exc:
        print(json.dumps({"ok": False, "errors": exc.errors}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
