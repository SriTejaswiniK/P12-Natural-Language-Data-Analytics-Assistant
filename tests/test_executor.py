
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.executor import SafeExecutor
from src.contracts import QueryPlan, FilterCondition


DATASET = Path(__file__).resolve().parents[1] / "data" / "sample.csv"


@pytest.fixture
def executor():
    return SafeExecutor(str(DATASET))


# 1. Dataset tests

def test_dataset_loading(executor):
    assert len(executor.df) == 9994
    assert len(executor.df.columns) == 23
    assert "Year" in executor.df.columns
    assert "Month" in executor.df.columns


def test_year_column(executor):
    assert set(executor.df["Year"].dropna().unique()) == {
        2014, 2015, 2016, 2017
    }


def test_month_column(executor):
    assert set(executor.df["Month"].dropna().unique()) == set(range(1, 13))


# 2. Aggregation tests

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


def test_describe_statistics(executor):
    plan = QueryPlan(
        operation="describe",
        target_columns=["Sales", "Profit"]
    )

    result = executor.execute(plan)

    assert result.status == "ok"
    assert len(result.records) == 8
    assert result.records[0]["Statistic"] == "count"


def test_invalid_aggregation(executor):
    plan = QueryPlan(
        operation="group_agg",
        target_columns=["Region"],
        metric="Sales",
        aggregation="median"
    )

    result = executor.execute(plan)

    assert result.status == "error"
    assert "aggregation" in result.reason.lower()


# 3. Top-K tests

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


def test_invalid_sort_direction(executor):
    plan = QueryPlan(
        operation="top_k",
        target_columns=["Region"],
        metric="Sales",
        k=3,
        sort_direction="sideways"
    )

    result = executor.execute(plan)

    assert result.status == "error"
    assert "sort" in result.reason.lower()


@pytest.mark.parametrize("invalid_k", [0, -1, 101, 1.5, True])
def test_invalid_k_values(executor, invalid_k):
    plan = QueryPlan(
        operation="top_k",
        target_columns=["Region"],
        metric="Sales",
        k=invalid_k,
        sort_direction="desc"
    )

    result = executor.execute(plan)

    assert result.status == "error"


# 4. Filter tests

def test_region_filter(executor):
    plan = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Region", "West", "==")
        ]
    )

    result = executor.execute(plan)

    assert result.status == "ok"
    assert result.applied_filters == {"Region": "West"}
    assert all(record["Region"] == "West" for record in result.records)


def test_invalid_filter_operator(executor):
    plan = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Region", "West", "!=")
        ]
    )

    result = executor.execute(plan)

    assert result.status == "error"
    assert "operator" in result.reason.lower()


def test_multiple_filters(executor):
    plan = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Region", "West"),
            FilterCondition("Category", "Furniture")
        ]
    )

    result = executor.execute(plan)

    assert result.status == "ok"
    assert result.applied_filters == {
        "Region": "West",
        "Category": "Furniture"
    }

    assert all(
        record["Region"] == "West"
        and record["Category"] == "Furniture"
        for record in result.records
    )


def test_date_filter(executor):
    plan = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Order Date", "2016-01-01")
        ]
    )

    result = executor.execute(plan)

    assert result.status == "ok"
    assert result.applied_filters == {
        "Order Date": "2016-01-01"
    }

    assert all(
        record["Order Date"].startswith("2016-01-01")
        for record in result.records
    )


def test_invalid_numeric_filter_value(executor):
    plan = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Sales", "not-a-number")
        ]
    )

    result = executor.execute(plan)

    assert result.status == "error"


# 5. Validation tests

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


# 6. Reset test

def test_reset_filters(executor):
    plan = QueryPlan(operation="reset_filters")

    result = executor.execute(plan)

    assert result.status == "ok"
    assert result.applied_filters == {}
