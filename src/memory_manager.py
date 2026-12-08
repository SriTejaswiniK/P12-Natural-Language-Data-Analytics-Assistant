
"""
Memory Manager

Maintains conversation filter context and applies QueryPlan
state transitions.

Shared contract: src/contracts.py
"""

from typing import Optional
from .contracts import FilterState, QueryPlan, ExecutionResult, OPERATIONS, SORT_DIRECTIONS


class MemoryManager:
    """Manages filter context across conversation turns."""

    def __init__(self, initial_state: Optional[FilterState] = None):
        self.state = (
            initial_state.copy()
            if initial_state is not None
            else FilterState()
        )

    def get_state(self) -> FilterState:
        """Return a copy of the current filter state."""
        return self.state.copy()

    def add_filter(self, column: str, value) -> None:
        """Add a new filter or replace an existing filter."""
        if not column:
            raise ValueError("Filter column cannot be empty")

        self.state.filters[column] = value

    def update_filter(self, column: str, value) -> None:
        """Update an existing filter."""
        if column not in self.state.filters:
            raise KeyError("Filter does not exist: {}".format(column))

        self.state.filters[column] = value

    def remove_filter(self, column: str) -> bool:
        """Remove a filter. Return False if it does not exist."""
        if column not in self.state.filters:
            return False

        del self.state.filters[column]
        return True

    def clear_filters(self) -> None:
        """Remove all active filters."""
        self.state.filters.clear()

    def update_group_by(self, columns: list) -> None:
        """Update the active grouping columns."""
        if not isinstance(columns, list):
            raise ValueError("Group-by columns must be a list")

        if not all(isinstance(c, str) and c for c in columns):
            raise ValueError("Invalid group-by column")

        self.state.group_by = list(dict.fromkeys(columns))

    def update_sort(self, direction: str) -> None:
        """Update sorting direction."""
        if direction not in SORT_DIRECTIONS:
            raise ValueError("Invalid sort direction")

        self.state.sort_direction = direction

    def increment_turn(self) -> None:
        """Increment conversation turn counter."""
        self.state.turn_count += 1

    # ---------------------------------------------------------
    # Shared state-transition logic
    # ---------------------------------------------------------

    def _apply_plan(self, current_state: FilterState,
                    plan: QueryPlan) -> FilterState:
        """Build a proposed state without modifying current_state."""

        if not isinstance(plan, QueryPlan):
            raise TypeError("Expected a QueryPlan object")

        if plan.operation not in OPERATIONS:
            raise ValueError("Invalid operation")

        if plan.sort_direction not in SORT_DIRECTIONS:
            raise ValueError("Invalid sort direction")

        if plan.operation == "unsupported":
            return current_state.copy()

        if not isinstance(plan.filters, list):
            raise ValueError("Filters must be a list")

        for condition in plan.filters:
            if not condition.column:
                raise ValueError("Filter column cannot be empty")

            if condition.op != "==":
                raise ValueError("Only equality filters are supported")

        if not isinstance(plan.remove_filters, list):
            raise ValueError("Filter removals must be a list")

        if not all(
            isinstance(column, str) and column
            for column in plan.remove_filters
        ):
            raise ValueError("Invalid filter removal request")

        if plan.operation in ("group_agg", "top_k"):
            if not isinstance(plan.target_columns, list):
                raise ValueError("Target columns must be a list")

            if not all(
                isinstance(column, str) and column
                for column in plan.target_columns
            ):
                raise ValueError("Invalid target columns")

        # Work on a copy to avoid partial state modifications.
        new_state = current_state.copy()

        # 1. Add or update filters.
        for condition in plan.filters:
            new_state.filters[condition.column] = condition.value

        # 2. Remove requested filters.
        for column in plan.remove_filters:
            new_state.filters.pop(column, None)

        # 3. Reset all active filters when requested.
        if plan.operation == "reset_filters":
            new_state.filters.clear()

        # 4. Update grouping for analysis operations.
        if plan.operation in ("group_agg", "top_k"):
            new_state.group_by = list(dict.fromkeys(plan.target_columns))   
            
            new_state.sort_direction = plan.sort_direction

        # Count this conversation turn.
        new_state.turn_count += 1

        return new_state

    # ---------------------------------------------------------
    # Orchestrator integration
    # ---------------------------------------------------------

    def preview(self, plan: QueryPlan) -> FilterState:
        """
        Calculate the proposed state for a QueryPlan.

        Does not modify the active state. The Orchestrator
        passes this proposed state to the executor.
        """
        if plan.operation == "unsupported":
            return self.get_state()

        return self._apply_plan(self.state, plan)

    def commit(self, state: FilterState, plan: QueryPlan,
               result: ExecutionResult) -> FilterState:
        """
        Commit a proposed state only when execution succeeds.

        The Orchestrator calls this after executing the query.
        Failed or blocked executions do not change active state.
        """
        if not isinstance(state, FilterState):
            raise TypeError("Expected a FilterState object")

        if not isinstance(plan, QueryPlan):
            raise TypeError("Expected a QueryPlan object")

        if not isinstance(result, ExecutionResult):
            raise TypeError("Expected an ExecutionResult object")

        if result.ok:
            self.state = state.copy()

        return self.get_state()

    # ---------------------------------------------------------
    # Existing API (kept for backward compatibility)
    # ---------------------------------------------------------

    def process_query_plan(self, plan: QueryPlan) -> FilterState:
        """
        Apply a QueryPlan directly to the current state.

        Retained for existing tests and standalone usage.
        """
        if not isinstance(plan, QueryPlan):
            raise TypeError("Expected a QueryPlan object")

        if plan.operation == "unsupported":
            self.increment_turn()
            return self.get_state()

        new_state = self._apply_plan(self.state, plan)
        self.state = new_state

        return self.get_state()

    def reset_state(self) -> None:
        """Reset all conversation context."""
        self.state = FilterState()
