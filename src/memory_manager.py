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

    #   self.state holds what the bot remembers like  active filters, last group-by, sort direction and turn count.
    def __init__(self, initial_state: Optional[FilterState] = None):
        # Start from a copy of the given state (e.g. one restored from a saved session),
        # or from an empty state. Copying stops outside code from changing our state by accident.
        self.state = (
            initial_state.copy()
            if initial_state is not None
            else FilterState()
        )

    def get_state(self) -> FilterState:
        """Return a copy of the current filter state,
          so callers cannot modify the real memory directly."""
        
        return self.state.copy()

    # ---------------------------------------------------------
    # Simple helpers that edit the state directly
    # ---------------------------------------------------------

    def add_filter(self, column: str, value) -> None:
        """Add a new filter or replace an existing filter."""
        if not column:
            raise ValueError("Filter column cannot be empty")

        # Dict assignment adds the column if new, or overwrites its value if it exists.
        self.state.filters[column] = value

    def update_filter(self, column: str, value) -> None:
        """Update an existing filter."""
        # Unlike add_filter, this refuses to create a new filter.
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
        # Validate the input before touching the state.
        if not isinstance(columns, list):
            raise ValueError("Group-by columns must be a list")

        if not all(isinstance(c, str) and c for c in columns):
            raise ValueError("Invalid group-by column")

        # dict.fromkeys removes duplicates while keeping the original order.
        self.state.group_by = list(dict.fromkeys(columns))

    def update_sort(self, direction: str) -> None:
        """Update sorting direction."""
        # Only the values listed in contracts.SORT_DIRECTIONS ("asc" / "desc") are accepted.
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

        # ---- Validation: reject malformed plans before doing any work ----
        if not isinstance(plan, QueryPlan):
            raise TypeError("Expected a QueryPlan object")

        if plan.operation not in OPERATIONS:
            raise ValueError("Invalid operation")

        if plan.sort_direction not in SORT_DIRECTIONS:
            raise ValueError("Invalid sort direction")

        # A refused request changes nothing, so return an unchanged copy.
        if plan.operation == "unsupported":
            return current_state.copy()

        if not isinstance(plan.filters, list):
            raise ValueError("Filters must be a list")

        for condition in plan.filters:
            if not condition.column:
                raise ValueError("Filter column cannot be empty")

            # Phase I allows only equality filters (Region == West), no >, < etc.
            if condition.op != "==":
                raise ValueError("Only equality filters are supported")

        if not isinstance(plan.remove_filters, list):
            raise ValueError("Filter removals must be a list")

        if not all(
            isinstance(column, str) and column
            for column in plan.remove_filters
        ):
            raise ValueError("Invalid filter removal request")

        # Only analysis operations carry group-by columns
        if plan.operation in ("group_agg", "top_k"):
            if not isinstance(plan.target_columns, list):
                raise ValueError("Target columns must be a list")

            if not all(
                isinstance(column, str) and column
                for column in plan.target_columns
            ):
                raise ValueError("Invalid target columns")

        # State update: Work on a copy to avoid partial state modifications.
        new_state = current_state.copy()

        # 1. Add or update filters.
        # A new value for an existing column replaces the old one (West -> East).
        for condition in plan.filters:
            new_state.filters[condition.column] = condition.value

        # 2. Remove requested filters.
        # pop(column, None) means "no error if that filter was not active".
        for column in plan.remove_filters:
            new_state.filters.pop(column, None)

        # 3. Reset all active filters when requested.
        if plan.operation == "reset_filters":
            new_state.filters.clear()

        # 4. Update grouping for analysis operations.
        # Remember what the last analysis grouped by, so follow-ups can refer to it.
        if plan.operation in ("group_agg", "top_k"):
            new_state.group_by = list(dict.fromkeys(plan.target_columns))   
            
            new_state.sort_direction = plan.sort_direction

        # Count this conversation turn.
        new_state.turn_count += 1

        return new_state

    # -------------------------------------------------------
    # Orchestrator integration
    # ---------------------------------------------------------

    def preview(self, plan: QueryPlan) -> FilterState:
        """
        Calculate the proposed state for a QueryPlan.

        Does not modify the active state. The Orchestrator
        passes this proposed state to the executor.
        """
        # Why preview first: the executor must run the query with the NEW filters
        # (e.g. "now for 2016"), but we only want to keep them if the query works.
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
        # Type checks catch programming mistakes early (e.g. passing a dict by accident).
        if not isinstance(state, FilterState):
            raise TypeError("Expected a FilterState object")

        if not isinstance(plan, QueryPlan):
            raise TypeError("Expected a QueryPlan object")

        if not isinstance(result, ExecutionResult):
            raise TypeError("Expected an ExecutionResult object")

        # The key rule of the memory design: only a successful ("ok") result is remembered.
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

        # Unlike preview/commit, this applies the change immediately.
        # A refused request still counts as a turn, but filters stay as they were.
        if plan.operation == "unsupported":
            self.increment_turn()
            return self.get_state()

        new_state = self._apply_plan(self.state, plan)
        self.state = new_state

        return self.get_state()

    def reset_state(self) -> None:
        """Reset all conversation context."""
        # Used by the "Reset Context" button: start again with no filters and turn 0.
        self.state = FilterState()
