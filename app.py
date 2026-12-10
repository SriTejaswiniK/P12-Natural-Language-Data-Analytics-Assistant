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

DATA_PATH = Path("data/sample.csv")
SESSION_PATH = Path("data/sessions.json")


def load_superstore_df(csv_path: Path = DATA_PATH) -> pd.DataFrame:
    for enc in ("utf-8", "latin1", "cp1252"):
        try:
            return pd.read_csv(csv_path, encoding=enc)
        except UnicodeDecodeError:
            continue
    return pd.read_csv(csv_path, encoding="latin1")


def build_orchestrator(csv_path: Path = DATA_PATH, session_path: Optional[Path] = SESSION_PATH, session_id: str = "default") -> Tuple[Orchestrator, pd.DataFrame]:    
    df = load_superstore_df(csv_path)
    schema = DatasetSchema.from_dataframe(df, vocab_columns=("State", "City"))
    parser = IntentParser(schema=schema)
    memory = MemoryManager()
    executor = SafeDataframeExecutor(df=df, schema=schema)
    explainer = ResultExplainer(schema=schema)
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
    if records:
        return pd.DataFrame(records)
    cols = [c for c in SAFE_DISPLAY_COLUMNS if c in df.columns] or list(df.columns)
    return df[cols].head(5)


def handle_chat_turn(
    orchestrator: Orchestrator,
    df: pd.DataFrame,
    user_message: str,
    chat_history: List[Dict[str, str]],
    ui_filters: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[Dict[str, str]], Dict[str, Any], pd.DataFrame]:
    if not user_message or not user_message.strip():
        state_dict = orchestrator.memory.get_state().to_dict()
        return "", chat_history, state_dict, _preview_df(df, [])

    turn_resp = orchestrator.handle_turn(user_message, ui_filters=ui_filters)
    updated_history = chat_history + [
        {"role": "user", "content": user_message},
        {"role": "assistant", "content": turn_resp.reply},
    ]
    state_dict = turn_resp.state.to_dict()
    return "", updated_history, state_dict, _preview_df(df, turn_resp.result.records)


def create_gradio_app():
    import gradio as gr

    orchestrator, df = build_orchestrator()
    initial_df = _preview_df(df, [])

    def on_submit(message: str, history: List[Dict[str, str]]):
        return handle_chat_turn(orchestrator, df, message, history or [], ui_filters=None)

    def on_reset():
        orchestrator.memory.reset_state()
        orchestrator.reset_session()
        if orchestrator.session_store is not None:
            orchestrator.session_store.save_session(orchestrator.session_id, orchestrator.memory.get_state())
        return [], orchestrator.memory.get_state().to_dict(), initial_df

    with gr.Blocks(title="P12: Natural-Language Data Analytics Assistant") as demo:
        gr.Markdown("# P12: Natural-Language Data Analytics Assistant")
        gr.Markdown(
            "Read-only conversational analytics over **Superstore** (`data/sample.csv`) with L4 allowlisted "
            "pandas operations and L5 filter context memory."
        )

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

        gr.Markdown("### Result Records (L4)")
        table_view = gr.Dataframe(value=initial_df, interactive=False)

        ask_btn.click(on_submit, inputs=[msg_box, chatbot], outputs=[msg_box, chatbot, state_view, table_view])
        msg_box.submit(on_submit, inputs=[msg_box, chatbot], outputs=[msg_box, chatbot, state_view, table_view])
        reset_btn.click(on_reset, inputs=[], outputs=[chatbot, state_view, table_view])

    return demo


def run_cli() -> None:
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
    try:
        app = create_gradio_app()
        app.launch()
    except ImportError:
        run_cli()