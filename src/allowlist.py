
from .contracts import OPERATIONS, AGGREGATIONS, SORT_DIRECTIONS

# Use shared contracts as the single source of truth.
ALLOWED_OPERATIONS = set(OPERATIONS)

ALLOWED_AGGREGATIONS = set(AGGREGATIONS)

ALLOWED_SORT_DIRECTIONS = set(SORT_DIRECTIONS)

# Phase I supports equality filters only, as specified in contracts.py.
ALLOWED_OPERATORS = {"=="}

ALLOWED_COLUMNS = {
    "Row ID", "Order ID", "Order Date", "Ship Date",
    "Ship Mode", "Customer ID", "Customer Name",
    "Segment", "Country", "City", "State",
    "Postal Code", "Region", "Product ID",
    "Category", "Sub-Category", "Product Name",
    "Sales", "Quantity", "Discount", "Profit",
    "Year", "Month"
}


def validate_operation(operation):
    return operation in ALLOWED_OPERATIONS


def validate_column(column):
    return column in ALLOWED_COLUMNS


def validate_operator(operator):
    return operator in ALLOWED_OPERATORS


def validate_aggregation(aggregation):
    return aggregation in ALLOWED_AGGREGATIONS


def validate_sort_direction(direction):
    return direction in ALLOWED_SORT_DIRECTIONS
