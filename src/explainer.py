from typing import Optional

from .contracts import ExecutionResult, FilterState, QueryPlan

NOT_A_BLOCK = ("I did not understand", "I don't recognise", "Empty message",
               "I can only filter", "I only support")

def _sentence(text: str) -> str:
    """Make sure a message ends with proper punctuation."""
    text = text.strip()
    return text if text[-1:] in ".!?" else text + "."

class ResultExplainer:
    """Formats ExecutionResult + QueryPlan + FilterState into grounded responses."""

    def __init__(self, schema=None) -> None:
        self.schema = schema

    def explain(self, result: ExecutionResult, plan: Optional[QueryPlan] = None, state: Optional[FilterState] = None,) -> str:
        ctx_text = state.describe() if state is not None else (
            ", ".join(f"{k}={v}" for k, v in result.applied_filters.items()) or "no filters"
        )
        filter_line = f"Active filters: {ctx_text}."

        if result.status == "blocked":
            reason = _sentence(result.reason or "Request violates read-only allowlist.")
            if reason.startswith(NOT_A_BLOCK):      
                return f"{reason} {filter_line}"
            return f"Request blocked: {reason} {filter_line}"

        if result.status == "error":
            reason = _sentence(result.reason or "Unable to complete query.")
            return f"Could not complete query: {reason} {filter_line}"

        base_explanation = str(result.summary.get("explanation", "Analysis complete."))
        rows_in_scope = result.summary.get("rows_in_scope")

        if rows_in_scope is not None and f"{rows_in_scope:,}" not in base_explanation:
            base_explanation = f"{base_explanation} (Rows in scope: {int(rows_in_scope):,})."

        if plan is not None and plan.operation == "describe" and self.schema is not None:
            help_text = (
                "You can ask about: {}. Group by: {}. Filter by: {}. "
                "Try: 'total sales', 'top 5 sub-categories by profit', "
                "'sales by region', 'sales trend by year', 'only West', 'clear filters'."
            ).format(", ".join(self.schema.metrics),
                     ", ".join(self.schema.group_by),
                     ", ".join(self.schema.filter_columns))
            return f"{base_explanation} {help_text} {filter_line}"

        if (plan is not None and plan.operation == "group_agg" and len(plan.target_columns) == 1
                and plan.target_columns[0] in ("Year", "Month") and result.records):
            key, metric = plan.target_columns[0], plan.metric or "Sales"
            series = "; ".join("{}: {:,}".format(r.get(key), r.get(metric)) for r in result.records)
            return f"{base_explanation} Trend -> {series}. {filter_line}"        
        
        if result.records and (plan is None or plan.operation in ("group_agg", "top_k")):
            top_item = ", ".join(f"{k}: {v}" for k, v in result.records[0].items())
            return f"{base_explanation} Leading record -> {top_item}. {filter_line}"

        return f"{base_explanation} {filter_line}"