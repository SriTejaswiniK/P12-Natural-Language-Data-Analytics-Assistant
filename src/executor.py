
import pandas as pd

from .allowlist import (
    validate_operation,
    validate_column,
    validate_operator,
    validate_aggregation
)
from .contracts import ExecutionResult


class SafeExecutor:
    """Allowlisted, read-only Pandas execution engine."""

    def __init__(self, dataset_path):
        self.df = pd.read_csv(dataset_path, encoding="cp1252")

        for column in ("Order Date", "Ship Date"):
            self.df[column] = pd.to_datetime(
                self.df[column], errors="coerce"
            )
        self.df["Year"] = self.df["Order Date"].dt.year
        self.df["Month"] = self.df["Order Date"].dt.month

        print("Superstore dataset loaded successfully!")

    def _check_column(self, column):
        if not isinstance(column, str) or not validate_column(column):
            raise ValueError(f"Column is not allowed: {column}")

        if column not in self.df.columns:
            raise ValueError(f"Column does not exist: {column}")

    def _apply_filter(self, data, condition):
        """Accept the team's FilterCondition or a compatible dictionary."""

        if isinstance(condition, dict):
            column = condition.get("column")
            operator = condition.get("op", condition.get("operator"))
            value = condition.get("value")
        else:
            column = getattr(condition, "column", None)
            operator = getattr(condition, "op", None)
            value = getattr(condition, "value", None)

        self._check_column(column)

        if not validate_operator(operator):
            raise ValueError("Invalid comparison operator.")

        series = data[column]

        if pd.api.types.is_datetime64_any_dtype(series):
            value = pd.to_datetime(value, errors="coerce")
            if pd.isna(value):
                raise ValueError("Invalid date value.")

        operations = {
            "==": lambda: series == value,
            "!=": lambda: series != value,
            ">": lambda: series > value,
            "<": lambda: series < value,
            ">=": lambda: series >= value,
            "<=": lambda: series <= value
        }

        try:
            return data.loc[operations[operator]()].copy()
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"Invalid value for column: {column}"
            ) from error

    def execute(self, query_plan, filter_state=None):
        """Execute a validated QueryPlan without modifying the dataset."""

        try:
            operation = query_plan.operation

            if not validate_operation(operation):
                return ExecutionResult(
                    status="blocked",
                    reason="This operation is not permitted."
                )

            if operation == "unsupported":
                return ExecutionResult(
                    status="blocked",
                    reason="This request is not supported."
                )

            if operation == "reset_filters":
                return ExecutionResult(
                    status="ok",
                    applied_filters={},
                    summary={"explanation": "Filters reset successfully."}
                )

            data = self.df.copy()
            applied_filters = {}

            # Apply the proposed conversation filter state.
            if filter_state is not None:
                for column, value in filter_state.filters.items():
                    condition = {
                        "column": column,
                        "value": value,
                        "op": "=="
                    }
                    data = self._apply_filter(data, condition)
                    applied_filters[column] = value

            else:
                # Standalone execution without MemoryManager.
                for condition in query_plan.filters:
                    data = self._apply_filter(data, condition)
                    if isinstance(condition, dict):
                        column = condition["column"]
                        value = condition["value"]
                    else:
                        column = condition.column
                        value = condition.value
                    applied_filters[column] = value

            # Filter operation
            if operation == "filter":
                result = data

            # Group aggregation, including overall aggregation.
            elif operation == "group_agg":
                columns = query_plan.target_columns
                metric = query_plan.metric
                aggregation = query_plan.aggregation

                self._check_column(metric)

                if not validate_aggregation(aggregation):
                    raise ValueError("Aggregation is not permitted.")

                if aggregation != "count":
                    if not pd.api.types.is_numeric_dtype(data[metric]):
                        raise ValueError("Metric must be numeric.")

                for column in columns:
                    self._check_column(column)

                if columns:
                    result = (
                        data.groupby(columns, dropna=False)[metric]
                        .agg(aggregation)
                        .reset_index()
                    )
                else:
                    value = getattr(data[metric], aggregation)()
                    result = pd.DataFrame([{
                        metric: value
                    }])

            # Top or bottom K groups.
            elif operation == "top_k":
                metric = query_plan.metric
                columns = query_plan.target_columns
                limit = query_plan.k
                direction = query_plan.sort_direction

                self._check_column(metric)

                if not columns:
                    raise ValueError("A grouping column is required.")

                for column in columns:
                    self._check_column(column)

                if not pd.api.types.is_numeric_dtype(data[metric]):
                    raise ValueError("Metric must be numeric.")

                if not isinstance(limit, int) or isinstance(limit, bool):
                    raise ValueError("K must be an integer.")

                if not 1 <= limit <= 100:
                    raise ValueError("K must be between 1 and 100.")

                if direction not in ("asc", "desc"):
                    raise ValueError("Sort direction must be asc or desc.")

                result = (
                    data.groupby(columns, dropna=False)[metric]
                    .sum()
                    .reset_index()
                    .sort_values(
                        metric,
                        ascending=(direction == "asc")
                    )
                    .head(limit)
                )

            # Dataset description.
            elif operation == "describe":
                numeric = data.select_dtypes(include="number")
                columns = query_plan.target_columns

                if columns:
                    for column in columns:
                        self._check_column(column)

                    invalid = [
                        column for column in columns
                        if column not in numeric.columns
                    ]
                    if invalid:
                        raise ValueError(
                            f"Describe requires numeric columns: {invalid}"
                        )

                    numeric = numeric[columns]

                result = numeric.describe()
                result.index.name = "Statistic"
                result = result.reset_index()

            else:
                raise ValueError("Unsupported operation.")

            records = result.head(100).to_dict(orient="records")
            clean_records = []

            for record in records:
                clean_record = {}

                for key, value in record.items():
                    if pd.isna(value):
                        clean_record[key] = None
                    elif isinstance(value, pd.Timestamp):
                        clean_record[key] = value.isoformat()
                    elif hasattr(value, "item"):
                        clean_record[key] = value.item()
                    else:
                        clean_record[key] = value

                clean_records.append(clean_record)

            return ExecutionResult(
                status="ok",
                applied_filters=applied_filters,
                records=clean_records,
                summary={
                    "explanation": "Analysis completed successfully.",
                    "rows_returned": len(result),
                    "rows_displayed": len(clean_records)
                }
            )

        except Exception as error:
            return ExecutionResult(
                status="error",
                applied_filters={},
                reason=str(error)
            )
