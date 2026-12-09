"""
DeepSeekAdapter — adaptador real para o MissionExecutor.
Usa apenas GENERAL_DEEPSEEK_API_KEY.
estimate_max_cost usa taxas de PICO oficiais (conservador).
Nunca inventa conteúdo se a chamada falhar.
Privacy gate bloqueia strings sensíveis no outbound.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

# Fontes: https://api-docs.deepseek.com/quick_start/pricing/ (pico)
# Valores em USD por 1M tokens — peak / cache-miss para reserva conservadora.
PRICING_PEAK = {
    "deepseek-v4-pro": {"input": 1.32, "output": 3.96},
    "deepseek-flash": {"input": 0.30, "output": 1.20},
    # aliases
    "deepseek-chat": {"input": 0.30, "output": 1.20},
}

API_URL = "https://api.deepseek.com/chat/completions"
DEFAULT_MODEL = "deepseek-v4-pro"

# Bloqueios de privacidade (minúsculas)
PRIVACY_BLOCKLIST = (
    "cpf",
    "hiv",
    "lamivudina",
    "dados_brutos",
    "holerite",
    "/mnt/data",
    "c:\\users",
    "coordia",
    "prontuario",
    "genotipo",
)


def _privacy_gate(text: str) -> str:
    low = text.lower()
    for s in PRIVACY_BLOCKLIST:
        if s in low:
            raise ValueError(f"OUTBOUND_PRIVACY_BLOCK:{s}")
    return text


class DeepSeekAdapter:
    name = "deepseek"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        timeout: int = 120,
    ):
        self.api_key = api_key or os.environ.get("GENERAL_DEEPSEEK_API_KEY", "")
        self.model = model
        self.timeout = timeout

    def estimate_max_cost(
        self, prompt_tokens: int, max_output_tokens: int
    ) -> Optional[float]:
        rates = PRICING_PEAK.get(self.model)
        if rates is None:
            # modelo desconhecido → bloqueia (custo desconhecido)
            return None
        # margem de 20% + arredondamento para cima em centavos
        raw = (
            prompt_tokens * rates["input"] + max_output_tokens * rates["output"]
        ) / 1_000_000.0
        return round(raw * 1.20 + 0.0001, 6)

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
                "error": "NO_GO_MISSING_GENERAL_DEEPSEEK_API_KEY",
            }

        body = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        try:
            payload = _privacy_gate(
                json.dumps(body, ensure_ascii=True, separators=(",", ":"))
            )
        except ValueError as exc:
            return {
                "ok": False,
                "content": None,
                "model": self.model,
                "usage": {},
                "cost_usd": None,
                "raw_id": None,
                "error": str(exc),
            }

        req = urllib.request.Request(
            API_URL,
            data=payload.encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read(500_000)
            data = json.loads(raw)
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            return {
                "ok": False,
                "content": None,
                "model": self.model,
                "usage": {},
                "cost_usd": None,
                "raw_id": None,
                "error": f"HTTP_{exc.code}:{err_body}",
            }
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            return {
                "ok": False,
                "content": None,
                "model": self.model,
                "usage": {},
                "cost_usd": None,
                "raw_id": None,
                "error": f"{type(exc).__name__}:{exc}",
            }

        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        content = message.get("content")
        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))

        rates = PRICING_PEAK.get(self.model)
        cost_usd = None
        if rates is not None:
            # Custo estimado com peak; se a API um dia devolver cost real, preferir.
            cost_usd = round(
                (prompt_tokens * rates["input"] + completion_tokens * rates["output"])
                / 1_000_000.0,
                6,
            )

        return {
            "ok": True,
            "content": content,
            "model": data.get("model") or self.model,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            },
            "cost_usd": cost_usd,
            "raw_id": data.get("id"),
            "error": None,
        }
