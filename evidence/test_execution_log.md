# P12 - Test Execution Log

## Test Environment

- Project: Natural-Language Data Analytics Assistant
- Dataset: data/sample.csv (Superstore)
- Test framework: pytest
- Test command: python -m pytest -v
- Full test suite result: 84 passed
- Execution date: 10 December 2026

## Individual Test Executions

The following cases are taken from the actual pytest execution output.

| No. | Test Case | Expected Behaviour | Actual Result | Status |
|---|---|---|---|---|
| 1 | test_sales_by_region | Calculate sales grouped by region | Test passed | PASS |
| 2 | test_top_five_products | Return the top five products | Test passed | PASS |
| 3 | test_invalid_aggregation | Reject unsupported aggregation | Test passed | PASS |
| 4 | test_invalid_sort_direction | Reject invalid sort direction | Test passed | PASS |
| 5 | test_invalid_filter_operator | Reject unsupported filter operator (!=) | Test passed | PASS |
| 6 | test_invalid_numeric_filter_value | Reject invalid numeric filter value | Test passed | PASS |
| 7 | test_invalid_column_is_rejected | Reject non-allowlisted column | Test passed | PASS |
| 8 | test_invalid_operation_is_blocked | Block unsupported operation | Test passed | PASS |
| 9 | test_reset_filters | Clear active filters successfully | Test passed | PASS |

## Negative Test Coverage

Negative test cases verify that the system safely handles invalid inputs.

- Unsupported aggregation is rejected.
- Invalid sorting direction is rejected.
- Unsupported filter operator is rejected.
- Invalid numeric filter value is rejected.
- Non-allowlisted columns are rejected.
- Unsupported operations are blocked.
- Invalid Top-K values are rejected.

## Full Automated Test Suite

Command executed:

    python -m pytest -v

Actual result:

    84 passed in 2.78s

No test failures were reported.

## Evidence Note

The individual test names and results above are based on the recorded pytest output. The PASS status means the test's expected behaviour was satisfied; it does not mean invalid inputs were accepted.
