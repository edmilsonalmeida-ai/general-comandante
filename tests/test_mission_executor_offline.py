"""
Testes offline do MissionExecutor + BudgetLedger.
Nenhuma chamada de rede. Nenhuma despesa.
Cobre: falha, orçamento, concorrência básica, retomada, respostas inválidas, indisponibilidade.
"""

import json
import tempfile
import threading
import unittest
from pathlib import Path

from core.budget.ledger import BudgetLedger
from core.mission.executor import MissionExecutor, StubAdapter, MissionStatus


class TestBudgetLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "ledger.json"
        self.ledger = BudgetLedger(ceiling_usd=2.0, path=self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_reserve_and_consume(self):
        r = self.ledger.reserve("deepseek", "deepseek-v4-pro", 0.15)
        self.assertTrue(r["ok"])
        cid = r["call_id"]
        snap = self.ledger.snapshot()
        self.assertAlmostEqual(snap["reserved_usd"], 0.15, places=4)
        c = self.ledger.consume(cid, 0.12)
        self.assertTrue(c["ok"])
        snap2 = self.ledger.snapshot()
        self.assertAlmostEqual(snap2["spent_usd"], 0.12, places=4)
        self.assertAlmostEqual(snap2["reserved_usd"], 0.0, places=4)

    def test_block_unknown_cost(self):
        r = self.ledger.reserve("gpt", "gpt-4o", 0)
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "max_cost_unknown_or_invalid")

    def test_block_insufficient(self):
        self.ledger.reserve("a", "m", 1.5)
        r = self.ledger.reserve("b", "m", 0.6)
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "insufficient_budget")

    def test_idempotent_reserve(self):
        r1 = self.ledger.reserve("ds", "m", 0.1, call_id="fixed-id")
        r2 = self.ledger.reserve("ds", "m", 0.1, call_id="fixed-id")
        self.assertTrue(r2.get("idempotent"))

    def test_release(self):
        r = self.ledger.reserve("ds", "m", 0.2)
        cid = r["call_id"]
        rel = self.ledger.release(cid)
        self.assertTrue(rel["ok"])
        self.assertAlmostEqual(self.ledger.snapshot()["reserved_usd"], 0.0, places=4)

    def test_persistence(self):
        self.ledger.reserve("ds", "m", 0.3)
        ledger2 = BudgetLedger(ceiling_usd=2.0, path=self.path)
        self.assertAlmostEqual(ledger2.snapshot()["reserved_usd"], 0.3, places=4)


class TestMissionExecutorOffline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.ledger = BudgetLedger(ceiling_usd=2.0, path=root / "ledger.json")
        self.executor = MissionExecutor(
            ledger=self.ledger,
            adapters={"stub": StubAdapter()},
            state_dir=root / "missions",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_receber_missao_lab(self):
        state = self.executor.receber_missao(
            "Missão de teste sintético offline",
            contexto={"caso": "sintetico-001"},
            allow_external=False,
        )
        self.assertEqual(state.status, MissionStatus.CONCLUIDA_LAB.value)
        self.assertIn("organizar", state.fases)
        self.assertIn("verificar", state.fases)
        self.assertTrue(state.fases["verificar"]["ok"])
        # Persistência
        loaded = self.executor.load(state.mission_id)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.mission_id, state.mission_id)

    def test_saida_goku_para_missao_juridica(self):
        state = self.executor.receber_missao(
            "Investigação jurídica remuneratória sintética",
            allow_external=True,
        )
        self.assertEqual(state.ambiente, "externo")
        self.assertEqual(state.status, MissionStatus.EM_OPERACAO.value)
        self.assertTrue(state.fases["saida"]["necessario"])

    def test_chamada_stub_bloqueada(self):
        state = self.executor.receber_missao("teste", allow_external=False)
        result = self.executor.chamar_modelo(
            state,
            "stub",
            [{"role": "user", "content": "ping"}],
            max_cost_usd=0.01,
        )
        # Stub retorna ok=False; reserva é liberada
        self.assertFalse(result.get("ok"))
        self.assertIn("STUB", result.get("error", ""))

    def test_adapter_inexistente(self):
        state = self.executor.receber_missao("teste", allow_external=False)
        result = self.executor.chamar_modelo(
            state,
            "gpt-inexistente",
            [{"role": "user", "content": "x"}],
            max_cost_usd=0.01,
        )
        self.assertTrue(result.get("blocked"))
        self.assertIn("adapter_not_found", result.get("error", ""))

    def test_custo_desconhecido_bloqueia(self):
        state = self.executor.receber_missao("teste", allow_external=False)

        class UnknownCostAdapter:
            name = "unknown"

            def estimate_max_cost(self, prompt_tokens, max_output_tokens):
                return None

            def call(self, messages, max_tokens=1024, temperature=0.2):
                return {"ok": True, "content": "x", "cost_usd": None, "usage": {}}

        self.executor.adapters["unknown"] = UnknownCostAdapter()
        result = self.executor.chamar_modelo(
            state,
            "unknown",
            [{"role": "user", "content": "x"}],
            max_cost_usd=None,
        )
        self.assertTrue(result.get("blocked"))
        self.assertEqual(result.get("error"), "max_cost_unknown")

    def test_retomada(self):
        state = self.executor.receber_missao("teste retomada", allow_external=False)
        mid = state.mission_id
        loaded = self.executor.retomar(mid)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.mission_id, mid)
        self.assertTrue(any("Retomada" in m.get("content", "") for m in loaded.messages))

    def test_concurrency_reservations(self):
        results = []

        def worker(i):
            r = self.ledger.reserve("ds", "m", 0.4, call_id=f"c-{i}")
            results.append(r)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        oks = [r for r in results if r.get("ok")]
        # ceiling 2.0 / 0.4 = 5 reservas no máximo
        self.assertLessEqual(len(oks), 5)
        self.assertGreaterEqual(len(oks), 1)


if __name__ == "__main__":
    unittest.main()
