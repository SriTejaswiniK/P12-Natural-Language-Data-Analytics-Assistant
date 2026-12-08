"""Day-0 contract lock: the three schemas every member codes against.

    FilterState      -> owned by Member 3 (memory), read by Member 2 (executor)
    QueryPlan        -> produced by Member 1 (intent parser), consumed by 2 and 3
    ExecutionResult  -> produced by Member 2 (executor), consumed by 1 and 4

Do NOT rename fields without telling the whole group. Plain dataclasses +
to_dict()/from_dict() so they can be logged, stored as JSON and mocked easily.
Compatible with Python 3.8+.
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
AGGREGATIONS = ["sum", "mean", "count", "max", "min"]
SORT_DIRECTIONS = ["asc", "desc"]
STATUSES = ["ok", "error", "blocked"]
#  ok       executed, result in records/summary
#  error    valid request but failed (no rows, unknown filter value, bad k ...)
#  blocked  request violates the allowlist (unknown column/operation, unsafe)


# ----- FilterState ------------------------------------------------------------
@dataclass
class FilterState:
    """Conversation context carried between turns."""
    filters: Dict[str, Any] = field(default_factory=dict)   # {"Region": "West", "Year": 2016}
    group_by: List[str] = field(default_factory=list)       # columns of the last analysis
    sort_direction: str = "desc"                            # "asc" | "desc"
    turn_count: int = 0

    def copy(self) -> "FilterState":
        return FilterState(dict(self.filters), list(self.group_by), self.sort_direction, self.turn_count)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "FilterState":
        return cls(dict(d.get("filters", {})), list(d.get("group_by", [])),
                   d.get("sort_direction", "desc"), int(d.get("turn_count", 0)))

    def describe(self) -> str:
        return ", ".join("{}={}".format(k, v) for k, v in self.filters.items()) or "no filters"


# ----- QueryPlan ----------------------------------------------------------------
@dataclass
class FilterCondition:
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
    def from_dict(cls, d: Dict[str, Any]) -> "QueryPlan":
        """Validating constructor (used for LLM output). Raises ValueError if invalid."""
        op = d.get("operation")
        if op not in OPERATIONS:
            raise ValueError("invalid operation: {!r}".format(op))
        metric = d.get("metric")
        if metric is not None and metric not in METRICS:
            raise ValueError("invalid metric: {!r}".format(metric))
        agg = d.get("aggregation", "sum")
        if agg not in AGGREGATIONS:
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
