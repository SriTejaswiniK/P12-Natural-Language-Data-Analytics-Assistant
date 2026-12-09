
import pandas as pd

from .allowlist import (
    validate_operation,
    validate_column,
    validate_operator,
    validate_aggregation,
    validate_sort_direction,
)
from .contracts import ExecutionResult


class SafeExecutor:
    """Allowlisted, read-only Pandas execution engine."""

    def __init__(self, dataset_path):
        self.df = pd.read_csv(dataset_path, encoding="cp1252")

        # Convert date columns.
        for column in ("Order Date", "Ship Date"):
            if column in self.df.columns:
                self.df[column] = pd.to_datetime(
                    self.df[column], errors="coerce"
                )

        # Create derived date columns.
        self.df["Year"] = self.df["Order Date"].dt.year
        self.df["Month"] = self.df["Order Date"].dt.month

    # ---------------------------------------------------------
    # COLUMN VALIDATION
    # ---------------------------------------------------------

    def _check_column(self, column):
        if not isinstance(column, str) or not validate_column(column):
            raise ValueError(f"Column is not allowed: {column}")

        if column not in self.df.columns:
            raise ValueError(f"Column does not exist: {column}")

    # ---------------------------------------------------------
    # FILTER VALUE TYPE VALIDATION
    # ---------------------------------------------------------

    def _validate_filter_value(self, series, value, column):
        """Validate and convert filter values to match column dtype."""

        if value is None:
            raise ValueError(
                f"Filter value cannot be empty for column: {column}"
            )

        # Date columns.
        if pd.api.types.is_datetime64_any_dtype(series):
            converted = pd.to_datetime(value, errors="coerce")

            if pd.isna(converted):
                raise ValueError(
                    f"Invalid date value for column: {column}"
                )

            return converted

        # Numeric columns.
        if pd.api.types.is_numeric_dtype(series):
            if isinstance(value, bool):
                raise ValueError(
                    f"Invalid numeric value for column: {column}"
                )

            converted = pd.to_numeric(value, errors="coerce")

            if pd.isna(converted):
                raise ValueError(
                    f"Invalid numeric value for column: {column}"
                )

            return converted

        # Boolean columns.
        if pd.api.types.is_bool_dtype(series):
            if not isinstance(value, bool):
                raise ValueError(
                    f"Invalid boolean value for column: {column}"
                )

            return value

        # Text and categorical columns.
        if (
            pd.api.types.is_string_dtype(series)
            or pd.api.types.is_object_dtype(series)
            or isinstance(series.dtype, pd.CategoricalDtype)
        ):
            if not isinstance(value, str):
                raise ValueError(
                    f"Invalid text value for column: {column}"
                )

            return value

        raise ValueError(
            f"Unsupported data type for column: {column}"
        )

    # ---------------------------------------------------------
    # FILTER EXECUTION
    # ---------------------------------------------------------

    def _apply_filter(self, data, condition):
        """Apply an allowlisted equality filter."""

        if isinstance(condition, dict):
            column = condition.get("column")
            operator = condition.get(
                "op", condition.get("operator", "==")
            )
            value = condition.get("value")

        else:
            column = getattr(condition, "column", None)
            operator = getattr(condition, "op", "==")
            value = getattr(condition, "value", None)

        self._check_column(column)

        if not validate_operator(operator):
            raise ValueError("Invalid comparison operator.")

        series = data[column]

        value = self._validate_filter_value(
            series, value, column
        )

        return data.loc[series == value].copy()

    # ---------------------------------------------------------
    # MAIN EXECUTION FUNCTION
    # ---------------------------------------------------------

    def execute(self, query_plan, filter_state=None):
        """Execute a validated QueryPlan without modifying the dataset."""

        try:
            operation = query_plan.operation

            # Validate operation.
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

            # Reset filters.
            if operation == "reset_filters":
                return ExecutionResult(
                    status="ok",
                    applied_filters={},
                    summary={
                        "explanation": "Filters reset successfully."
                    }
                )

            data = self.df.copy()
            applied_filters = {}

            # -------------------------------------------------
            # APPLY MEMORY MANAGER FILTER STATE
            # -------------------------------------------------

            if filter_state is not None:

                for column, value in filter_state.filters.items():

                    condition = {
                        "column": column,
                        "value": value,
                        "op": "=="
                    }

                    data = self._apply_filter(data, condition)

                    applied_filters[column] = value

            # -------------------------------------------------
            # STANDALONE FILTER EXECUTION
            # -------------------------------------------------

            else:

                for condition in query_plan.filters:

                    data = self._apply_filter(data, condition)

                    if isinstance(condition, dict):
                        column = condition["column"]
                        value = condition["value"]
                    else:
                        column = condition.column
                        value = condition.value

                    applied_filters[column] = value

            # -------------------------------------------------
            # FILTER OPERATION
            # -------------------------------------------------

            if operation == "filter":

                result = data

            # -------------------------------------------------
            # GROUP AGGREGATION
            # -------------------------------------------------

            elif operation == "group_agg":

                columns = query_plan.target_columns
                metric = query_plan.metric
                aggregation = query_plan.aggregation

                self._check_column(metric)

                if not validate_aggregation(aggregation):
                    raise ValueError(
                        "Aggregation is not permitted."
                    )

                if aggregation != "count":
                    if not pd.api.types.is_numeric_dtype(data[metric]):
                        raise ValueError(
                            "Metric must be numeric."
                        )

                for column in columns:
                    self._check_column(column)

                if columns:

                    result = (
                        data.groupby(
                            columns, dropna=False
                        )[metric]
                        .agg(aggregation)
                        .reset_index()
                    )

                else:

                    value = getattr(
                        data[metric], aggregation
                    )()

                    result = pd.DataFrame([{
                        metric: value
                    }])

            # -------------------------------------------------
            # TOP K / BOTTOM K
            # -------------------------------------------------

            elif operation == "top_k":

                metric = query_plan.metric
                columns = query_plan.target_columns
                limit = query_plan.k
                direction = query_plan.sort_direction

                self._check_column(metric)

                if not columns:
                    raise ValueError(
                        "A grouping column is required."
                    )

                for column in columns:
                    self._check_column(column)

                if not pd.api.types.is_numeric_dtype(data[metric]):
                    raise ValueError(
                        "Metric must be numeric."
                    )

                if (
                    not isinstance(limit, int)
                    or isinstance(limit, bool)
                ):
                    raise ValueError(
                        "K must be an integer."
                    )

                if not 1 <= limit <= 100:
                    raise ValueError(
                        "K must be between 1 and 100."
                    )

                if not validate_sort_direction(direction):
                    raise ValueError(
                        "Sort direction must be asc or desc."
                    )

                result = (
                    data.groupby(
                        columns, dropna=False
                    )[metric]
                    .sum()
                    .reset_index()
                    .sort_values(
                        metric,
                        ascending=(direction == "asc")
                    )
                    .head(limit)
                )

            # -------------------------------------------------
            # DATASET DESCRIPTION
            # -------------------------------------------------

            elif operation == "describe":

                numeric = data.select_dtypes(
                    include="number"
                )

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
                            "Describe requires numeric columns: "
                            f"{invalid}"
                        )

                    numeric = numeric[columns]

                result = numeric.describe()

                result.index.name = "Statistic"

                result = result.reset_index()

            else:

                raise ValueError(
                    "Unsupported operation."
                )

            # -------------------------------------------------
            # CONVERT RESULTS INTO SAFE RECORDS
            # -------------------------------------------------

            records = result.head(100).to_dict(
                orient="records"
            )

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

            # -------------------------------------------------
            # RETURN SUCCESS RESULT
            # -------------------------------------------------

            return ExecutionResult(
                status="ok",
                applied_filters=applied_filters,
                records=clean_records,
                summary={
                    "explanation": (
                        "Analysis completed successfully."
                    ),
                    "rows_returned": len(result),
                    "rows_displayed": len(clean_records)
                }
            )

        # -----------------------------------------------------
        # SAFE ERROR HANDLING
        # -----------------------------------------------------

        except Exception as error:

            return ExecutionResult(
                status="error",
                applied_filters={},
                reason=str(error)
            )
