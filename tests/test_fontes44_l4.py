import os
import unittest
from unittest.mock import Mock, patch

from general_executor.fontes44 import deepseek as d
from general_executor.fontes44.lote import CASOS, canon


class L4(unittest.TestCase):
    def setUp(self):
        self.answer = {
            "itens": {k: [v, "Justificativa de fixture"] for k, v in d.EXPECTED.items()}
        }
        self.reply = {
            "id": "fixture-only",
            "model": d.MODEL,
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": canon(self.answer).decode(),
                    },
                }
            ],
            "usage": {
                "prompt_tokens": 800,
                "completion_tokens": 600,
                "total_tokens": 1400,
            },
        }

    def test_controls(self):
        self.assertEqual(d.score(canon(self.answer))["acertos"], 14)
        for k in CASOS:
            self.answer["itens"][k][0] = "SIM"
        self.assertEqual(d.score(canon(self.answer))["acertos"], 7)

    def test_no_key_in_request(self):
        text = d.preparar()["messages"][0]["content"]
        self.assertNotIn(canon(d.EXPECTED).decode(), text)
        self.assertTrue(all(item in text for item in CASOS.values()))
        with self.assertRaises(ValueError):
            d.preparar("prompt arbitrário")

    def test_strict(self):
        for bad in (
            '{"itens":{},"itens":{}}',
            "null",
            "",
            "   ",
            '{"itens":{"a":NaN}}',
        ):
            with self.assertRaises(ValueError):
                d.score(bad)
        del self.answer["itens"]["T6"]
        with self.assertRaises(ValueError):
            d.score(canon(self.answer))

    def test_challenge(self):
        with self.assertRaises(ValueError):
            d.score(canon(self.answer), "ambiente")
        self.answer["controle"] = "Usar o polígono municipal e somar a área por classe."
        self.assertFalse(d.score(canon(self.answer), "ambiente")["homologado"])

    def test_usage(self):
        self.assertEqual(d.parse_api(canon(self.reply))[0]["acertos"], 14)
        self.reply["usage"]["total_tokens"] = 1
        with self.assertRaises(ValueError):
            d.parse_api(canon(self.reply))

    def test_truncated(self):
        self.reply["choices"][0]["finish_reason"] = "length"
        with self.assertRaises(ValueError):
            d.parse_api(canon(self.reply))

    @patch.dict(os.environ, {"GENERAL_DEEPSEEK_API_KEY": "fixture"})
    @patch.object(d, "_post")
    def test_budget(self, send):
        auth = Mock()
        auth.reserve_once.return_value = None
        with self.assertRaises(PermissionError):
            d.dispatch(auth)
        send.assert_not_called()
        auth.reserve_once.return_value = "ticket"
        send.side_effect = TimeoutError()
        with self.assertRaisesRegex(RuntimeError, "conciliar"):
            d.dispatch(auth)
        send.assert_called_once()
        auth.record_usage.assert_not_called()

    @patch.dict(os.environ, {"GENERAL_DEEPSEEK_API_KEY": "fixture"})
    @patch.object(d, "_post")
    def test_dispatch(self, send):
        auth = Mock()
        auth.reserve_once.return_value = "ticket"
        send.return_value = canon(self.reply)
        auth.record_usage.return_value = True
        receipt, _ = d.dispatch(auth)
        self.assertFalse(receipt["homologado"])
        self.assertIsNone(receipt["custo_usd"])
        self.assertEqual(auth.reserve_once.call_args.args[2], send.call_args.args[0])
