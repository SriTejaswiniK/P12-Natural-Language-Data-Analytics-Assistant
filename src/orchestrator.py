"""
Orchestrator

Conversation loop: parse request -> route -> (memory) -> execute -> reply.
It handles unsupported requests, reruns the previous analysis when filters
change, and provides transcript and session-reset helpers.
"""
import copy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .contracts import DatasetSchema, ExecutionResult, FilterCondition, FilterState, QueryPlan

ANALYTIC_OPS = ("group_agg", "top_k", "describe")
STATE_OPS = ("filter", "reset_filters")


@dataclass
class TurnResponse:
    """Everything one turn produced: plan, state after the turn, result and reply text."""
    turn: int
    user_text: str
    route: str                      # "analytic" | "state_only" | "refused" | "error"
    plan: QueryPlan
    executed_plan: Optional[QueryPlan]
    state: FilterState              # state after this turn
    result: ExecutionResult
    reply: str

    def to_dict(self) -> Dict[str, Any]:
        return {"turn": self.turn, "user_text": self.user_text, "route": self.route,
                "plan": self.plan.to_dict(), "state": self.state.to_dict(),
                "result": self.result.to_dict(), "reply": self.reply}


def default_reply(result: ExecutionResult, plan: QueryPlan, state: FilterState, max_rows: int = 5) -> str:
    """Plain-text fallback used until Explainer is wired in."""
    ctx = "Active filters: {}.".format(state.describe())
    if result.status == "blocked":
        return "Sorry, I can't do that: {} {}".format(result.reason or "request not allowed.", ctx)
    if result.status == "error":
        return "I couldn't complete that: {} {}".format(result.reason or "unknown problem.", ctx)
    lines = [str(result.summary.get("explanation", "Done."))]
    for row in result.records[:max_rows]:
        lines.append("  " + ", ".join("{}: {}".format(k, v) for k, v in row.items()))
    if len(result.records) > max_rows:
        lines.append("  ... {} more rows".format(len(result.records) - max_rows))
    lines.append(ctx)
    return "\n".join(lines)


class Orchestrator:
    """Runs one conversation: parse, preview memory, execute, commit, explain, save.

    With a session store, the saved filters and turn count are restored when a known session_id is given.
    """

    def __init__(self, parser, memory, executor, explainer=None, session_store=None, session_id=None,
                 schema: Optional[DatasetSchema] = None) -> None:
        self.parser = parser
        self.memory = memory
        self.executor = executor
        self.explainer = explainer
        self.schema = schema or getattr(parser, "schema", None) or DatasetSchema()

        self.session_store = session_store
        self.session_id = session_id

        self.last_analysis = None  # type: Optional[QueryPlan]
        self.history = []          # type: List[TurnResponse]

        # Track turns across application restarts.
        self.turn_count = 0

        # Create or restore a persistent session.
        if self.session_store is not None:

            if self.session_id is None:
                self.session_id = self.session_store.create_session()

            session = self.session_store.get_session(self.session_id)

            if session is None:
                self.session_store.create_session(self.session_id)
            else:
                saved_state = FilterState.from_dict(session["filter_state"])
                self.memory.state = saved_state
                self.turn_count = len(session["history"])

    # --------------------------------------------------------------------- API
    def set_schema(self, schema: DatasetSchema) -> None:
        """Swap the allowed columns/metrics/values at runtime (e.g. the UI loaded another dataset)."""
        self.schema = schema
        if hasattr(self.parser, "set_schema"):
            self.parser.set_schema(schema)

    def handle_turn(self, user_text: str, ui_filters: Optional[Any] = None) -> TurnResponse:
        """One conversation turn.

        ui_filters (optional) are filters chosen in the UI instead of typed, e.g. {"Region": "West"} or
        [{"column": "Region", "value": "West"}]. They are checked against the schema, then treated like a
        filter typed this turn (kept in memory afterwards). A value of None removes that filter.
        Send them only when the widget CHANGES: they are re-applied on every turn they are sent, so
        sending the same dict each turn would undo a typed 'remove the region filter'.
        With empty text, the turn is a pure filter update. Unsafe or not-understood text is still refused.
        """
        turn = self.turn_count + 1
        state = self.memory.get_state()
        ui_conds, ui_removes, ui_error = self._resolve_ui_filters(ui_filters)
        if ui_error:
            plan = QueryPlan(operation="unsupported", refusal_reason=ui_error, raw_text=user_text or "")
            result = ExecutionResult("blocked", state.filters.copy(), reason=ui_error)
            return self._finish(turn, user_text, "refused", plan, None, state, result, commit=False)

        if (ui_conds or ui_removes) and not (user_text or "").strip():
            plan = QueryPlan(operation="filter", raw_text="[ui filters]")
        else:
            plan = self.parser.parse(user_text, state)
        if plan.operation != "unsupported":
            typed = {f.column for f in plan.filters}          # a filter typed this turn wins over the UI one
            plan.filters.extend(c for c in ui_conds if c.column not in typed)
            plan.remove_filters.extend(c for c in ui_removes if c not in plan.remove_filters)

        if plan.operation == "unsupported":
            result = ExecutionResult("blocked", state.filters.copy(), reason=plan.refusal_reason)
            return self._finish(turn, user_text, "refused", plan, None, state, result, commit=False)

        proposed = self.memory.preview(plan)
        route, exec_plan = "analytic", plan
        if plan.operation in STATE_OPS:
            route = "state_only"
            if self.last_analysis is not None:         # re-run the previous analysis under new filters
                exec_plan = self._rerun_plan(plan)

        result = self._safe_execute(exec_plan, proposed)
        if not result.ok:
            route = "error"
        if plan.operation in ANALYTIC_OPS and result.ok:
            self.last_analysis = plan
        return self._finish(turn, user_text, route, plan, exec_plan, proposed, result, commit=True)

    def transcript(self) -> str:
        """Human-readable log of the session (use as evidence for the report)."""
        out = []
        for r in self.history:
            out.append("--- Turn {} [{}] ---\nUser: {}\nPlan: {}\nBot: {}\n".format(
                r.turn, r.route, r.user_text, _short_plan(r.plan), r.reply))
        return "\n".join(out)

    def reset_session(self) -> None:
        """Forget the last analysis, history and turn count (the UI reset button)."""
        self.last_analysis = None
        self.history = []
        self.turn_count = 0

    # ---------------------------------------------------------------- internals
    def _resolve_ui_filters(self, ui_filters: Optional[Any]):
        """-> (conditions to add, columns to remove, error message or None). Allowlist check lives here."""
        if not ui_filters:
            return [], [], None
        pairs = []  # type: List[Any]
        if isinstance(ui_filters, dict):
            pairs = list(ui_filters.items())
        elif isinstance(ui_filters, (list, tuple)) and all(
                isinstance(f, dict) and "column" in f for f in ui_filters):
            pairs = [(f["column"], f.get("value")) for f in ui_filters]
        else:
            return [], [], "UI filters must be a {column: value} dict or a list of {column, value}."
        conds = []  # type: List[FilterCondition]
        removes = []  # type: List[str]
        for raw_col, raw_val in pairs:
            col = self.schema.canonical_filter_column(raw_col)
            if col is None:
                return [], [], "Filter column '{}' is not allowed. Allowed: {}.".format(
                    raw_col, ", ".join(self.schema.filter_columns))
            if raw_val is None or str(raw_val).strip() == "":
                removes.append(col)
                continue
            try:
                conds.append(FilterCondition(col, self.schema.canonical_value(col, raw_val)))
            except (TypeError, ValueError):
                return [], [], "Year must be a number, got '{}'.".format(raw_val)
        return conds, removes, None

    def _rerun_plan(self, state_plan: QueryPlan) -> QueryPlan:
        """Copy of the last analysis, so a filter-only turn shows its result under the new filters."""
        rerun = copy.deepcopy(self.last_analysis)
        rerun.raw_text = state_plan.raw_text
        return rerun

    def _safe_execute(self, plan: QueryPlan, state: FilterState) -> ExecutionResult:
        """Run the executor; turn a crash or a wrong return type into an error result."""
        try:
            result = self.executor.execute(plan, state)
        except Exception:                               # executor must not crash the chat loop
            return ExecutionResult("error", dict(state.filters),
                                   reason="Something went wrong while running that analysis. Please rephrase.")
        if not isinstance(result, ExecutionResult):
            return ExecutionResult("error", dict(state.filters), reason="Executor returned an invalid result.")
        return result

    def _finish(self, turn, user_text, route, plan, exec_plan, state, result, commit) -> TurnResponse:
        """Commit memory (only when commit is True), build the reply, record the turn, save the session."""
        if commit:
            self.memory.commit(state, plan, result)
            state = self.memory.get_state()             # the state memory really kept
        if self.explainer is not None:
            reply = self.explainer.explain(result, exec_plan or plan, state)
        else:
            reply = default_reply(result, exec_plan or plan, state)
        resp = TurnResponse(turn, user_text, route, plan, exec_plan, state, result, reply)
        self.history.append(resp)
        self.turn_count = turn

        # Persist conversation state and history.
        if self.session_store is not None:
            self.session_store.save_session(self.session_id, state)

            self.session_store.add_turn(
                session_id=self.session_id,
                user_query=user_text,
                assistant_response=reply,
                query_plan=plan,
                execution_result=result
            )

        return resp


def _short_plan(p: QueryPlan) -> str:
    bits = [p.operation]
    if p.metric:
        bits.append("{}({})".format(p.aggregation, p.metric))
    if p.target_columns:
        bits.append("by " + "/".join(p.target_columns))
    if p.k:
        bits.append("k={} {}".format(p.k, p.sort_direction))
    if p.filters:
        bits.append("+filters " + ", ".join("{}={}".format(f.column, f.value) for f in p.filters))
    if p.remove_filters:
        bits.append("-filters " + ", ".join(p.remove_filters))
    return " ".join(bits)
