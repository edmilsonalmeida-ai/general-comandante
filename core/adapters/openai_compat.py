"""
OpenAI-compatible adapter (GPT / proxies).
Preços de referência conservadores (podem ser sobrescritos):
  gpt-4o-mini: input $0.15 / 1M, output $0.60 / 1M
  gpt-4o:      input $2.50 / 1M, output $10.00 / 1M
Se o modelo não estiver na tabela, estimate_max_cost retorna None → bloqueio.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional


PRICES = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4.1-mini": {"input": 0.40, "output": 1.60},
    "gpt-4.1": {"input": 2.00, "output": 8.00},
}

DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_BASE = "https://api.openai.com/v1/chat/completions"


class OpenAICompatAdapter:
    name = "openai"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        base_url: Optional[str] = None,
    ):
        self.api_key = (
            api_key
            or os.environ.get("GENERAL_OPENAI_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
            or os.environ.get("HORUS_OPENAI_API_KEY")
        )
        self.model = model
        self.base_url = base_url or os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE

    def estimate_max_cost(self, prompt_tokens: int, max_output_tokens: int) -> Optional[float]:
        price = PRICES.get(self.model)
        if not price:
            return None
        cost_in = (max(prompt_tokens, 0) / 1_000_000.0) * price["input"]
        cost_out = (max(max_output_tokens, 0) / 1_000_000.0) * price["output"]
        return round((cost_in + cost_out) * 1.10, 6)

    def call(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 1024,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        if not self.api_key:
            return {
                "ok": False,
                "content": None,
                "model": self.model,
                "usage": {},
                "cost_usd": None,
                "raw_id": None,
                "error": "OPENAI_API_KEY_MISSING",
            }
        if self.model not in PRICES:
            return {
                "ok": False,
                "content": None,
                "model": self.model,
                "usage": {},
                "cost_usd": None,
                "raw_id": None,
                "error": "MODEL_PRICE_UNKNOWN",
            }

        body = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            self.base_url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")[:500]
            return {
                "ok": False,
                "content": None,
                "model": self.model,
                "usage": {},
                "cost_usd": None,
                "raw_id": None,
                "error": f"HTTP_{e.code}:{err_body}",
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "content": None,
                "model": self.model,
                "usage": {},
                "cost_usd": None,
                "raw_id": None,
                "error": f"{type(exc).__name__}:{exc}",
            }

        usage = payload.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        price = PRICES[self.model]
        cost = (prompt_tokens / 1_000_000.0) * price["input"] + (
            completion_tokens / 1_000_000.0
        ) * price["output"]

        choices = payload.get("choices") or []
        content = None
        if choices:
            content = (choices[0].get("message") or {}).get("content")

        return {
            "ok": True,
            "content": content,
            "model": payload.get("model") or self.model,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": int(usage.get("total_tokens") or (prompt_tokens + completion_tokens)),
            },
            "cost_usd": round(cost, 6),
            "raw_id": payload.get("id"),
            "error": None,
        }
