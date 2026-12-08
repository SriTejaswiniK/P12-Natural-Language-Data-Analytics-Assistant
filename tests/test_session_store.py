
import pytest

from src.contracts import FilterState, QueryPlan, ExecutionResult
from src.session_store import SessionStore


@pytest.fixture
def store(tmp_path):
    storage_file = tmp_path / "sessions.json"
    return SessionStore(str(storage_file))


def test_create_session(store):
    session_id = store.create_session()

    session = store.get_session(session_id)

    assert session is not None
    assert session["session_id"] == session_id
    assert session["filter_state"]["filters"] == {}
    assert session["history"] == []


def test_create_duplicate_session(store):
    store.create_session("session-1")

    with pytest.raises(ValueError):
        store.create_session("session-1")


def test_get_nonexistent_session(store):
    assert store.get_session("unknown") is None


def test_save_filter_state(store):
    session_id = store.create_session()

    state = FilterState(
        filters={"Region": "South"},
        group_by=["Category"],
        sort_direction="desc",
        turn_count=2
    )

    store.save_session(session_id, state)

    session = store.get_session(session_id)

    assert session["filter_state"]["filters"] == {
        "Region": "South"
    }

    assert session["filter_state"]["turn_count"] == 2


def test_add_conversation_turn(store):
    session_id = store.create_session()

    store.add_turn(
        session_id,
        "Show sales in South",
        "Sales in South are displayed."
    )

    history = store.get_history(session_id)

    assert len(history) == 1
    assert history[0]["user_query"] == "Show sales in South"


def test_multiple_conversation_turns(store):
    session_id = store.create_session()

    store.add_turn(
        session_id,
        "Show South region",
        "Showing South region."
    )

    store.add_turn(
        session_id,
        "Show Technology category",
        "Showing Technology category."
    )

    history = store.get_history(session_id)

    assert len(history) == 2
    assert history[1]["turn_id"] == 2


def test_store_query_plan_and_execution_result(store):
    session_id = store.create_session()

    plan = QueryPlan(
        operation="filter",
        target_columns=[],
        raw_text="Show South region"
    )

    result = ExecutionResult(
        status="ok",
        applied_filters={"Region": "South"},
        summary={"rows_in_scope": 100}
    )

    store.add_turn(
        session_id,
        "Show South region",
        "Here are the results.",
        query_plan=plan,
        execution_result=result
    )

    history = store.get_history(session_id)

    assert history[0]["query_plan"]["operation"] == "filter"
    assert history[0]["execution_result"]["status"] == "ok"


def test_session_persistence(tmp_path):
    storage_file = tmp_path / "sessions.json"

    store1 = SessionStore(str(storage_file))

    session_id = store1.create_session()

    state = FilterState(
        filters={"Region": "West"},
        turn_count=1
    )

    store1.save_session(session_id, state)

    # Simulate application restart.
    store2 = SessionStore(str(storage_file))

    session = store2.get_session(session_id)

    assert session["filter_state"]["filters"] == {
        "Region": "West"
    }


def test_delete_session(store):
    session_id = store.create_session()

    result = store.delete_session(session_id)

    assert result is True
    assert store.get_session(session_id) is None


def test_delete_nonexistent_session(store):
    assert store.delete_session("unknown") is False


def test_add_turn_to_nonexistent_session(store):
    with pytest.raises(KeyError):
        store.add_turn(
            "unknown",
            "Hello",
            "Hi"
        )


def test_get_history_for_nonexistent_session(store):
    assert store.get_history("unknown") == []
