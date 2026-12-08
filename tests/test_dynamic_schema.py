"""Dynamic schema + UI-supplied filters (parser, contract, orchestrator).
Defaults must behave exactly as before; extras only apply when the caller provides them."""
import unittest
from pathlib import Path

from src.adapters import ReferenceEngineExecutor
from src.contracts import DatasetSchema, FilterState, QueryPlan
from src.intent_parser import IntentParser
from src.mocks import MockExecutor, MockMemoryManager
from src.orchestrator import Orchestrator


def make(schema=None, executor=None):
    parser = IntentParser(schema=schema)
    return Orchestrator(parser, MockMemoryManager(), executor or MockExecutor(), schema=schema), parser


class SchemaContractTests(unittest.TestCase):
    def test_default_schema_matches_old_constants(self):
        s = DatasetSchema()
        self.assertEqual(s.metrics, ["Sales", "Profit", "Quantity", "Discount"])
        self.assertIn("Region", s.filter_columns)
        self.assertNotIn("Country", s.group_by)

    def test_extended_does_not_mutate_the_original(self):
        base = DatasetSchema()
        ext = base.extended(metrics=["Shipping Cost"], group_by=["Country"], vocab={"City": ["Henderson"]})
        self.assertNotIn("Shipping Cost", base.metrics)
        self.assertIn("Shipping Cost", ext.metrics)
        self.assertIn("Country", ext.group_by)
        self.assertIn("City", ext.filter_columns)        # a column with a vocab is filterable
        self.assertEqual(base.vocab.get("City"), None)

    def test_from_dict_uses_schema_metrics(self):
        d = {"operation": "group_agg", "metric": "Shipping Cost"}
        with self.assertRaises(ValueError):
            QueryPlan.from_dict(d)                                   # default: rejected
        plan = QueryPlan.from_dict(d, DatasetSchema().extended(metrics=["Shipping Cost"]))
        self.assertEqual(plan.metric, "Shipping Cost")

    def test_schema_json_round_trip(self):
        s = DatasetSchema().extended(group_by=["Country"], vocab={"City": ["Henderson"]})
        self.assertEqual(DatasetSchema.from_dict(s.to_dict()), s)

    def test_canonical_value_and_column(self):
        s = DatasetSchema()
        self.assertEqual(s.canonical_filter_column("region"), "Region")
        self.assertIsNone(s.canonical_filter_column("Customer Name"))
        self.assertEqual(s.canonical_value("Region", "west"), "West")
        self.assertEqual(s.canonical_value("Region", "Atlantis"), "Atlantis")   # executor decides
        self.assertEqual(s.canonical_value("Year", "2016"), 2016)
        with self.assertRaises(ValueError):
            s.canonical_value("Year", "abc")


class DynamicParserTests(unittest.TestCase):
    def test_default_behaviour_unchanged(self):
        p = IntentParser()
        plan = p.parse("top 5 sub-categories by profit in the West region")
        self.assertEqual((plan.operation, plan.target_columns, plan.metric, plan.k),
                         ("top_k", ["Sub-Category"], "Profit", 5))
        self.assertEqual([(f.column, f.value) for f in plan.filters], [("Region", "West")])

    def test_new_group_column_gets_generated_synonym(self):
        before = IntentParser().parse("profit by country")
        self.assertEqual(before.target_columns, [])                  # not allowed by default
        p = IntentParser(schema=DatasetSchema().extended(group_by=["Country"]))
        after = p.parse("profit by country")
        self.assertEqual((after.operation, after.target_columns), ("group_agg", ["Country"]))

    def test_multi_word_column_and_plural(self):
        p = IntentParser(schema=DatasetSchema().extended(group_by=["Postal Code"]))
        self.assertEqual(p.parse("sales by postal codes").target_columns, ["Postal Code"])
        self.assertEqual(p.parse("sales per postal-code").target_columns, ["Postal Code"])

    def test_new_metric_gets_generated_synonym(self):
        p = IntentParser(schema=DatasetSchema().extended(metrics=["Shipping Cost"]))
        plan = p.parse("average shipping cost by region")
        self.assertEqual((plan.metric, plan.aggregation, plan.target_columns),
                         ("Shipping Cost", "mean", ["Region"]))

    def test_extra_vocab_value_becomes_a_filter(self):
        self.assertEqual(IntentParser().parse("total sales in Henderson").filters, [])   # silently ignored
        p = IntentParser(schema=DatasetSchema().extended(vocab={"City": ["Henderson", "Seattle"]}))
        plan = p.parse("total sales in Henderson")
        self.assertEqual([(f.column, f.value) for f in plan.filters], [("City", "Henderson")])

    def test_set_schema_at_runtime(self):
        p = IntentParser()
        p.set_schema(DatasetSchema().extended(vocab={"City": ["Seattle"]}))
        self.assertEqual([(f.column, f.value) for f in p.parse("only Seattle").filters], [("City", "Seattle")])

    def test_llm_prompt_lists_schema(self):
        p = IntentParser(schema=DatasetSchema().extended(metrics=["Shipping Cost"], group_by=["Country"]))
        prompt = p.build_llm_prompt("x", FilterState())
        self.assertIn("Shipping Cost", prompt)
        self.assertIn("Country", prompt)


class UiFilterTests(unittest.TestCase):
    def test_ui_filter_with_text_is_applied_and_remembered(self):
        o, _ = make()
        r = o.handle_turn("total sales", ui_filters={"Region": "west"})
        self.assertEqual(r.result.status, "ok")
        self.assertEqual(r.state.filters, {"Region": "West"})        # canonical case, kept in memory
        r2 = o.handle_turn("sales by category")                      # no ui filter this turn
        self.assertEqual(r2.state.filters, {"Region": "West"})       # still active

    def test_ui_filter_only_turn_reruns_previous_analysis(self):
        o, _ = make()
        o.handle_turn("top 3 sub-categories by profit")
        r = o.handle_turn("", ui_filters=[{"column": "Segment", "value": "Consumer"}])
        self.assertEqual(r.route, "state_only")
        self.assertEqual(r.executed_plan.operation, "top_k")
        self.assertEqual(r.state.filters, {"Segment": "Consumer"})

    def test_ui_filter_none_removes_filter(self):
        o, _ = make()
        o.handle_turn("sales by region", ui_filters={"Region": "West", "Segment": "Consumer"})
        r = o.handle_turn("", ui_filters={"Region": None})
        self.assertEqual(r.state.filters, {"Segment": "Consumer"})

    def test_typed_filter_wins_over_ui_filter_for_same_column(self):
        o, _ = make()
        r = o.handle_turn("only East", ui_filters={"Region": "West"})
        self.assertEqual(r.state.filters, {"Region": "East"})

    def test_disallowed_ui_column_is_blocked_and_executor_not_called(self):
        ex = MockExecutor()
        o, _ = make(executor=ex)
        r = o.handle_turn("total sales", ui_filters={"Customer Name": "Claire Gute"})
        self.assertEqual((r.route, r.result.status), ("refused", "blocked"))
        self.assertEqual(ex.calls, [])
        self.assertIn("not allowed", r.reply)

    def test_ui_column_allowed_after_schema_extension(self):
        schema = DatasetSchema().extended(filter_columns=["Customer Name"])
        o, _ = make(schema=schema)
        r = o.handle_turn("total sales", ui_filters={"Customer Name": "Claire Gute"})
        self.assertEqual(r.state.filters, {"Customer Name": "Claire Gute"})

    def test_bad_year_and_bad_shape_are_blocked(self):
        o, _ = make()
        self.assertEqual(o.handle_turn("total sales", ui_filters={"Year": "abc"}).result.status, "blocked")
        self.assertEqual(o.handle_turn("total sales", ui_filters="Region=West").result.status, "blocked")

    def test_unsafe_text_still_refused_even_with_ui_filters(self):
        ex = MockExecutor()
        o, _ = make(executor=ex)
        r = o.handle_turn("delete all rows", ui_filters={"Region": "West"})
        self.assertEqual(r.route, "refused")
        self.assertEqual(ex.calls, [])
        self.assertEqual(r.state.filters, {})                        # nothing committed

    def test_unknown_ui_value_reaches_executor_which_decides(self):
        o, _ = make()
        r = o.handle_turn("total sales", ui_filters={"Region": "Atlantis"})
        self.assertEqual(r.result.status, "error")                   # MockExecutor rejects unknown region
        self.assertEqual(r.state.filters, {})                        # failed turn does not change state

    def test_no_ui_filters_is_identical_to_before(self):
        o, _ = make()
        r = o.handle_turn("total sales")
        self.assertEqual((r.route, r.state.filters), ("analytic", {}))


DATA = Path(__file__).resolve().parent.parent / "data" / "superstore.csv"


@unittest.skipUnless(DATA.exists(), "superstore.csv not available")
class RealDataTests(unittest.TestCase):
    def test_ui_filters_on_real_data(self):
        import pandas as pd
        df = pd.read_csv(str(DATA), encoding="cp1252")
        df["Year"] = pd.to_datetime(df["Order Date"]).dt.year
        df["Month"] = pd.to_datetime(df["Order Date"]).dt.month
        schema = DatasetSchema.from_dataframe(df)
        o = Orchestrator(IntentParser(schema=schema), MockMemoryManager(),
                         ReferenceEngineExecutor(df), schema=schema)
        r = o.handle_turn("total sales", ui_filters={"State": "texas", "Year": 2016})
        self.assertEqual(r.result.status, "ok")
        self.assertEqual(r.state.filters, {"State": "Texas", "Year": 2016})


if __name__ == "__main__":
    unittest.main()
