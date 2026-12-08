
ALLOWED_OPERATIONS = {
    "filter",
    "group_agg",
    "top_k",
    "describe",
    "reset_filters",
    "unsupported"
}

ALLOWED_COLUMNS = {
    "Row ID", "Order ID", "Order Date", "Ship Date",
    "Ship Mode", "Customer ID", "Customer Name",
    "Segment", "Country", "City", "State",
    "Postal Code", "Region", "Product ID",
    "Category", "Sub-Category", "Product Name",
    "Sales", "Quantity", "Discount", "Profit",
    "Year", "Month"
}

ALLOWED_OPERATORS = {"=="}

ALLOWED_AGGREGATIONS = {
    "sum", "mean", "count", "max", "min"
}


def validate_operation(operation):
    return operation in ALLOWED_OPERATIONS


def validate_column(column):
    return column in ALLOWED_COLUMNS


def validate_operator(operator):
    return operator in ALLOWED_OPERATORS


def validate_aggregation(aggregation):
    return aggregation in ALLOWED_AGGREGATIONS
