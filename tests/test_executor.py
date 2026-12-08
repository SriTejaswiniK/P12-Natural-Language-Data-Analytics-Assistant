
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.executor import SafeExecutor
from src.contracts import QueryPlan, FilterCondition


DATASET = Path(__file__).resolve().parents[1] / "data" / "sample.csv"


@pytest.fixture
def executor():
    return SafeExecutor(str(DATASET))


def test_dataset_loading(executor):
    assert len(executor.df) == 9994
    assert len(executor.df.columns) == 23
    assert "Year" in executor.df.columns
    assert "Month" in executor.df.columns


def test_sales_by_region(executor):
    plan = QueryPlan(
        operation="group_agg",
        target_columns=["Region"],
        metric="Sales",
        aggregation="sum"
    )

    result = executor.execute(plan)

    assert result.status == "ok"
    assert len(result.records) == 4
    assert result.reason is None


def test_top_five_products(executor):
    plan = QueryPlan(
        operation="top_k",
        target_columns=["Product Name"],
        metric="Sales",
        k=5,
        sort_direction="desc"
    )

    result = executor.execute(plan)

    assert result.status == "ok"
    assert len(result.records) == 5
    assert result.records[0]["Product Name"] == (
        "Canon imageCLASS 2200 Advanced Copier"
    )


def test_region_filter(executor):
    plan = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition(
                column="Region",
                value="West",
                op="=="
            )
        ]
    )

    result = executor.execute(plan)

    assert result.status == "ok"
    assert result.applied_filters == {"Region": "West"}
    assert all(record["Region"] == "West" for record in result.records)


def test_describe_statistics(executor):
    plan = QueryPlan(
        operation="describe",
        target_columns=["Sales", "Profit"]
    )

    result = executor.execute(plan)

    assert result.status == "ok"
    assert len(result.records) == 8
    assert result.records[0]["Statistic"] == "count"


def test_reset_filters(executor):
    plan = QueryPlan(operation="reset_filters")

    result = executor.execute(plan)

    assert result.status == "ok"
    assert result.applied_filters == {}


def test_invalid_operation_is_blocked(executor):
    plan = SimpleNamespace(operation="drop_table")

    result = executor.execute(plan)

    assert result.status == "blocked"


def test_invalid_column_is_rejected(executor):
    plan = QueryPlan(
        operation="group_agg",
        target_columns=["Password"],
        metric="Sales",
        aggregation="sum"
    )

    result = executor.execute(plan)

    assert result.status == "error"
    assert "Column is not allowed" in result.reason
def test_year_column(executor):
    assert "Year" in executor.df.columns
    assert set(executor.df["Year"].dropna().unique()) == {
        2014, 2015, 2016, 2017
    }


def test_month_column(executor):
    assert "Month" in executor.df.columns
    assert set(executor.df["Month"].dropna().unique()) == set(range(1, 13))