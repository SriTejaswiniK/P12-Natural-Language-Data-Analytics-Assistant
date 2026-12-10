
from .contracts import OPERATIONS, AGGREGATIONS, SORT_DIRECTIONS

# Allowed values are taken from contracts.py
ALLOWED_OPERATIONS = set(OPERATIONS)
ALLOWED_AGGREGATIONS = set(AGGREGATIONS)
ALLOWED_SORT_DIRECTIONS = set(SORT_DIRECTIONS)

# Only equality filters are allowed
ALLOWED_OPERATORS = {"=="}

# Columns that can be used in queries
ALLOWED_COLUMNS = {
    "Row ID", "Order ID", "Order Date", "Ship Date",
    "Ship Mode", "Customer ID", "Customer Name",
    "Segment", "Country", "City", "State",
    "Postal Code", "Region", "Product ID",
    "Category", "Sub-Category", "Product Name",
    "Sales", "Quantity", "Discount", "Profit",
    "Year", "Month"
}


# Check whether the operation is allowed
def validate_operation(operation):
    return operation in ALLOWED_OPERATIONS


# Check whether the column exists in the allowed list
def validate_column(column):
    return column in ALLOWED_COLUMNS


# Check whether the filter operator is allowed
def validate_operator(operator):
    return operator in ALLOWED_OPERATORS


# Check whether the aggregation is allowed
def validate_aggregation(aggregation):
    return aggregation in ALLOWED_AGGREGATIONS


# Check whether the sorting direction is allowed
def validate_sort_direction(direction):
    return direction in ALLOWED_SORT_DIRECTIONS
