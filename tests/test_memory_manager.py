
import pytest

from src.memory_manager import MemoryManager
from src.contracts import (
    FilterState,
    FilterCondition,
    QueryPlan,
    ExecutionResult
)


@pytest.fixture
def manager():
    return MemoryManager()


def test_initial_state(manager):
    state = manager.get_state()

    assert state.filters == {}
    assert state.group_by == []
    assert state.sort_direction == "desc"
    assert state.turn_count == 0


def test_add_filter(manager):
    manager.add_filter("Region", "South")

    assert manager.get_state().filters == {
        "Region": "South"
    }


def test_add_multiple_filters(manager):
    manager.add_filter("Region", "South")
    manager.add_filter("Category", "Technology")

    state = manager.get_state()

    assert state.filters == {
        "Region": "South",
        "Category": "Technology"
    }


def test_update_filter(manager):
    manager.add_filter("Region", "South")
    manager.update_filter("Region", "West")

    assert manager.get_state().filters["Region"] == "West"


def test_update_nonexistent_filter(manager):
    with pytest.raises(KeyError):
        manager.update_filter("Region", "West")


def test_remove_filter(manager):
    manager.add_filter("Region", "South")

    result = manager.remove_filter("Region")

    assert result is True
    assert "Region" not in manager.get_state().filters


def test_remove_nonexistent_filter(manager):
    result = manager.remove_filter("Region")

    assert result is False


def test_clear_filters(manager):
    manager.add_filter("Region", "South")
    manager.add_filter("Category", "Technology")

    manager.clear_filters()

    assert manager.get_state().filters == {}


def test_update_group_by(manager):
    manager.update_group_by(["Region", "Category"])

    assert manager.get_state().group_by == [
        "Region", "Category"
    ]


def test_update_sort(manager):
    manager.update_sort("asc")

    assert manager.get_state().sort_direction == "asc"


def test_invalid_sort(manager):
    with pytest.raises(ValueError):
        manager.update_sort("random")


def test_process_query_plan_add_filters(manager):
    plan = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Region", "South"),
            FilterCondition("Category", "Technology")
        ]
    )

    state = manager.process_query_plan(plan)

    assert state.filters == {
        "Region": "South",
        "Category": "Technology"
    }

    assert state.turn_count == 1


def test_filter_context_across_turns(manager):
    # Turn 1
    plan1 = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Region", "South")
        ]
    )

    manager.process_query_plan(plan1)

    # Turn 2
    plan2 = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Category", "Technology")
        ]
    )

    state = manager.process_query_plan(plan2)

    assert state.filters == {
        "Region": "South",
        "Category": "Technology"
    }

    assert state.turn_count == 2


def test_update_filter_through_query_plan(manager):
    manager.add_filter("Region", "South")

    plan = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Region", "West")
        ]
    )

    state = manager.process_query_plan(plan)

    assert state.filters["Region"] == "West"


def test_remove_filter_through_query_plan(manager):
    manager.add_filter("Region", "South")
    manager.add_filter("Category", "Technology")

    plan = QueryPlan(
        operation="filter",
        remove_filters=["Category"]
    )

    state = manager.process_query_plan(plan)

    assert state.filters == {
        "Region": "South"
    }


def test_reset_filters(manager):
    manager.add_filter("Region", "South")
    manager.add_filter("Category", "Technology")

    plan = QueryPlan(operation="reset_filters")

    state = manager.process_query_plan(plan)

    assert state.filters == {}
    assert state.turn_count == 1


def test_group_aggregation(manager):
    plan = QueryPlan(
        operation="group_agg",
        target_columns=["Region"],
        metric="Sales",
        aggregation="sum",
        sort_direction="desc"
    )

    state = manager.process_query_plan(plan)

    assert state.group_by == ["Region"]
    assert state.sort_direction == "desc"


def test_unsupported_query_preserves_context(manager):
    manager.add_filter("Region", "South")

    plan = QueryPlan(
        operation="unsupported",
        refusal_reason="Unsupported request"
    )

    state = manager.process_query_plan(plan)

    assert state.filters == {"Region": "South"}
    assert state.turn_count == 1


def test_invalid_filter_operation_is_rejected(manager):
    plan = QueryPlan(
        operation="filter",
        filters=[
            FilterCondition("Region", "South", op=">")
        ]
    )

    with pytest.raises(ValueError):
        manager.process_query_plan(plan)

    assert manager.get_state().filters == {}
    assert manager.get_state().turn_count == 0


def test_returned_state_is_independent(manager):
    manager.add_filter("Region", "South")

    state = manager.get_state()
    state.filters["Region"] = "West"

    assert manager.get_state().filters["Region"] == "South"


# ---------------------------------------------------------
# Orchestrator integration tests
# ---------------------------------------------------------

def test_preview_does_not_modify_active_state():
    memory = MemoryManager()

    plan = QueryPlan(
        operation="filter",
        filters=[FilterCondition("Region", "West")]
    )

    proposed = memory.preview(plan)

    assert proposed.filters == {"Region": "West"}
    assert memory.get_state().filters == {}


def test_commit_successful_execution():
    memory = MemoryManager()

    plan = QueryPlan(
        operation="filter",
        filters=[FilterCondition("Region", "West")]
    )

    proposed = memory.preview(plan)
    result = ExecutionResult(status="ok")

    memory.commit(proposed, plan, result)

    assert memory.get_state().filters == {"Region": "West"}


def test_failed_execution_does_not_commit():
    memory = MemoryManager()

    plan = QueryPlan(
        operation="filter",
        filters=[FilterCondition("Region", "West")]
    )

    proposed = memory.preview(plan)

    result = ExecutionResult(
        status="error",
        reason="Test execution failure"
    )

    memory.commit(proposed, plan, result)

    assert memory.get_state().filters == {}


def test_preview_does_not_increment_active_turn_count():
    memory = MemoryManager()

    plan = QueryPlan(
        operation="group_agg",
        target_columns=["Region"],
        metric="Sales"
    )

    proposed = memory.preview(plan)

    assert proposed.turn_count == 1
    assert memory.get_state().turn_count == 0