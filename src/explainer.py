"""
Result Explainer

Converts structured ExecutionResult objects into clear, human-readable
responses while explicitly echoing the active FilterState so the user
always knows which filters are currently in effect.
"""

from typing import Optional

from .contracts import ExecutionResult, FilterState, QueryPlan


class ResultExplainer:
    """Formats ExecutionResult + QueryPlan + FilterState into grounded responses."""

    def explain(
        self,
        result: ExecutionResult,
        plan: Optional[QueryPlan] = None,
        state: Optional[FilterState] = None,
    ) -> str:
        # Prefer the live memory state description; fall back to whatever filters
        # the executor actually applied if state wasn't passed explicitly.
        ctx_text = state.describe() if state is not None else (
            ", ".join(f"{k}={v}" for k, v in result.applied_filters.items()) or "no filters"
        )
        filter_line = f"Active filters: {ctx_text}."

        # Handle allowlist/safety refusals and runtime execution errors early
        # so the user gets a clear reason plus confirmation that filters held steady.
        if result.status == "blocked":
            reason = result.reason or "Request violates read-only allowlist."
            return f"Request blocked: {reason} {filter_line}"

        if result.status == "error":
            reason = result.reason or "Unable to complete query."
            return f"Could not complete query: {reason} {filter_line}"

        # Pull the primary summary sentence built by the executor and append the
        # row count if it isn't already mentioned in the explanation text.
        base_explanation = str(result.summary.get("explanation", "Analysis complete."))
        rows_in_scope = result.summary.get("rows_in_scope")

        if rows_in_scope is not None and f"{rows_in_scope:,}" not in base_explanation:
            base_explanation = f"{base_explanation} (Rows in scope: {int(rows_in_scope):,})."

        # For grouped aggregations and top-k queries, highlight the top-ranked
        # record directly in the text reply alongside the active filter context.
        if result.records and (plan is None or plan.operation in ("group_agg", "top_k")):
            top_item = ", ".join(f"{k}: {v}" for k, v in result.records[0].items())
            return f"{base_explanation} Leading record -> {top_item}. {filter_line}"

        return f"{base_explanation} {filter_line}"