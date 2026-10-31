import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

P = Path(__file__).resolve().parents[1] / "scripts" / "general_deepseek.py"
spec = importlib.util.spec_from_file_location("general_deepseek", P)
gd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gd)


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


BALANCE = {"is_available": True, "balance_infos": [{"currency": "USD", "total_balance": "9.97"}]}
CHAT = {"id": "resp-teste", "model": "deepseek-flash",
        "choices": [{"message": {"content": "DeepSeek ativo no GENERAL."}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28}}


class TestGeneralDeepSeek(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [
            mock.patch.object(gd, "LEDGER_PATH", Path(self.tmp.name) / "ledger.jsonl"),
            mock.patch.object(gd, "RECEIPT_DIR", Path(self.tmp.name) / "recibos"),
            mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "chave-falsa-de-teste"}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def _fake_urlopen(self, calls):
        def fake(req, timeout=None):
            calls.append((req.get_method(), req.full_url, req.data))
            self.assertIsNotNone(timeout)
            payload = BALANCE if req.full_url.endswith("/user/balance") else CHAT
            return FakeResp(json.dumps(payload).encode())
        return fake

    def test_chamada_mockada_gera_recibo_sem_chave(self):
        calls = []
        with mock.patch.object(gd.urllib.request, "urlopen", self._fake_urlopen(calls)):
            out = gd.run("Responda apenas: DeepSeek ativo no GENERAL.", max_tokens=32)
        self.assertEqual(out["text"], "DeepSeek ativo no GENERAL.")
        self.assertEqual([c[0] for c in calls], ["GET", "POST"])  # saldo antes, 1 chamada, sem retry
        body = json.loads(calls[1][2])
        self.assertEqual(body["max_tokens"], 32)
        r = out["receipt"]
        self.assertEqual(r["total_tokens"], 28)
        self.assertGreater(r["estimated_cost_usd"], 0)
        self.assertNotIn("chave-falsa", json.dumps(r))
        self.assertNotIn("DeepSeek ativo", json.dumps(r))  # recibo sem texto do prompt/resposta
        self.assertEqual(len(gd.LEDGER_PATH.read_text().splitlines()), 1)

    def test_teto_de_max_tokens(self):
        with self.assertRaises(gd.GuardError):
            gd.run("oi", max_tokens=gd.MAX_TOKENS_CEILING + 1)

    def test_orcamento_mensal_bloqueia_antes_da_rede(self):
        gd.LEDGER_PATH.write_text(json.dumps({"timestamp_utc": gd.dt.datetime.now(gd.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                              "estimated_cost_usd": 4.999}) + "\n")
        with mock.patch.object(gd.urllib.request, "urlopen", side_effect=AssertionError("rede não deveria ser chamada")):
            with self.assertRaises(gd.GuardError):
                gd.run("oi", max_tokens=4096)

    def test_bloqueios_de_privacidade(self):
        for txt in ("dados do CoordIA", "sk-" + "a" * 30, "-----BEGIN RSA PRIVATE KEY-----"):
            with self.subTest(txt=txt[:10]), self.assertRaises(gd.GuardError):
                gd.check_prompt(txt)

    def test_sem_chave_nao_chama_api(self):
        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}):
            with mock.patch.object(gd.urllib.request, "urlopen", side_effect=AssertionError("sem rede")):
                with self.assertRaises(gd.GuardError):
                    gd.run("oi", max_tokens=8)


if __name__ == "__main__":
    unittest.main()
