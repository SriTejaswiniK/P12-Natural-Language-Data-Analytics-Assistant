"""
Contracts

Defines the shared dataclasses — FilterState, QueryPlan, and ExecutionResult.
It also defines their allowed operation and status values and provides 
dictionary serialization for logging and JSON storage.

"""
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

# ----- Vocabulary shared by all modules ------------------------------------
OPERATIONS = ["filter", "group_agg", "top_k", "describe", "reset_filters", "unsupported"]
#  filter         add / update / remove filters only (no new analysis)
#  group_agg      aggregate a metric. target_columns == []  -> one overall number
#  top_k          top/bottom k groups of target_columns[0] by metric
#  describe       dataset overview / what can I ask
#  reset_filters  clear ALL active filters
#  unsupported    parser refused (unsafe / not understood). Executor is NOT called.

METRICS = ["Sales", "Profit", "Quantity", "Discount"]
AGGREGATIONS = ["sum", "mean", "count", "max", "min", "nunique"]
SORT_DIRECTIONS = ["asc", "desc"]
STATUSES = ["ok", "error", "blocked"]
#  ok       executed, result in records/summary
#  error    valid request but failed (no rows, unknown filter value, bad k ...)
#  blocked  request violates the allowlist (unknown column/operation, unsafe)

# ----- Dataset schema (dynamic part) --------------------------------------------
# The constants below are only the DEFAULTS (Superstore). A UI / caller can extend
# them at runtime with DatasetSchema.extended(...) or DatasetSchema.from_dataframe(...).
DEFAULT_VOCAB = {
    "Region": ["East", "West", "Central", "South"],
    "Category": ["Furniture", "Office Supplies", "Technology"],
    "Segment": ["Consumer", "Corporate", "Home Office"],
    "Ship Mode": ["Same Day", "First Class", "Second Class", "Standard Class"],
    "Sub-Category": ["Accessories", "Appliances", "Art", "Binders", "Bookcases", "Chairs",
                     "Copiers", "Envelopes", "Fasteners", "Furnishings", "Labels", "Machines",
                     "Paper", "Phones", "Storage", "Supplies", "Tables"],
}
DEFAULT_GROUP_BY = ["Region", "State", "City", "Category", "Sub-Category",
                    "Segment", "Ship Mode", "Year", "Month"]
DEFAULT_FILTER_COLUMNS = ["Region", "State", "City", "Category", "Sub-Category",
                          "Segment", "Ship Mode", "Year"]


def _merge_unique(base: List[str], extra: Optional[List[str]]) -> List[str]:
    """Base list followed by any extra items not already in it (order kept)."""
    return list(base) + [x for x in (extra or []) if x not in base]


@dataclass
class DatasetSchema:
    """What the app may analyse. Defaults == the original hard-coded Superstore lists.

    metrics         numeric columns that can be aggregated
    group_by        columns usable as group-by / top-k target
    filter_columns  columns usable in filters (equality only, see FilterCondition)
    vocab           column -> known values; lets the text parser spot "West" or "Texas"
    """
    metrics: List[str] = field(default_factory=lambda: list(METRICS))
    aggregations: List[str] = field(default_factory=lambda: list(AGGREGATIONS))
    group_by: List[str] = field(default_factory=lambda: list(DEFAULT_GROUP_BY))
    filter_columns: List[str] = field(default_factory=lambda: list(DEFAULT_FILTER_COLUMNS))
    vocab: Dict[str, List[Any]] = field(
        default_factory=lambda: {k: list(v) for k, v in DEFAULT_VOCAB.items()})

    def extended(self, metrics: Optional[List[str]] = None, group_by: Optional[List[str]] = None,
                 filter_columns: Optional[List[str]] = None,
                 vocab: Optional[Dict[str, List[Any]]] = None) -> "DatasetSchema":
        """New schema = this one + extras. A column given a vocab becomes filterable."""
        new_vocab = {k: list(v) for k, v in self.vocab.items()}
        for col, values in (vocab or {}).items():
            new_vocab[col] = list(values)
        filters = _merge_unique(_merge_unique(self.filter_columns, filter_columns), list(vocab or {}))
        return DatasetSchema(_merge_unique(self.metrics, metrics), list(self.aggregations),
                             _merge_unique(self.group_by, group_by), filters, new_vocab)

    @classmethod
    def from_dataframe(cls, df: Any, vocab_columns: Any = ("State",)) -> "DatasetSchema":
        """Defaults + value lists read from the data (e.g. State). Add "City" to vocab_columns if wanted."""
        found = {c: sorted(str(v) for v in df[c].dropna().unique())
                 for c in vocab_columns if c in df.columns}
        return cls().extended(vocab=found)

    def canonical_filter_column(self, column: Any) -> Optional[str]:
        """Case-insensitive match against filter_columns; None if the column is not allowed."""
        for c in self.filter_columns:
            if c.lower() == str(column).strip().lower():
                return c
        return None

    def canonical_value(self, column: str, value: Any) -> Any:
        """Fix the case of a known value ('west' -> 'West'). Unknown values pass through unchanged:
        whether a value really exists in the data is the executor's job. Year must be an int."""
        if column == "Year":
            return int(value)                                  # ValueError if not numeric
        for known in self.vocab.get(column, []):
            if str(known).lower() == str(value).strip().lower():
                return known
        return value

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DatasetSchema":
        base = cls()
        return cls(list(d.get("metrics", base.metrics)), list(d.get("aggregations", base.aggregations)),
                   list(d.get("group_by", base.group_by)),
                   list(d.get("filter_columns", base.filter_columns)),
                   {k: list(v) for k, v in d.get("vocab", base.vocab).items()})


# ----- FilterState ------------------------------------------------------------
@dataclass
class FilterState:
    """Conversation context carried between turns."""
    filters: Dict[str, Any] = field(default_factory=dict)   # {"Region": "West", "Year": 2016}
    group_by: List[str] = field(default_factory=list)       # columns of the last analysis
    sort_direction: str = "desc"                            # "asc" | "desc"
    turn_count: int = 0

    def copy(self) -> "FilterState":
        """Independent copy, so a previewed state can change without touching the saved one."""
        return FilterState(dict(self.filters), list(self.group_by), self.sort_direction, self.turn_count)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "FilterState":
        return cls(dict(d.get("filters", {})), list(d.get("group_by", [])),
                   d.get("sort_direction", "desc"), int(d.get("turn_count", 0)))

    def describe(self) -> str:
        """Short text for replies, e.g. 'Region=West, Year=2016' or 'no filters'."""
        return ", ".join("{}={}".format(k, v) for k, v in self.filters.items()) or "no filters"


# ----- QueryPlan ----------------------------------------------------------------
@dataclass
class FilterCondition:
    """One equality filter, e.g. Region == 'West'."""
    column: str
    value: Any
    op: str = "=="            # only equality is supported in Phase I

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class QueryPlan:
    """Structured output of the intent parser. Never contains code."""
    operation: str                                          # one of OPERATIONS
    target_columns: List[str] = field(default_factory=list)  # group-by column(s)
    filters: List[FilterCondition] = field(default_factory=list)  # filters ADDED/UPDATED this turn
    remove_filters: List[str] = field(default_factory=list)       # filter columns to DROP this turn
    metric: Optional[str] = None                            # one of METRICS
    aggregation: str = "sum"                                # one of AGGREGATIONS
    sort_direction: str = "desc"                            # one of SORT_DIRECTIONS
    k: Optional[int] = None                                 # for top_k
    refusal_reason: Optional[str] = None                    # only for 'unsupported'
    raw_text: str = ""                                      # original user message (for logs)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["filters"] = [f.to_dict() for f in self.filters]
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any], schema: Optional["DatasetSchema"] = None) -> "QueryPlan":
        """Validating constructor (used for LLM output). Raises ValueError if invalid.
        `schema` (optional) supplies the allowed metrics/aggregations; default = the module lists."""
        metrics = schema.metrics if schema else METRICS
        aggregations = schema.aggregations if schema else AGGREGATIONS
        op = d.get("operation")
        if op not in OPERATIONS:
            raise ValueError("invalid operation: {!r}".format(op))
        metric = d.get("metric")
        if metric is not None and metric not in metrics:
            raise ValueError("invalid metric: {!r}".format(metric))
        agg = d.get("aggregation", "sum")
        if agg not in aggregations:
            raise ValueError("invalid aggregation: {!r}".format(agg))
        direction = d.get("sort_direction", "desc")
        if direction not in SORT_DIRECTIONS:
            raise ValueError("invalid sort_direction: {!r}".format(direction))
        k = d.get("k")
        if k is not None:
            k = int(k)
        cols = d.get("target_columns", [])
        if not isinstance(cols, list) or not all(isinstance(c, str) for c in cols):
            raise ValueError("target_columns must be a list of strings")
        conds = []
        for f in d.get("filters", []):
            if not isinstance(f, dict) or "column" not in f or "value" not in f:
                raise ValueError("bad filter condition: {!r}".format(f))
            conds.append(FilterCondition(str(f["column"]), f["value"], f.get("op", "==")))
        return cls(op, list(cols), conds, [str(c) for c in d.get("remove_filters", [])],
                   metric, agg, direction, k, d.get("refusal_reason"), str(d.get("raw_text", "")))


# ----- ExecutionResult -----------------------------------------------------------
@dataclass
class ExecutionResult:
    """Returned by the pandas executor. Never raises for user mistakes."""
    status: str                                             # "ok" | "error" | "blocked"
    applied_filters: Dict[str, Any] = field(default_factory=dict)
    summary: Dict[str, Any] = field(default_factory=dict)   # e.g. {"explanation": "...", "rows_in_scope": 1234}
    records: List[Dict[str, Any]] = field(default_factory=list)
    reason: Optional[str] = None                            # SAFE message for error/blocked (no stack traces)

    def __post_init__(self) -> None:
        """Reject any status other than ok, error or blocked."""
        if self.status not in STATUSES:
            raise ValueError("invalid status: {!r}".format(self.status))

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ExecutionResult":
        return cls(d["status"], dict(d.get("applied_filters", {})), dict(d.get("summary", {})),
                   list(d.get("records", [])), d.get("reason"))
