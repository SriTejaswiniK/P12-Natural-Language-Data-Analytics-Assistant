"""
Application Entry Point (Gradio UI + CLI Fallback)

Wires together the Superstore dataset, schema, intent parser, memory manager,
read-only executor, explainer, and session store. Launches a Gradio web UI by
default and falls back cleanly to an interactive terminal CLI if Gradio is
unavailable.
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

from src.contracts import DatasetSchema
from src.executor import SAFE_DISPLAY_COLUMNS, SafeDataframeExecutor
from src.explainer import ResultExplainer
from src.intent_parser import IntentParser
from src.memory_manager import MemoryManager
from src.orchestrator import Orchestrator
from src.session_store import SessionStore

# Default dataset and JSON session storage paths
DATA_PATH = Path("data/sample.csv")
SESSION_PATH = Path("data/sessions.json")
# Fixed ID so filters/history are restored when the app restarts (override with SESSION_ID env var)
DEFAULT_SESSION_ID = os.getenv("SESSION_ID", "default")


def load_superstore_df(csv_path: Path = DATA_PATH) -> pd.DataFrame:
    """Load the CSV dataset, trying common Windows/UTF encodings gracefully."""
    # Superstore exports often contain Windows-1252 characters (e.g., customer/city names),
    # so we try UTF-8 first and fall back to latin1/cp1252 if decoding fails.
    for enc in ("utf-8", "latin1", "cp1252"):
        try:
            return pd.read_csv(csv_path, encoding=enc)
        except UnicodeDecodeError:
            continue
    return pd.read_csv(csv_path, encoding="latin1")


def build_orchestrator(
    csv_path: Path = DATA_PATH,
    session_path: Optional[Path] = SESSION_PATH,
    session_id: Optional[str] = DEFAULT_SESSION_ID,
) -> Tuple[Orchestrator, pd.DataFrame]:
    """Instantiate all pipeline components and wire them into an Orchestrator."""
    df = load_superstore_df(csv_path)

    # Extract distinct State and City values from the CSV so the rule-based parser
    # can recognize location filters automatically without hardcoding every city.
    schema = DatasetSchema.from_dataframe(df, vocab_columns=("State", "City"))

    parser = IntentParser(schema=schema)
    memory = MemoryManager()
    executor = SafeDataframeExecutor(df=df, schema=schema)
    explainer = ResultExplainer()
    store = SessionStore(storage_path=session_path) if session_path else None

    orchestrator = Orchestrator(
        parser=parser,
        memory=memory,
        executor=executor,
        explainer=explainer,
        session_store=store,
        session_id=session_id,
        schema=schema,
    )
    return orchestrator, df


def _preview_df(df: pd.DataFrame, records: List[Dict[str, Any]]) -> pd.DataFrame:
    """Convert result records to a DataFrame, or show a safe 5-row dataset preview."""
    if records:
        return pd.DataFrame(records)
    # Restrict preview columns to SAFE_DISPLAY_COLUMNS so sensitive fields stay hidden
    cols = [c for c in SAFE_DISPLAY_COLUMNS if c in df.columns] or list(df.columns)
    return df[cols].head(5)


def handle_chat_turn(
    orchestrator: Orchestrator,
    df: pd.DataFrame,
    user_message: str,
    chat_history: List[Dict[str, str]],
    ui_filters: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[Dict[str, str]], Dict[str, Any], pd.DataFrame]:
    """Process one user message and return updated UI outputs (box, chat, state, table)."""
    # Ignore blank submissions without mutating conversation state or history
    if not user_message or not user_message.strip():
        state_dict = orchestrator.memory.get_state().to_dict()
        return "", chat_history, state_dict, _preview_df(df, [])

    turn_resp = orchestrator.handle_turn(user_message, ui_filters=ui_filters)

    # Append both user prompt and assistant reply in Gradio's message-dict format
    updated_history = chat_history + [
        {"role": "user", "content": user_message},
        {"role": "assistant", "content": turn_resp.reply},
    ]
    state_dict = turn_resp.state.to_dict()

    # Return an empty string first to clear the input textbox after submission
    return "", updated_history, state_dict, _preview_df(df, turn_resp.result.records)


def create_gradio_app():
    """Build and configure the Gradio Blocks web interface."""
    import gradio as gr

    orchestrator, df = build_orchestrator()
    initial_df = _preview_df(df, [])

    def on_submit(message: str, history: List[Dict[str, str]]):
        return handle_chat_turn(orchestrator, df, message, history or [], ui_filters=None)

    def on_reset():
        # Clear both active filter memory and the current session's in-memory history
        orchestrator.memory.reset_state()
        orchestrator.reset_session()
        return [], orchestrator.memory.get_state().to_dict(), initial_df

    with gr.Blocks(title="P12: Natural-Language Data Analytics Assistant") as demo:
        gr.Markdown("# P12: Natural-Language Data Analytics Assistant")
        gr.Markdown(
            "Read-only conversational analytics over **Superstore** (`data/sample.csv`) with L4 allowlisted "
            "pandas operations and L5 filter context memory."
        )

        # Two-column layout: chat interface on the left, live L5 filter state JSON on the right
        with gr.Row():
            with gr.Column(scale=2):
                chatbot = gr.Chatbot(label="Conversation", height=380)
                msg_box = gr.Textbox(
                    label="Ask a question",
                    placeholder="e.g., Filter to West region -> Top 5 sub-categories by profit -> Reset filters",
                )
                with gr.Row():
                    ask_btn = gr.Button("Ask", variant="primary")
                    reset_btn = gr.Button("Reset Context", variant="secondary")

            with gr.Column(scale=1):
                gr.Markdown("### Active FilterState (L5)")
                state_view = gr.JSON(value=orchestrator.memory.get_state().to_dict(), label="FilterState")

        # Bottom panel displays the structured L4 DataFrame output for the latest turn
        gr.Markdown("### Result Records (L4)")
        table_view = gr.Dataframe(value=initial_df, interactive=False)

        # Wire both button clicks and Enter-key submissions to the same turn handler
        ask_btn.click(on_submit, inputs=[msg_box, chatbot], outputs=[msg_box, chatbot, state_view, table_view])
        msg_box.submit(on_submit, inputs=[msg_box, chatbot], outputs=[msg_box, chatbot, state_view, table_view])
        reset_btn.click(on_reset, inputs=[], outputs=[chatbot, state_view, table_view])

    return demo


def run_cli() -> None:
    """Fallback terminal loop when Gradio is not installed in the environment."""
    orchestrator, df = build_orchestrator()
    print("=== P12 Natural-Language Data Analytics Assistant (Integrated CLI) ===")
    history: List[Dict[str, str]] = []

    while True:
        user_q = input("\nYou (or 'exit'): ").strip()
        if user_q.lower() in ("exit", "quit"):
            break
        _, history, state_dict, tbl = handle_chat_turn(orchestrator, df, user_q, history)
        print("Assistant:", history[-1]["content"])
        print("State:", state_dict.get("filters"))
        print(tbl.head(5).to_string(index=False))


if __name__ == "__main__":
    # Launch the Gradio UI if available; otherwise drop into the interactive CLI
    try:
        app = create_gradio_app()
        app.launch()
    except ImportError:
        run_cli()