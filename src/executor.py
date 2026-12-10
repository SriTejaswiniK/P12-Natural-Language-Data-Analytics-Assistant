"""Allowlisted, read-only Pandas execution engine for P12."""

from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .allowlist import (
    ALLOWED_COLUMNS,
    validate_aggregation,
    validate_column,
    validate_operation,
    validate_operator,
    validate_sort_direction,
)

from .contracts import DatasetSchema, ExecutionResult, FilterCondition, FilterState, QueryPlan

DISTINCT_TARGETS = {"Order ID", "Customer ID"}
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
    """Execute structured query plans against a DataFrame safely."""

    def __init__(
        self,
        df: pd.DataFrame,
        schema: Optional[DatasetSchema] = None,
        max_records: int = 25,
    ) -> None:

        if not isinstance(df, pd.DataFrame):
            raise TypeError("df must be a pandas DataFrame")

        if (
            not isinstance(max_records, int)
            or isinstance(max_records, bool)
            or max_records < 1
        ):
            raise ValueError("max_records must be a positive integer")

        self.df = self._prepare_dataframe(df)
        self.schema = schema or DatasetSchema()
        self.max_records = max_records

    # ---------------------------------------------------------
    # DATASET PREPARATION
    # ---------------------------------------------------------

    @staticmethod
    def _prepare_dataframe(df: pd.DataFrame) -> pd.DataFrame:

        out = df.copy()

        for column in ("Order Date", "Ship Date"):
            if column in out.columns:
                out[column] = pd.to_datetime(
                    out[column],
                    errors="coerce"
                )

        if "Order Date" in out.columns:

            if "Year" not in out.columns:
                out["Year"] = out["Order Date"].dt.year

            if "Month" not in out.columns:
                out["Month"] = out["Order Date"].dt.month

        return out

    def set_schema(self, schema: DatasetSchema) -> None:

        if not isinstance(schema, DatasetSchema):
            raise TypeError("schema must be a DatasetSchema")

        self.schema = schema

    # ---------------------------------------------------------
    # FILTER COLUMN VALIDATION
    # ---------------------------------------------------------

    def _canonical_filter_column(self, column: Any) -> str:

        canonical = self.schema.canonical_filter_column(column)

        if canonical is None:
            raise ValueError(
                "Filter column is not allowlisted: {}".format(column)
            )

        if canonical not in self.df.columns:
            raise ValueError(
                "Filter column is not present in the dataset: {}".format(
                    canonical
                )
            )

        return canonical

    # ---------------------------------------------------------
    # FILTER VALUE TYPE VALIDATION
    # ---------------------------------------------------------

    @staticmethod
    def _coerce_filter_value(
        series: pd.Series,
        value: Any,
        column: str
    ) -> Any:

        if value is None:
            raise ValueError(
                "Filter value cannot be empty for column: {}".format(column)
            )

        # Date validation
        if pd.api.types.is_datetime64_any_dtype(series):

            converted = pd.to_datetime(value, errors="coerce")

            if pd.isna(converted):
                raise ValueError(
                    "Invalid date value for column: {}".format(column)
                )

            return converted

        # Boolean validation
        if pd.api.types.is_bool_dtype(series):

            if not isinstance(value, bool):
                raise ValueError(
                    "Invalid boolean value for column: {}".format(column)
                )

            return value

        # Numeric validation
        if pd.api.types.is_numeric_dtype(series):

            if isinstance(value, bool):
                raise ValueError(
                    "Invalid numeric value for column: {}".format(column)
                )

            converted = pd.to_numeric(value, errors="coerce")

            if pd.isna(converted):
                raise ValueError(
                    "Invalid numeric value for column: {}".format(column)
                )

            return converted

        # Text validation
        if not isinstance(value, str):
            raise ValueError(
                "Invalid text value for column: {}".format(column)
            )

        return value

    # ---------------------------------------------------------
    # APPLY FILTER CONDITION
    # ---------------------------------------------------------

    def _apply_condition(
        self,
        data: pd.DataFrame,
        condition: FilterCondition
    ) -> pd.DataFrame:

        if isinstance(condition, dict):

            column = condition.get("column")
            value = condition.get("value")

            operator = condition.get(
                "op",
                condition.get("operator", "==")
            )

        else:

            column = getattr(condition, "column", None)
            value = getattr(condition, "value", None)
            operator = getattr(condition, "op", "==")

        if not validate_operator(operator):
            raise ValueError(
                "Invalid comparison operator; only == is supported."
            )

        column = self._canonical_filter_column(column)

        converted = self._coerce_filter_value(
            data[column],
            value,
            column
        )

        return data.loc[data[column] == converted].copy()

    # ---------------------------------------------------------
    # APPLY MEMORY FILTERS
    # ---------------------------------------------------------

    def _apply_state_filters(
        self,
        filters: Dict[str, Any]
    ) -> pd.DataFrame:

        data = self.df.copy()

        for column, value in filters.items():

            condition = FilterCondition(
                column,
                value,
                "=="
            )

            data = self._apply_condition(data, condition)

        return data

    # ---------------------------------------------------------
    # SAFE RECORD CONVERSION
    # ---------------------------------------------------------

    @staticmethod
    def _clean_records(
        frame: pd.DataFrame,
        limit: int = 100
    ) -> List[Dict[str, Any]]:

        records = frame.head(limit).to_dict(orient="records")

        clean = []

        for record in records:

            row = {}

            for key, value in record.items():

                if pd.isna(value):
                    row[key] = None

                elif isinstance(value, pd.Timestamp):
                    row[key] = value.isoformat()

                elif hasattr(value, "item"):
                    row[key] = value.item()

                else:
                    row[key] = value

            clean.append(row)

        return clean

    # ---------------------------------------------------------
    # MAIN EXECUTION FUNCTION
    # ---------------------------------------------------------

    def execute(
        self,
        plan: QueryPlan,
        state: Optional[FilterState] = None
    ) -> ExecutionResult:

        applied = {}

        try:

            operation = getattr(plan, "operation", None)

            # Validate operation
            if not validate_operation(operation):

                return ExecutionResult(
                    "blocked",
                    {},
                    reason="This operation is not permitted."
                )

            if operation == "unsupported":

                return ExecutionResult(
                    "blocked",
                    {},
                    reason=(
                        getattr(plan, "refusal_reason", None)
                        or "This request is not supported."
                    )
                )

            # Validate filter operators before converting to state.
            # This prevents != and other unsupported operators being
            # silently treated as equality filters.

            plan_filters = getattr(plan, "filters", []) or []

            for condition in plan_filters:

                if isinstance(condition, dict):

                    operator = condition.get(
                        "op",
                        condition.get("operator", "==")
                    )

                else:
                    operator = getattr(condition, "op", "==")

                if not validate_operator(operator):

                    raise ValueError(
                        "Invalid comparison operator; only == is supported."
                    )

            # Get proposed memory state
            if state is not None:

                if not isinstance(state, FilterState):
                    raise TypeError("state must be a FilterState")

                applied = dict(state.filters)

            elif operation != "reset_filters":

                for condition in plan_filters:

                    if isinstance(condition, dict):

                        column = condition.get("column")
                        value = condition.get("value")

                    else:

                        column = condition.column
                        value = condition.value

                    applied[column] = value

            # Reset filters
            if operation == "reset_filters":
                applied = {}

            # Apply active filters
            filtered = self._apply_state_filters(applied)

            rows_in_scope = int(len(filtered))

            # -------------------------------------------------
            # FILTER OPERATION
            # -------------------------------------------------

            if operation in ("filter", "reset_filters"):

                columns = [
                    column
                    for column in SAFE_DISPLAY_COLUMNS
                    if column in filtered.columns
                ]

                if not columns:
                    columns = list(filtered.columns)

                limit = (
                    5
                    if operation == "reset_filters"
                    else self.max_records
                )

                if operation == "reset_filters":

                    explanation = (
                        "Filters reset. Showing overview across "
                        "{:,} rows.".format(rows_in_scope)
                    )

                else:

                    explanation = (
                        "Filtered dataset to {:,} matching rows.".format(
                            rows_in_scope
                        )
                    )

                return ExecutionResult(
                    "ok",
                    applied,
                    {
                        "explanation": explanation,
                        "rows_in_scope": rows_in_scope
                    },
                    self._clean_records(filtered[columns], limit)
                )

            # -------------------------------------------------
            # DATASET DESCRIPTION
            # -------------------------------------------------

            if operation == "describe":

                requested = list(
                    getattr(plan, "target_columns", []) or []
                )

                if requested:

                    for column in requested:

                        if (
                            not validate_column(column)
                            or column not in filtered.columns
                        ):

                            raise ValueError(
                                "Column is not allowed: {}".format(column)
                            )

                    numeric = filtered.select_dtypes(
                        include="number"
                    )

                    invalid = [
                        column
                        for column in requested
                        if column not in numeric.columns
                    ]

                    if invalid:

                        raise ValueError(
                            "Describe requires numeric columns: {}".format(
                                invalid
                            )
                        )

                    numeric = numeric[requested]

                else:

                    metric_columns = [
                        column
                        for column in self.schema.metrics
                        if column in filtered.columns
                    ]

                    if metric_columns:
                        numeric = filtered[metric_columns]
                    else:
                        numeric = filtered.select_dtypes(
                            include="number"
                        )

                desc = (
                    numeric.describe()
                    .round(2)
                    .rename_axis("Statistic")
                    .reset_index()
                )

                return ExecutionResult(
                    "ok",
                    applied,
                    {
                        "explanation": (
                            "Summary statistics across {:,} rows.".format(
                                rows_in_scope
                            )
                        ),
                        "rows_in_scope": rows_in_scope
                    },
                    self._clean_records(desc)
                )

            # -------------------------------------------------
            # GROUP AGGREGATION AND TOP K
            # -------------------------------------------------

            if operation in ("group_agg", "top_k"):

                metric = getattr(plan, "metric", None) or "Sales"

                aggregation = (
                    getattr(plan, "aggregation", None) or "sum"
                )

                # Metric validation
                
                if (
                    metric not in self.schema.metrics
                    or metric not in filtered.columns
                ):

                    return ExecutionResult(
                        "blocked",
                        applied,
                        reason=(
                            "Metric {!r} is not allowlisted. "
                            "Allowed metrics: {}.".format(
                                metric,
                                ", ".join(self.schema.metrics)
                            )
                        )
                    )

                # Aggregation validation
                if (
                    not validate_aggregation(aggregation)
                    or aggregation not in self.schema.aggregations
                ):

                    return ExecutionResult(
                        "blocked",
                        applied,
                        reason="Aggregation is not allowlisted."
                    )

                if (
                    aggregation != "count"
                    and not pd.api.types.is_numeric_dtype(
                        filtered[metric]
                    )
                ):

                    raise ValueError("Metric must be numeric.")

                if rows_in_scope == 0:

                    return ExecutionResult(
                        "error",
                        applied,
                        reason=(
                            "No rows match the active filters "
                            "for this analysis."
                        )
                    )

                group_columns = list(
                    getattr(plan, "target_columns", []) or []
                )

                # Overall aggregation without grouping
                if not group_columns:

                    value = getattr(filtered[metric], aggregation)()

                    scalar = (
                        int(value)
                        if aggregation in ("count", "nunique")                        
                        else round(float(value), 2)
                    )

                    if aggregation == "nunique":
                        label = "Distinct {}".format(metric)
                    else:
                        label = "{} {}".format(aggregation.capitalize(), metric)          
                        
                    return ExecutionResult(
                        "ok",
                        applied,
                        {
                            "explanation": (
                                "{} across {:,} rows is {:,}.".format(
                                    label,
                                    rows_in_scope,
                                    scalar
                                )
                            ),
                            "rows_in_scope": rows_in_scope,
                            "metric": metric,
                            "aggregation": aggregation,
                            "value": scalar
                        },
                        [{label: scalar}]
                    )

                # Group-by validation
                for column in group_columns:

                    if (
                        column not in self.schema.group_by
                        or column not in filtered.columns
                    ):

                        return ExecutionResult(
                            "blocked",
                            applied,
                            reason="Column is not allowed: {}".format(
                                column
                            )
                        )

                # Perform aggregation
                grouped = (
                    filtered.groupby(
                        group_columns,
                        dropna=False,
                        as_index=False
                    )[metric]
                    .agg(aggregation)
                )

                # Sort validation
                direction = getattr(
                    plan,
                    "sort_direction",
                    "desc"
                )

                if not validate_sort_direction(direction):

                    raise ValueError(
                        "Sort direction must be asc or desc."
                    )
                
                if operation == "group_agg" and set(group_columns) <= {"Year", "Month"}:
                    grouped = grouped.sort_values(group_columns, ascending=True)   # trends: chronological
                else:
                    grouped = grouped.sort_values(
                        metric,
                        ascending=(direction == "asc")
                    )

                # Top K validation
                if operation == "top_k":

                    k = getattr(plan, "k", None)

                    if (
                        not isinstance(k, int)
                        or isinstance(k, bool)
                    ):

                        raise ValueError(
                            "K must be an integer."
                        )

                    if not 1 <= k <= 100:

                        raise ValueError(
                            "K must be between 1 and 100."
                        )

                    grouped = grouped.head(k)

                else:

                    grouped = grouped.head(self.max_records)

                if aggregation != "count":

                    grouped[metric] = grouped[metric].round(2)

                records = self._clean_records(grouped)

                top_text = ""

                is_trend = operation == "group_agg" and set(group_columns) <= {"Year", "Month"}

                if records and not is_trend:

                    top_text = " Top row: " + ", ".join(
                        "{}={}".format(key, value)
                        for key, value in records[0].items()
                    ) + "."

                return ExecutionResult(
                    "ok",
                    applied,
                    {
                        "explanation": (
                            "Computed {}({}) grouped by {} "
                            "across {:,} rows.{}".format(
                                aggregation,
                                metric,
                                ", ".join(group_columns),
                                rows_in_scope,
                                top_text
                            )
                        ),
                        "rows_in_scope": rows_in_scope
                    },
                    records
                )

            return ExecutionResult(
                "blocked",
                applied,
                reason="Unsupported operation {!r}.".format(operation)
            )

        except Exception as exc:

            return ExecutionResult(
                "error",
                applied,
                reason=str(exc)
            )


# =============================================================
# BACKWARD COMPATIBILITY FOR MEMBER 2 TESTS
# =============================================================

class SafeExecutor(SafeDataframeExecutor):
    """Backward-compatible path-based executor."""

    def __init__(
        self,
        dataset_path: str,
        max_records: int = 25
    ) -> None:

        frame = pd.read_csv(
            Path(dataset_path),
            encoding="cp1252"
        )

        legacy_schema = DatasetSchema().extended(
            group_by=["Product Name"],
            filter_columns=list(ALLOWED_COLUMNS)
        )

        super().__init__(
            frame,
            schema=legacy_schema,
            max_records=max_records
        )

    def execute(
        self,
        plan: QueryPlan,
        filter_state: Optional[FilterState] = None
    ) -> ExecutionResult:

        result = super().execute(plan, filter_state)

        # Preserve original Member 2 test expectations.
        # Invalid columns and allowlist violations return errors.

        if result.status == "blocked" and result.reason:

            reason = result.reason.lower()

            if (
                "allowlisted" in reason
                or "not allowlisted" in reason
                or "column is not allowed" in reason
            ):

                return ExecutionResult(
                    "error",
                    result.applied_filters,
                    result.summary,
                    result.records,
                    result.reason
                )

        return result