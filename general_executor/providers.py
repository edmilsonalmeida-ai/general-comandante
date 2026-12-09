"""Text-only LAB adapters. No tools, file uploads, redirects or paid retries."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_CEILING
import json
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from general_executor.executor import Blocked, Reply

RATES_REVIEWED = date(2026, 12, 9)
RATES_EXPIRE = date(2026, 12, 16)


@dataclass(frozen=True)
class Price:
    model: str
    accepted_models: tuple
    url: str
    max_input: int
    # USD per 1M tokens is numerically micro-USD per token.
    input_peak: Decimal
    output_peak: Decimal
    source: str

    def cost(self, prompt_tokens: int, output_tokens: int) -> int:
        return int((prompt_tokens * self.input_peak + output_tokens * self.output_peak)
                   .to_integral_value(rounding=ROUND_CEILING))


PRICES = {
    # GPT worst case: long context, cache writes and 10% regional premium.
    # Explicit Standard tier, not Fast. DeepSeek: peak, cache miss.
    "openai": Price("gpt-6-luna", ("gpt-6-luna",),
                    "https://api.openai.com/v1/chat/completions", 1_050_000,
                    Decimal("0.275"), Decimal("0.825"),
                    "https://developers.openai.com/api/docs/models/gpt-6-luna"),
    "deepseek": Price("deepseek-flash", ("deepseek-flash", "DeepSeek-V4.1-Flash-1017"),
                      "https://api.deepseek.com/chat/completions", 1_048_576,
                      Decimal("0.30"), Decimal("1.20"),
                      "https://api-docs.deepseek.com/quick_start/pricing/"),
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ChatAdapter:
    label = "provider"

    def __init__(self, provider, key, *, checked_on=None):
        day = checked_on or date.today()
        if provider not in PRICES or not key or not (RATES_REVIEWED <= day <= RATES_EXPIRE):
            raise Blocked("Credencial ou tabela oficial de preços não verificada.")
        self.provider, self._key = provider, key
        self.price = PRICES[provider]
        self.model, self.accepted_models = self.price.model, self.price.accepted_models
        self.opener = build_opener(NoRedirect())

    def reserve_ceiling(self, output_cap):
        if type(output_cap) is not int or not 1 <= output_cap <= 1024:
            raise Blocked("Limite de saída inválido.")
        return self.price.cost(self.price.max_input, output_cap)

    def charge(self, reply, output_cap):
        if (type(reply.input_tokens) is not int or type(reply.output_tokens) is not int
                or not 1 <= reply.input_tokens <= self.price.max_input
                or not 1 <= reply.output_tokens <= output_cap):
            raise Blocked("Uso ausente ou fora dos limites verificados.")
        # Upper-bound accounting. Final provider invoice may be lower.
        return self.price.cost(reply.input_tokens, reply.output_tokens)

    def call(self, system, prompt, output_cap):
        self.reserve_ceiling(output_cap)
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompt}],
            "stream": False,
        }
        if self.provider == "openai":
            payload.update(max_completion_tokens=output_cap, store=False,
                           service_tier="default", reasoning_effort="none")
        else:
            payload.update(max_tokens=output_cap, thinking={"type": "disabled"})
        req = Request(self.price.url, data=json.dumps(payload).encode(),
                      headers={"Authorization": "Bearer " + self._key,
                               "Content-Type": "application/json"}, method="POST")
        try:
            with self.opener.open(req, timeout=60) as f:
                raw = f.read(262_145)
            if len(raw) > 262_144:
                raise Blocked("Resposta do provedor acima do tamanho permitido.")
            doc = json.loads(raw)
            choice = doc["choices"][0]
            service = doc.get("service_tier")
            if self.provider == "openai" and service not in {None, "default", "standard"}:
                raise Blocked("Tarifa de serviço diferente da autorizada.")
            if choice["finish_reason"] != "stop" or choice["message"].get("tool_calls"):
                raise Blocked("Resposta incompleta ou acionamento de ferramenta inesperado.")
            fields = (doc["id"], doc["model"], choice["message"]["content"])
            if not all(isinstance(x, str) for x in fields):
                raise Blocked("Campos obrigatórios inválidos na resposta.")
            usage = doc["usage"]
            return Reply(*fields, usage["prompt_tokens"], usage["completion_tokens"])
        except (URLError, OSError, ValueError, KeyError, IndexError, TypeError):
            # Do not surface raw responses or HTTP headers (possibly sensitive).
            raise Blocked(f"Falha ou resposta sem recibo de {self.provider}; sem repetição automática.") from None
