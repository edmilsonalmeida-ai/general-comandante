"""DeepSeek OpenAI-compatible client. Never logs the API key."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

DEFAULT_BASE = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"


class DeepSeekError(Exception):
    def __init__(self, code: str, detail: str = ""):
        self.code = code
        super().__init__(f"{code}:{detail}" if detail else code)


def _env_bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def gate_allows_call(*, domain: str) -> tuple[bool, str]:
    if domain == "GENERAL":
        if not _env_bool("GENERAL_MODEL_ENABLED", False) and not _env_bool(
            "SUPERLAB_DUAL_MODEL_ENABLED", False
        ):
            return False, "FLAG_OFF"
    elif domain == "COORDIA_LAB":
        if not _env_bool("SUPERLAB_MODEL_ENABLED", False) and not _env_bool(
            "SUPERLAB_DUAL_MODEL_ENABLED", False
        ):
            return False, "FLAG_OFF"
    elif domain == "OMEGA":
        if not _env_bool("OMEGA_MODEL_PRODUCTION_ENABLED", False):
            return False, "FLAG_OFF"
    else:
        return False, "UNKNOWN_DOMAIN"
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        return False, "KEY_ABSENT"
    return True, "OK"


def chat_completion(
    messages: list[dict[str, str]],
    *,
    domain: str,
    model: str | None = None,
    max_tokens: int = 1024,
    timeout_s: float = 60.0,
) -> dict[str, Any]:
    allowed, reason = gate_allows_call(domain=domain)
    if not allowed:
        return {
            "ok": False,
            "skip_reason": reason,
            "content": None,
            "model_calls": 0,
            "domain": domain,
        }
    key = os.environ["DEEPSEEK_API_KEY"].strip()
    base = os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_BASE).rstrip("/")
    model = model or os.environ.get("DEEPSEEK_MODEL", DEFAULT_MODEL)
    url = f"{base}/chat/completions"
    body = json.dumps(
        {"model": model, "messages": messages, "max_tokens": max_tokens, "stream": False}
    ).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise DeepSeekError("HTTP_ERROR", str(e.code)) from e
    except Exception as e:
        raise DeepSeekError("NETWORK_ERROR", type(e).__name__) from e
    content = data["choices"][0]["message"]["content"]
    return {
        "ok": True,
        "skip_reason": None,
        "content": content,
        "model_calls": 1,
        "model": model,
        "domain": domain,
        "usage": data.get("usage"),
    }
