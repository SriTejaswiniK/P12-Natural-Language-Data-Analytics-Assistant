from typing import Any, Dict, List, Optional
import pandas as pd

from .contracts import DatasetSchema, ExecutionResult, FilterState, QueryPlan

SAFE_DISPLAY_COLUMNS = [
    "Order ID",
    "Order Date",
    "Ship Mode",
    "Segment",
    "Region",
    "State",
    "City",
    "Category",
    "Sub-Category",
    "Sales",
    "Quantity",
    "Discount",
    "Profit",
]


class SafeDataframeExecutor:
    """Allowlisted read-only pandas execution engine for P12."""

    def __init__(
        self,
        df: pd.DataFrame,
        schema: Optional[DatasetSchema] = None,
        max_records: int = 25,
    ) -> None:
        self.df = self._prepare_dataframe(df)
        self.schema = schema or DatasetSchema()
        self.max_records = max_records

    @staticmethod
    def _prepare_dataframe(df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        if "Order Date" in out.columns:
            parsed = pd.to_datetime(out["Order Date"], errors="coerce")
            if "Year" not in out.columns:
                out["Year"] = parsed.dt.year
            if "Month" not in out.columns:
                out["Month"] = parsed.dt.month
        return out

    def set_schema(self, schema: DatasetSchema) -> None:
        self.schema = schema

    def _apply_filters(self, filters: Dict[str, Any]) -> pd.DataFrame:
        sub = self.df
        for col, val in filters.items():
            if col not in sub.columns:
                raise ValueError(f"Column '{col}' is not present in the dataset.")
            sub = sub[sub[col] == val]
        return sub

    def execute(self, plan: QueryPlan, state: FilterState) -> ExecutionResult:
        applied = dict(state.filters)

        if plan.operation == "unsupported":
            return ExecutionResult(
                status="blocked",
                applied_filters=applied,
                reason=plan.refusal_reason or "Operation is not supported in read-only mode.",
            )

        try:
            filtered = self._apply_filters(applied)
        except ValueError as exc:
            return ExecutionResult(
                status="error",
                applied_filters=applied,
                reason=str(exc),
            )

        rows_in_scope = int(len(filtered))

        if plan.operation == "reset_filters":
            preview_cols = [c for c in SAFE_DISPLAY_COLUMNS if c in filtered.columns] or list(filtered.columns)
            records = filtered[preview_cols].head(5).to_dict(orient="records")
            return ExecutionResult(
                status="ok",
                applied_filters=applied,
                summary={
                    "explanation": f"Filters reset. Showing overview across {rows_in_scope:,} rows.",
                    "rows_in_scope": rows_in_scope,
                },
                records=records,
            )

        if plan.operation == "filter":
            preview_cols = [c for c in SAFE_DISPLAY_COLUMNS if c in filtered.columns] or list(filtered.columns)
            records = filtered[preview_cols].head(self.max_records).to_dict(orient="records")
            return ExecutionResult(
                status="ok",
                applied_filters=applied,
                summary={
                    "explanation": f"Filtered dataset to {rows_in_scope:,} matching rows.",
                    "rows_in_scope": rows_in_scope,
                },
                records=records,
            )

        if plan.operation == "describe":
            num_cols = [c for c in self.schema.metrics if c in filtered.columns]
            if not num_cols:
                num_cols = list(filtered.select_dtypes(include="number").columns)
            desc = filtered[num_cols].describe().round(2).reset_index().rename(columns={"index": "Statistic"})
            return ExecutionResult(
                status="ok",
                applied_filters=applied,
                summary={
                    "explanation": f"Summary statistics across {rows_in_scope:,} rows.",
                    "rows_in_scope": rows_in_scope,
                },
                records=desc.to_dict(orient="records"),
            )

        if plan.operation in ("group_agg", "top_k"):
            metric = plan.metric or "Sales"
            agg_func = plan.aggregation or "sum"

            if metric not in self.schema.metrics or metric not in filtered.columns:
                return ExecutionResult(
                    status="blocked",
                    applied_filters=applied,
                    reason=f"Metric '{metric}' is not allowlisted. Allowed metrics: {', '.join(self.schema.metrics)}.",
                )
            if agg_func not in self.schema.aggregations:
                return ExecutionResult(
                    status="blocked",
                    applied_filters=applied,
                    reason=f"Aggregation '{agg_func}' is not allowlisted.",
                )

            if rows_in_scope == 0:
                return ExecutionResult(
                    status="error",
                    applied_filters=applied,
                    reason="No rows match the active filters for this aggregation.",
                )

            if not plan.target_columns:
                val = getattr(filtered[metric], agg_func)()
                if pd.isna(val):
                    val = 0.0
                scalar = round(float(val), 2) if agg_func != "count" else int(val)
                label = f"{agg_func.capitalize()} {metric}"
                return ExecutionResult(
                    status="ok",
                    applied_filters=applied,
                    summary={
                        "explanation": f"{label} across {rows_in_scope:,} rows is {scalar:,}.",
                        "rows_in_scope": rows_in_scope,
                        "metric": metric,
                        "aggregation": agg_func,
                        "value": scalar,
                    },
                    records=[{label: scalar}],
                )

            group_cols: List[str] = []
            for col in plan.target_columns:
                if col not in self.schema.group_by or col not in filtered.columns:
                    return ExecutionResult(
                        status="blocked",
                        applied_filters=applied,
                        reason=f"Group-by column '{col}' is not allowlisted. Allowed: {', '.join(self.schema.group_by)}.",
                    )
                group_cols.append(col)

            grouped_df = (
                filtered.groupby(group_cols, as_index=False)[metric]
                .agg(agg_func)
            )
            ascending = plan.sort_direction == "asc"
            grouped_df = grouped_df.sort_values(by=metric, ascending=ascending)
            if plan.operation == "top_k" and plan.k is not None:
                if plan.k <= 0:
                    return ExecutionResult(
                        status="error",
                        applied_filters=applied,
                        reason="Top-K value must be a positive integer.",
                    )
                grouped_df = grouped_df.head(plan.k)
            else:
                grouped_df = grouped_df.head(self.max_records)

            if metric != "count" and agg_func != "count":
                grouped_df[metric] = grouped_df[metric].round(2)

            records = grouped_df.to_dict(orient="records")
            top_summary = ""
            if records:
                top_summary = " Top row: " + ", ".join(f"{k}={v}" for k, v in records[0].items()) + "."

            return ExecutionResult(
                status="ok",
                applied_filters=applied,
                summary={
                    "explanation": f"Computed {agg_func}({metric}) grouped by {', '.join(group_cols)} across {rows_in_scope:,} rows.{top_summary}",
                    "rows_in_scope": rows_in_scope,
                },
                records=records,
            )

        return ExecutionResult(
            status="blocked",
            applied_filters=applied,
            reason=f"Unsupported operation '{plan.operation}'.",
        )