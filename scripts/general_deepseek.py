#!/usr/bin/env python3
"""GENERAL — cliente DeepSeek com orçamento mensal, recibo e sem retentativas cegas.

Uso:
  python scripts/general_deepseek.py --prompt "texto" [--max-tokens 512]
  python scripts/general_deepseek.py --prompt-file caminho.md [--max-tokens 1024]

A chave vem SOMENTE da variável de ambiente DEEPSEEK_API_KEY (secret do GitHub
Actions no repositório general-comandante). A chave nunca é impressa nem gravada.
Escopo exclusivo do GENERAL: não usar com dados, chaves ou fluxos do CoordIA.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

API_BASE = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"  # modelo padrão retornado por GET /models em 31/10/2026
TIMEOUT_S = 90
MAX_TOKENS_DEFAULT = 512
MAX_TOKENS_CEILING = 4096          # teto rígido por chamada
MAX_PROMPT_CHARS = 200_000         # ~50k tokens; protege contra envio acidental de acervo inteiro
MONTHLY_BUDGET_USD = float(os.environ.get("GENERAL_DEEPSEEK_MONTHLY_BUDGET_USD", "5.00"))
PER_RUN_CAP_USD = float(os.environ.get("GENERAL_DEEPSEEK_PER_RUN_CAP_USD", "0.25"))
MIN_BALANCE_USD = 0.50
LEDGER_PATH = Path(os.environ.get("GENERAL_DEEPSEEK_LEDGER", ".general_deepseek/ledger.jsonl"))
RECEIPT_DIR = Path(os.environ.get("GENERAL_DEEPSEEK_RECEIPT_DIR", ".general_deepseek/recibos"))

# Preços USD por 1M tokens (tabela de pico = estimativa conservadora).
# Fonte: https://api-docs.deepseek.com/quick_start/pricing (consultada em 31/10/2026).
PRICES = {
    "deepseek-flash": {"in_hit": 0.006, "in_miss": 0.30, "out": 1.20},
    "deepseek-v4-pro": {"in_hit": 0.044, "in_miss": 1.32, "out": 3.96},
}

BLOCKED_PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9]{20,}"), "possível chave de API no prompt"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "possível token GitHub no prompt"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "chave privada no prompt"),
    (re.compile(r"coordia", re.IGNORECASE), "conteúdo do CoordIA não pode ir pelo GENERAL"),
]


class GuardError(RuntimeError):
    """Bloqueio de segurança/orçamento: nenhuma chamada paga foi feita."""


def _key() -> str:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise GuardError("DEEPSEEK_API_KEY ausente")
    return key


def _http(method: str, path: str, key: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        API_BASE + path,
        data=data,
        method=method,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                 "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return json.loads(resp.read(2_000_000))
    except urllib.error.HTTPError as exc:  # sem retentativa: falha visível
        detail = exc.read(500).decode("utf-8", "replace")
        raise RuntimeError(f"DeepSeek HTTP {exc.code}: {detail}") from None


def price_table(model: str) -> dict:
    return PRICES.get(model, PRICES["deepseek-v4-pro"])  # desconhecido -> tabela mais cara


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int, cache_hit_tokens: int = 0) -> float:
    p = price_table(model)
    miss = max(prompt_tokens - cache_hit_tokens, 0)
    return round((cache_hit_tokens * p["in_hit"] + miss * p["in_miss"] + completion_tokens * p["out"]) / 1e6, 6)


def worst_case_cost(model: str, prompt_chars: int, max_tokens: int) -> float:
    # pior caso: 1 token por caractere de entrada (superestima) + max_tokens de saída
    return estimate_cost(model, prompt_chars + 64, max_tokens)


def month_spent(ledger: Path = None, month: str | None = None) -> float:
    ledger = ledger or LEDGER_PATH
    month = month or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m")
    if not ledger.exists():
        return 0.0
    total = 0.0
    for line in ledger.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if str(rec.get("timestamp_utc", "")).startswith(month):
            total += float(rec.get("estimated_cost_usd", 0))
    return round(total, 6)


def check_prompt(prompt: str) -> None:
    if not prompt.strip():
        raise GuardError("prompt vazio")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise GuardError(f"prompt acima de {MAX_PROMPT_CHARS} caracteres")
    for pattern, reason in BLOCKED_PATTERNS:
        if pattern.search(prompt):
            raise GuardError(f"bloqueado: {reason}")


def balance_usd(key: str) -> float:
    info = _http("GET", "/user/balance", key)
    if not info.get("is_available", False):
        raise GuardError("conta DeepSeek indisponível (is_available=false)")
    for b in info.get("balance_infos", []):
        if b.get("currency") == "USD":
            return float(b.get("total_balance", 0))
    raise GuardError("saldo em USD não encontrado")


def run(prompt: str, max_tokens: int = MAX_TOKENS_DEFAULT, model: str = DEFAULT_MODEL,
        system: str | None = None, thinking: bool = False) -> dict:
    if not 1 <= max_tokens <= MAX_TOKENS_CEILING:
        raise GuardError(f"max_tokens deve estar entre 1 e {MAX_TOKENS_CEILING}")
    check_prompt(prompt)
    key = _key()

    worst = worst_case_cost(model, len(prompt) + len(system or ""), max_tokens)
    if worst > PER_RUN_CAP_USD:
        raise GuardError(f"custo máximo estimado US$ {worst:.4f} > teto por execução US$ {PER_RUN_CAP_USD:.2f}")
    spent = month_spent()
    if spent + worst > MONTHLY_BUDGET_USD:
        raise GuardError(f"orçamento mensal: gasto US$ {spent:.4f} + pior caso US$ {worst:.4f} > US$ {MONTHLY_BUDGET_USD:.2f}")

    before = balance_usd(key)  # verificação de saldo antes da chamada paga
    if before < max(MIN_BALANCE_USD, worst):
        raise GuardError(f"saldo insuficiente: US$ {before:.2f}")

    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "stream": False,
            "thinking": {"type": "enabled" if thinking else "disabled"}}
    reply = _http("POST", "/chat/completions", key, body)  # uma única tentativa

    usage = reply.get("usage", {}) or {}
    pt, ct = int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
    hit = int(usage.get("prompt_cache_hit_tokens", 0))
    choice = (reply.get("choices") or [{}])[0]
    text = (choice.get("message") or {}).get("content") or ""
    receipt = {
        "sistema": "GENERAL",
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "response_id": reply.get("id"),
        "model": reply.get("model", model),
        "finish_reason": choice.get("finish_reason"),
        "max_tokens": max_tokens,
        "prompt_tokens": pt,
        "prompt_cache_hit_tokens": hit,
        "completion_tokens": ct,
        "total_tokens": int(usage.get("total_tokens", pt + ct)),
        "estimated_cost_usd": estimate_cost(model, pt, ct, hit),
        "pricing_basis": "tabela de pico (conservadora)",
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "response_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "balance_before_usd": before,
        "month_spent_before_usd": spent,
        "monthly_budget_usd": MONTHLY_BUDGET_USD,
    }
    _persist(receipt)
    return {"text": text, "receipt": receipt}


def _persist(receipt: dict) -> None:
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(receipt, ensure_ascii=False) + "\n")
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    name = receipt["timestamp_utc"].replace(":", "") + ".json"
    (RECEIPT_DIR / name).write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="GENERAL — chamada DeepSeek com orçamento")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--prompt")
    src.add_argument("--prompt-file")
    ap.add_argument("--max-tokens", type=int, default=MAX_TOKENS_DEFAULT)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--thinking", action="store_true", help="ativa modo de raciocínio (gasta mais tokens)")
    ap.add_argument("--output", help="arquivo para salvar a resposta")
    args = ap.parse_args(argv)
    prompt = args.prompt if args.prompt is not None else Path(args.prompt_file).read_text(encoding="utf-8")
    try:
        result = run(prompt, args.max_tokens, args.model, thinking=args.thinking)
    except GuardError as exc:
        print(f"GENERAL_DEEPSEEK_BLOQUEADO: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # erro de rede/API: sem retentativa automática
        print(f"GENERAL_DEEPSEEK_ERRO: {exc}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(result["text"], encoding="utf-8")
    print("=== RESPOSTA ===")
    print(result["text"])
    print("=== RECIBO ===")
    print(json.dumps(result["receipt"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
