"""
Session Store

Stores conversation sessions, filter states and turn history.
Supports JSON persistence.
"""

import json
import uuid

from pathlib import Path
from datetime import datetime, timezone
from threading import RLock
from .contracts import FilterState


class SessionStore:
    """Persistent storage for conversational sessions."""

    # Every change is written to disk straight away, so nothing is lost if the app closes.
    def __init__(self, storage_path="data/sessions.json"):
        self.storage_path = Path(storage_path)
        self.sessions = {}
        self.lock = RLock()

        # Create the data/ folder if it does not exist yet.
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

        # Read any sessions saved by an earlier run.
        self._load_sessions()

    @staticmethod
    def _json_default(value):
        """Handle common NumPy and date values during JSON storage."""
        # json.dump calls this for values it cannot save by itself.
        # NumPy numbers (from pandas results) have .item() to become normal Python numbers.
        if hasattr(value, "item"):
            return value.item()

        # Dates and timestamps are saved as text, e.g. "2016-11-08T00:00:00".
        if hasattr(value, "isoformat"):
            return value.isoformat()

        raise TypeError("Object is not JSON serializable: {}".format(type(value)))

    def _load_sessions(self):
        """Load previously saved sessions."""
        with self.lock:
            # First run: no file yet, so start with an empty dictionary.
            if not self.storage_path.exists():
                return

            try:
                with open(self.storage_path, "r", encoding="utf-8") as f:
                    self.sessions = json.load(f)
            except (json.JSONDecodeError, OSError) as exc:
                # A corrupt file is reported clearly instead of being silently overwritten.
                raise RuntimeError("Could not load session storage") from exc

    def _persist(self):
        """Write sessions to JSON storage."""
        # Write to a temporary file first, then swap it in.
        # If the program crashes in the middle, the old sessions.json is still intact.
        temp_path = self.storage_path.with_suffix(".tmp")

        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(self.sessions, f, indent=4, default=self._json_default)

        # replace() swaps the finished temp file over the real one in one step.
        temp_path.replace(self.storage_path)

    def create_session(self, session_id=None):
        """Create and persist a new conversation session."""
        with self.lock:
            # No ID given -> generate a random unique one (uuid4).
            session_id = session_id or str(uuid.uuid4())

            if session_id in self.sessions:
                raise ValueError("Session already exists")

            # A new session starts with an empty FilterState and no history.
            session = {
                "session_id": session_id,
                "filter_state": FilterState().to_dict(),
                "history": []
            }

            self.sessions[session_id] = session
            self._persist()

            return session_id

    def get_session(self, session_id):
        """Retrieve a session."""
        with self.lock:
            session = self.sessions.get(session_id)

            if session is None:
                return None

            # Return a separate copy.
            # dumps+loads makes a full (deep) copy, so callers cannot change the stored data.
            return json.loads(json.dumps(session))

    def save_session(self, session_id, filter_state, history=None):
        """Save updated filter state and optional history."""
        with self.lock:
            if session_id not in self.sessions:
                raise KeyError("Session not found")

            # Accept either a FilterState object or a plain dict, and store it as a dict.
            if isinstance(filter_state, FilterState):
                state_data = filter_state.to_dict()
            elif isinstance(filter_state, dict):
                state_data = FilterState.from_dict(filter_state).to_dict()
            else:
                raise TypeError("Invalid FilterState")

            self.sessions[session_id]["filter_state"] = state_data

            # history is optional: only replace it when the caller passes one.
            if history is not None:
                self.sessions[session_id]["history"] = history

            self._persist()

    def add_turn(self, session_id, user_query, assistant_response, query_plan=None, execution_result=None):
        """Append a conversation turn to session history."""
        with self.lock:
            if session_id not in self.sessions:
                raise KeyError("Session not found")

            # One record per question/answer: useful as evidence for the report and for debugging.
            turn = {
                "turn_id": len(self.sessions[session_id]["history"]) + 1,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "user_query": user_query,
                "assistant_response": assistant_response,
                # Save plan and result as dicts so they fit in JSON.
                "query_plan": (
                    query_plan.to_dict()
                    if hasattr(query_plan, "to_dict")
                    else query_plan
                ),
                "execution_result": (
                    execution_result.to_dict()
                    if hasattr(execution_result, "to_dict")
                    else execution_result
                )
            }

            self.sessions[session_id]["history"].append(turn)
            self._persist()

            return turn

    def get_history(self, session_id):
        """Retrieve all conversation turns."""
        session = self.get_session(session_id)

        # Unknown session -> empty history instead of an error.
        if session is None:
            return []

        return session["history"]

    def delete_session(self, session_id):
        """Delete a conversation session."""
        with self.lock:
            # Returns False (not an error) if the session was already gone.
            if session_id not in self.sessions:
                return False

            del self.sessions[session_id]
            self._persist()

            return True
