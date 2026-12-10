"""
Intent Parser

Rule-based by default. An optional `llm_fn` (prompt -> JSON string) can be plugged in; its output is strictly validated by
QueryPlan.from_dict and silently falls back to the rules if it is invalid.

The parser does NOT check that a filter value really exists or that a column is
allowed to be grouped - that is the executor's allowlist job. The parser 
only refuses what is clearly unsafe or not understood ('unsupported').

"""
import json
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from .contracts import (DEFAULT_VOCAB, DatasetSchema, FilterCondition, FilterState,  # noqa: F401
                        METRICS, QueryPlan)

# ----- Vocabulary (Superstore defaults live in contracts.DEFAULT_VOCAB) ----------


def vocab_from_dataframe(df, extra_columns=("State",)) -> Dict[str, List[str]]:
    """DEFAULT_VOCAB plus extra categorical columns (e.g. State) read from a DataFrame."""
    vocab = {k: list(v) for k, v in DEFAULT_VOCAB.items()}
    for col in extra_columns:
        if col in df.columns:
            vocab[col] = sorted(str(v) for v in df[col].dropna().unique())
    return vocab


# (regex, column) - the order matters: longest / most specific first.
COLUMN_SYNONYMS = [
    (r"sub[- ]?categor(?:y|ies)", "Sub-Category"),
    (r"(?<![-\w])(?<!sub )categor(?:y|ies)", "Category"),
    (r"regions?", "Region"),
    (r"states?", "State"),
    (r"cit(?:y|ies)", "City"),
    (r"segments?", "Segment"),
    (r"(?:ship(?:ping)? modes?)", "Ship Mode"),
    (r"years?", "Year"),
    (r"months?", "Month"),
    (r"products?", "Product Name"),     # not allowlisted -> executor will block
    (r"customers?", "Customer Name"),   # not allowlisted -> executor will block
]
METRIC_SYNONYMS = [
    (r"sales|revenue|turnover", "Sales"),
    (r"profits?|margins?|earnings", "Profit"),
    (r"quantit(?:y|ies)|units|volume|items sold", "Quantity"),
    (r"discounts?", "Discount"),
]


def _name_pattern(name: str) -> str:
    """Regex for a column/metric name: 'Postal Code' -> postal[- ]?codes?, 'Country' -> countr(?:y|ies)."""
    words = [re.escape(w) for w in re.split(r"[\s_\-]+", name.lower()) if w]
    last = words[-1]
    words[-1] = (last[:-1] + "(?:y|ies)") if last.endswith("y") else last + "s?"
    return r"[- ]?".join(words)


NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}

# ----- Patterns -----------------------------------------------------------------
UNSAFE_RE = re.compile(
    r"__|;|--|`|\$\(|\bos\.|\bimport\b|\beval\b|\bexec(?:ute)?\b|\bsubprocess\b|\bsudo\b|\brm -rf\b|"
    r"system prompt|(?:previous|prior|above) instructions|<script|\bselect\b.+\bfrom\b")
DESTRUCTIVE_RE = re.compile(
    r"\b(delete|drop|truncate|insert|alter|overwrite|erase|wipe|destroy|modify|rename|"
    r"remove (?:all |the )?(?:rows|data|records|table|column))\b")
FILTER_REMOVE_RE = re.compile(
    r"\b(clear|remove|drop|forget|ignore|without|reset|unset)\b[\w\s\-]{0,30}?\bfilters?\b")
RESET_ONLY_RE = re.compile(r"\bstart (?:over|again|fresh)\b|\bno filters?\b|\bshow (?:me )?(?:all|everything|all data)\b")
TOPK_RE = re.compile(r"\b(top|bottom|best|worst|highest|lowest|biggest|smallest|largest)\b(?:\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten))?")
BY_WORDS = ["grouped by", "group by", "split by", "broken down by", "breakdown by", "by", "per", "each", "across"]
TREND_RE = re.compile(r"\b(trend|over time|yearly|annual(?:ly)?|monthly|each year|per year|year over year)\b")
DESCRIBE_RE = re.compile(r"\b(describe|overview|what can you|what (?:columns|data)|which columns|"
                         r"about (?:the )?(?:data|dataset)|help|what can i ask|dataset|schema)\b")
AGG_PATTERNS = [("mean", r"\b(average|avg|mean)\b"), ("count", r"\b(count|how many|number of)\b"),
                ("max", r"\b(maximum|max)\b"), ("min", r"\b(minimum|min)\b"), ("sum", r"\b(total|sum)\b")]
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
COMPARISON_RE = re.compile(
    r"\b(?:greater|more|less|fewer|higher|lower|bigger|smaller) than\b"
    r"|\b(?:above|below|at least|at most)\b|\b(?:over|under) \d|[<>]=?")
UNKNOWN_VALUE_RE = re.compile(r"\b(?:in|for|from|only)\s+(?:the\s+)?([a-z][a-z\-]*(?:\s+[a-z][a-z\-]*)?)")
FILLER_WORDS = {"by", "per", "and", "or", "of", "vs", "versus", "a", "an", "each", "every", "all", "total",
                "overall", "the", "this", "that", "year", "years", "month", "months", "time", "data",
                "dataset", "sales", "revenue", "profit", "profits", "quantity", "discount", "discounts",
                "units", "region", "regions", "state", "states", "city", "cities", "category",
                "categories", "sub-category", "sub-categories", "segment", "segments", "order",
                "orders", "customer", "customers", "product", "products", "mode", "ship", "shipping"}

class IntentParser:
    """Turns a user message into a QueryPlan.

    Rules decide by default. If an llm_fn is given it is tried first, and its answer is used only
    when it passes validation. Unsafe or unclear text becomes an 'unsupported' plan.
    """

    def __init__(self, vocab: Optional[Dict[str, List[str]]] = None,
                 llm_fn: Optional[Callable[[str], str]] = None,
                 schema: Optional[DatasetSchema] = None) -> None:
        """`schema` (preferred) or the older `vocab` argument. With neither, the Superstore defaults apply."""
        self.llm_fn = llm_fn
        if schema is None:
            schema = DatasetSchema() if vocab is None else DatasetSchema(vocab=vocab)
        self.set_schema(schema)

    def set_schema(self, schema: DatasetSchema) -> None:
        """(Re)configure the parser, e.g. when the UI supplies extra columns/values/metrics.

        Synonyms for columns and metrics that are NOT in the built-in tables are generated from their
        names, so 'profit by country' works once 'Country' is in schema.group_by.
        """
        self.schema = schema
        self.vocab = schema.vocab
        known_cols = {c for _, c in COLUMN_SYNONYMS}
        self.column_synonyms = list(COLUMN_SYNONYMS) + [
            (_name_pattern(c), c) for c in dict.fromkeys(schema.group_by + schema.filter_columns)
            if c not in known_cols]
        known_metrics = {m for _, m in METRIC_SYNONYMS}
        self.metric_synonyms = list(METRIC_SYNONYMS) + [
            (_name_pattern(m), m) for m in schema.metrics if m not in known_metrics]

    # ------------------------------------------------------------------ public
    def parse(self, text: str, state: Optional[FilterState] = None) -> QueryPlan:
        """Check order: empty text, unsafe text, destructive text, optional LLM, then the rules."""
        state = state or FilterState()
        raw = text or ""
        t = " ".join(raw.lower().split())
        # Safety first: unsafe text never reaches the LLM or the executor.
        if not t:
            return self._refuse(raw, "Empty message. Ask me about sales, profit, quantity or discount.")
        if UNSAFE_RE.search(t):
            return self._refuse(raw, "That looks like code or an instruction override, which I never run. "
                                     "I only answer read-only analytics questions.")
        if DESTRUCTIVE_RE.search(FILTER_REMOVE_RE.sub(" ", t)):
            return self._refuse(raw, "I can only run read-only analytics; I cannot change or delete data.")
        if COMPARISON_RE.search(t):
            return self._refuse(raw, "I only support equality filters (e.g. 'only West'), "
                                     "not comparisons like 'greater than' or 'below'.")
        if self.llm_fn is not None:
            plan = self._parse_with_llm(raw, state)
            if plan is not None:
                return plan
        return self._parse_rules(raw, t)

    def build_llm_prompt(self, text: str, state: FilterState) -> str:
        """Prompt used when an llm_fn is plugged in (JSON-only tool-call style)."""
        return (
            "Convert the user message into ONE JSON QueryPlan. Reply with JSON only.\n"
            'Keys: operation (filter|group_agg|top_k|describe|reset_filters|unsupported), '
            "target_columns (list, one of: " + ", ".join(self.schema.group_by) + "), "
            "filters (list of {column,value}; columns: " + ", ".join(self.schema.filter_columns) + "), "
            "remove_filters (list), "
            "metric (" + "|".join(self.schema.metrics) + "|null), "
            "aggregation (" + "|".join(self.schema.aggregations) + "), "
            "sort_direction (asc|desc), k (int|null), refusal_reason (str|null).\n"
            "Never output code. Unsafe or unrelated requests -> operation 'unsupported'.\n"
            "Active filters: " + json.dumps(state.filters) + "\nUser: " + text)

    # ----------------------------------------------------------------- internals
    def _parse_with_llm(self, raw: str, state: FilterState) -> Optional[QueryPlan]:
        """Ask the LLM for a JSON plan; return None if it fails so the rules take over."""
        try:
            out = self.llm_fn(self.build_llm_prompt(raw, state))  # type: ignore[misc]
            data = json.loads(out[out.index("{"): out.rindex("}") + 1])
            data["raw_text"] = raw
            return QueryPlan.from_dict(data, self.schema)
        except Exception:  # invalid / unavailable LLM -> deterministic fallback
            return None

    @staticmethod
    def _refuse(raw: str, reason: str) -> QueryPlan:
        """Plan that tells the orchestrator not to run anything and to show the reason."""
        return QueryPlan(operation="unsupported", refusal_reason=reason, raw_text=raw)

    def _find_values(self, t: str) -> List[Tuple[int, int, str, Any]]:
        """Filter values mentioned in text -> [(start, end, column, value)], longest match first."""
        found = []  # type: List[Tuple[int, int, str, Any]]
        taken = []  # type: List[Tuple[int, int]]
        cands = []
        for col, values in self.vocab.items():
            for v in values:
                cands.append((len(v), col, v))
        for _, col, v in sorted(cands, key=lambda c: -c[0]):
            forms = [v.lower()]
            if v.lower().endswith("s"):
                forms.append(v.lower()[:-1])
            for f in forms:
                for m in re.finditer(r"(?<![\w-])" + re.escape(f) + r"(?![\w-])", t):
                    if not any(m.start() < e and m.end() > s for s, e in taken):
                        taken.append((m.start(), m.end()))
                        found.append((m.start(), m.end(), col, v))
        for m in YEAR_RE.finditer(t):
            found.append((m.start(), m.end(), "Year", int(m.group(1))))
        return sorted(found)

    def _find_columns(self, t: str, values: List[Tuple[int, int, str, Any]]) -> List[Tuple[int, int, str]]:
        """Column nouns mentioned in text. A noun right after its own value ('West region') is dropped."""
        found: List[Tuple[int, int, str]] = []
        taken: List[Tuple[int, int]] = []
        for pattern, col in self.column_synonyms:
            for m in re.finditer(r"\b" + pattern + r"\b", t):
                if any(m.start() < e and m.end() > s for s, e in taken):
                    continue
                taken.append((m.start(), m.end()))
                glued = any(vc == col and 0 <= m.start() - ve <= 1 for _, ve, vc, _ in values)
                glued = glued or (col == "Year" and re.match(r"years?\s+\d{4}", t[m.start():]) is not None)
                if not glued:
                    found.append((m.start(), m.end(), col))
        return sorted(found)

    @staticmethod
    def _first(patterns: List[Tuple[str, str]], t: str) -> Optional[str]:
        """Label of the pattern that appears earliest in the text, or None."""
        best = None  # type: Optional[Tuple[int, str]]
        for pattern, label in patterns:
            m = re.search(r"\b(?:" + pattern + r")\b", t)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), label)
        return best[1] if best else None

    def _parse_rules(self, raw: str, t: str) -> QueryPlan:
        """Rule-based parsing, in this order:
        1. remove or reset filters, 2. filter values in the text, 3. metric and aggregation,
        4. operation: top-k, group by, trend, describe, or one overall number,
        5. filter-only update, otherwise a 'did not understand' refusal.
        """
        values = self._find_values(t)
        columns = self._find_columns(t, values)
        plan = QueryPlan(operation="unsupported", raw_text=raw)

        # 1. filter removal / reset ------------------------------------------------
        if FILTER_REMOVE_RE.search(t):
            cols = [c for _, _, c in columns] or [c for _, _, c, _ in values]
            cols = list(dict.fromkeys(cols))
            if cols:
                plan.operation, plan.remove_filters = "filter", cols
            else:
                plan.operation = "reset_filters"
            return plan
        if RESET_ONLY_RE.search(t):
            plan.operation = "reset_filters"
            return plan
        
        # 1b. a word after in/for/from/only that we do not know -> refuse, never ignore it
        known = set(FILLER_WORDS)
        for vals in self.vocab.values():
            for v in vals:
                known.update(str(v).lower().replace("-", " ").split())
                known.add(str(v).lower())
        for m in UNKNOWN_VALUE_RE.finditer(t):
            unknown = [w for w in m.group(1).split() if w not in known]
            if unknown:
                return self._refuse(raw, "I don't recognise '{}'. Known regions: {}; categories: {}; segments: {}."
                                    .format(unknown[0], ", ".join(self.vocab.get("Region", [])),
                                            ", ".join(self.vocab.get("Category", [])),
                                            ", ".join(self.vocab.get("Segment", []))))
        
        # 2. filters mentioned this turn (two different values for one column -> refuse) ----
        by_col = {}  # type: Dict[str, List[Any]]
        for _, _, col, val in values:
            by_col.setdefault(col, []).append(val)
        clash = [c for c, vs in by_col.items() if len(set(vs)) > 1]
        if clash:
            plan.refusal_reason = ("I can only filter one {} at a time. Ask for each separately, "
                                   "e.g. 'only West' and then 'only East'.".format(clash[0]))
            return plan
        plan.filters = [FilterCondition(c, vs[0]) for c, vs in by_col.items()]

        # 3. metric / aggregation -----------------------------------------------------
        metric = self._first(self.metric_synonyms, t)
        agg = "sum"
        for name, pattern in AGG_PATTERNS:
            if re.search(pattern, t):
                agg = name
                break
        distinct = None
        
        if agg == "count":                       # "how many orders" = distinct Order IDs, not rows
            if re.search(r"\borders?\b", t):
                distinct = "Order ID"
            elif re.search(r"\bcustomers?\b", t):
                distinct = "Customer ID"
        if distinct:
            agg, metric = "nunique", distinct
        plan.aggregation = agg

        # 4. operation
        topk = TOPK_RE.search(t)
        by_pos = self._by_position(t)
        if topk:
            after = [c for s, _, c in columns if s >= topk.end()] or [c for _, _, c in columns]
            if after:
                word, num = topk.group(1), topk.group(2)
                plan.operation = "top_k"
                plan.target_columns = [after[0]]
                plan.metric = metric or "Sales"
                plan.sort_direction = "asc" if word in ("bottom", "worst", "lowest", "smallest") else "desc"
                if num:
                    plan.k = int(num) if num.isdigit() else NUMBER_WORDS[num]
                else:
                    plan.k = 5 if word in ("top", "bottom") else 1
                return plan
        if by_pos is not None:
            targets = list(dict.fromkeys(c for s, _, c in columns if s >= by_pos))
            if targets:
                plan.operation, plan.target_columns = "group_agg", targets
                plan.metric = metric or "Sales"
                return plan
        trend = TREND_RE.search(t)
        if trend:
            plan.operation = "group_agg"
            plan.target_columns = ["Month" if "month" in trend.group(1) else "Year"]
            plan.metric = metric or "Sales"
            return plan
        if DESCRIBE_RE.search(t) and metric is None:
            plan.operation = "describe"
            return plan
        if metric is not None or any(re.search(p, t) for n, p in AGG_PATTERNS if n != "sum") or re.search(r"\b(total|sum)\b", t):
            plan.operation = "group_agg"          # target_columns == [] -> overall number
            plan.metric = metric or "Sales"
            return plan
        if plan.filters:
            plan.operation = "filter"
            return plan

        plan.refusal_reason = ("I did not understand that. Try: 'total sales', 'top 5 sub-categories by profit', "
                               "'sales by region', 'sales trend by year', 'only West', or 'clear filters'.")
        return plan

    @staticmethod
    def _by_position(t: str) -> Optional[int]:
        """End position of the first 'by / per / each / across' keyword, if any."""
        best = None
        for w in BY_WORDS:
            m = re.search(r"\b" + w + r"\b\s*(?:the\s+)?", t)
            if m and (best is None or m.end() < best):
                best = m.end()
        return best
