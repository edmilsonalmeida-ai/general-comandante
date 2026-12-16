"""
DeepSeekAdapter — chamada real com custo determinístico.
Preços peak oficiais (api-docs.deepseek.com, referência 2026-12):
  deepseek-v4-pro: input miss $1.32 / 1M, output $3.96 / 1M
  deepseek-flash:  input miss $0.30 / 1M, output $1.20 / 1M
Usa sempre o pico (conservador) para reserva.
Nunca inventa conteúdo se a API falhar.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional


# USD per 1M tokens — peak, cache miss (conservador)
PRICES = {
    "deepseek-v4-pro": {"input": 1.32, "output": 3.96},
    "deepseek-flash": {"input": 0.30, "output": 1.20},
    # aliases legados
    "deepseek-chat": {"input": 0.30, "output": 1.20},
}

DEFAULT_MODEL = "deepseek-flash"
API_URL = "https://api.deepseek.com/chat/completions"


class DeepSeekAdapter:
    name = "deepseek"

    def __init__(self, api_key: Optional[str] = None, model: str = DEFAULT_MODEL):
        self.api_key = api_key or os.environ.get("GENERAL_DEEPSEEK_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
        self.model = model if model in PRICES else DEFAULT_MODEL

    def estimate_max_cost(self, prompt_tokens: int, max_output_tokens: int) -> Optional[float]:
        price = PRICES.get(self.model)
        if not price:
            return None
        # Reserva conservadora: assume cache miss + 100% dos max_output_tokens
        cost_in = (max(prompt_tokens, 0) / 1_000_000.0) * price["input"]
        cost_out = (max(max_output_tokens, 0) / 1_000_000.0) * price["output"]
        # margem de 10% por arredondamento / overhead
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
                "error": "DEEPSEEK_API_KEY_MISSING",
            }

        body = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            API_URL,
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
