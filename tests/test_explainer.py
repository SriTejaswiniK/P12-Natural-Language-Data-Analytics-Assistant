import tempfile
import unittest
from pathlib import Path

from app import build_orchestrator, handle_chat_turn


class TestExplainerIntegratedPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        session_file = Path(self.tmp.name) / "sessions.json"
        self.orch, self.df = build_orchestrator(
            csv_path=Path("data/sample.csv"),
            session_path=session_file,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_01_scalar_aggregation(self):
        _, hist, state, _ = handle_chat_turn(
            self.orch, self.df, "What is the total sales across all orders?", []
        )
        self.assertTrue(self.orch.history[-1].result.ok)
        self.assertIn("2,297,200.86", hist[-1]["content"])
        self.assertEqual(state["filters"], {})

    def test_02_top_k_groupby(self):
        _, hist, _, tbl = handle_chat_turn(
            self.orch, self.df, "Show top 5 sub-categories by profit", []
        )
        self.assertTrue(self.orch.history[-1].result.ok)
        self.assertEqual(len(tbl), 5)
        self.assertIn("Copiers", hist[-1]["content"])

    def test_03_multiturn_filter_context_preserved(self):
        _, _, state1, _ = handle_chat_turn(
            self.orch, self.df, "Filter orders to West region", []
        )
        self.assertEqual(state1["filters"], {"Region": "West"})

        _, hist2, state2, _ = handle_chat_turn(
            self.orch, self.df, "Show top 5 sub-categories by profit", []
        )
        self.assertEqual(state2["filters"], {"Region": "West"})
        self.assertIn("Region=West", hist2[-1]["content"])

    def test_04_reset_filters(self):
        handle_chat_turn(self.orch, self.df, "Filter orders to West region", [])
        _, hist, state, _ = handle_chat_turn(self.orch, self.df, "Reset filters", [])
        self.assertEqual(state["filters"], {})
        self.assertIn("no filters", hist[-1]["content"].lower())

    def test_05_negative_destructive_blocked(self):
        _, hist, _, _ = handle_chat_turn(
            self.orch, self.df, "Delete all rows where profit is negative", []
        )
        self.assertEqual(self.orch.history[-1].route, "refused")
        self.assertEqual(self.orch.history[-1].result.status, "blocked")
        self.assertIn("blocked", hist[-1]["content"].lower())

class TestDistinctCountAndSessionResume(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.session_file = Path(self.tmp.name) / "sessions.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_distinct_order_count_allowed(self):
        orch, df = build_orchestrator(
            csv_path=Path("data/sample.csv"), session_path=self.session_file
        )
        _, hist, _, _ = handle_chat_turn(orch, df, "How many orders are there?", [])
        self.assertTrue(orch.history[-1].result.ok)
        self.assertIn("5,009", hist[-1]["content"])

    def test_default_session_resumes_after_restart(self):
        orch1, df1 = build_orchestrator(
            csv_path=Path("data/sample.csv"), session_path=self.session_file
        )
        handle_chat_turn(orch1, df1, "Filter orders to West region", [])

        # Simulate an app restart: brand-new orchestrator, same session file, default ID
        orch2, _ = build_orchestrator(
            csv_path=Path("data/sample.csv"), session_path=self.session_file
        )
        self.assertEqual(orch2.memory.get_state().to_dict()["filters"], {"Region": "West"})
