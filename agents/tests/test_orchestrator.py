"""Testes unitários do orquestrador, skills, gate humano e agrochain-mcp."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.orchestrator import AgroLogOrchestrator
from agents.registry import load_skills


class TestAgroLogAgents(unittest.TestCase):
    def setUp(self) -> None:
        self.orch = AgroLogOrchestrator()

    def test_loads_all_five_skills(self) -> None:
        skills = load_skills()
        self.assertGreaterEqual(len(skills), 5)
        self.assertIn("agro-paridade-fob", skills)
        self.assertIn("agro-rastreabilidade-lote", skills)
        self.assertIn("agro-contrato-romaneio", skills)
        self.assertIn("agro-auditoria-eudr", skills)
        self.assertIn("agro-aprendizado-continuo", skills)

    def test_fob_calculation_read_only(self) -> None:
        res = self.orch.dispatch(
            query="calcular paridade FOB da soja",
            arguments={
                "preco_saca_brl": 132.0,
                "frete_brl_t": 310.0,
                "cambio_usd_brl": 5.75,
                "despesas_portuarias_brl_t": 95.0,
            },
            commit_action=False,
        )
        self.assertEqual(res["status"], "COMPLETED")
        self.assertEqual(res["skill"], "agro-paridade-fob")
        self.assertEqual(res["result"]["base_brl_t"], 2200.0)
        self.assertEqual(res["result"]["total_fob_brl_t"], 2605.0)
        self.assertAlmostEqual(res["result"]["paridade_usd_t"], 453.04, places=2)

    def test_human_gate_blocks_commit_until_approved(self) -> None:
        pending = self.orch.dispatch(
            skill_name="agro-rastreabilidade-lote",
            arguments={"cultura": "Soja", "origem": "Toledo/PR", "peso_toneladas": 40.0},
            commit_action=True,
        )
        self.assertEqual(pending["status"], "AWAITING_APPROVAL")
        approval_id = pending["approval"]["approval_id"]

        executed = self.orch.execute_approved(approval_id, decided_by="joao.nunes")
        self.assertEqual(executed["status"], "EXECUTED_AFTER_APPROVAL")
        self.assertTrue(executed["result"]["hash_sha256"].startswith("0x"))

    def test_loss_estimator_runs_without_gate(self) -> None:
        res = self.orch.dispatch(
            query="estimar perdas pós-colheita com IoT",
            arguments={"volume_toneladas": 1000, "taxa_perda_pct": 12.5},
            commit_action=True,
        )
        self.assertEqual(res["status"], "COMPLETED")
        self.assertEqual(res["result"]["perdas"]["toneladas_recuperadas"], 50.0)


if __name__ == "__main__":
    unittest.main()
