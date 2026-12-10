# P12: Natural-Language Data Analytics Assistant

A read-only conversational data analytics assistant built over the **Superstore** dataset (`data/sample.csv`), designed for **BITS Pilani — Conversational AI (Assignment 1)**.

It translates natural-language analytical questions into **allowlisted, read-only pandas operations (L4)** while maintaining **multi-turn conversational filter context (L5)** across turns and sessions.

---

## Project Allotment Calculation

- **Team Member IDs:** `2025aa05146`, `2025ab05271`, `2025ab05316`, `2025aa05428`
- **Last 4 Digits Sum:** $5146 + 5271 + 5316 + 5428 = 21161$
- **Project Number ($P$):** $(21161 \bmod 50) + 1 = 11 + 1 = 12$ (**P12**)

---

## Key Capabilities

- **L4 — Allowlisted Read-Only Execution (`src/allowlist.py`, `src/executor.py`):**
  - Restricts queries strictly to validated columns, equality filters (`==`), and safe read-only operations (`filter`, `group_agg`, `top_k`, `describe`, `reset_filters`).
  - Blocks destructive SQL/Python payloads, prompt injections, and non-allowlisted sensitive columns without mutating the underlying dataset.
- **L5 — Stateful Filter Context & Persistence (`src/memory_manager.py`, `src/session_store.py`):**
  - Preserves active filters (`FilterState`) across follow-up turns (e.g., *"only West"* $\rightarrow$ *"top 5 sub-categories by profit"* $\rightarrow$ *"now for 2016"*).
  - Uses a two-phase **preview $\rightarrow$ execute $\rightarrow$ commit** lifecycle so blocked or failed queries never corrupt active session filters.
  - Persists session state and turn history via JSON-backed `SessionStore`.
- **Modular Pipeline (`src/orchestrator.py`):**
  - `IntentParser` $\rightarrow$ `QueryPlan` $\rightarrow$ `MemoryManager.preview` $\rightarrow$ `SafeDataframeExecutor` $\rightarrow$ `MemoryManager.commit` $\rightarrow$ `ResultExplainer`

---

## Repository Structure

```text
P12-Natural-Language-Data-Analytics-Assistant/
├── app.py                     # Gradio web UI with automatic CLI fallback
├── requirements.txt           # Python dependencies (pandas, gradio, pytest)
├── .env.example               # Optional environment variables template
├── .gitignore                 # Ignores cache, virtualenvs, .env, and runtime sessions
├── .gitattributes             # Enforces consistent LF line endings across OSes
├── data/
│   └── sample.csv             # Superstore dataset (9,994 rows)
├── src/
│   ├── contracts.py           # Data models: DatasetSchema, FilterState, QueryPlan, ExecutionResult
│   ├── intent_parser.py       # Rule-based + optional LLM-backed intent parser
│   ├── allowlist.py           # Strict column, operator, and operation allowlists
│   ├── executor.py            # Read-only pandas execution engine
│   ├── memory_manager.py      # Two-phase filter state manager (preview/commit)
│   ├── session_store.py       # Thread-safe JSON session persistence
│   ├── orchestrator.py        # End-to-end conversation loop & transcript exporter
│   └── explainer.py           # Natural-language response formatter
└── tests/                     # Unit & integration test suite (pytest)
```

---

## Setup & Installation

### 1. Clone and create a virtual environment
```bash
git clone <repository-url>
cd P12-Natural-Language-Data-Analytics-Assistant
python -m venv .venv
```

Activate the environment:
- **Linux / macOS / Git Bash:** `source .venv/bin/activate`
- **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure environment variables (optional)
The assistant runs out of the box using its deterministic rule-based parser. If you plan to wire an optional LLM parser hook or custom paths:
```bash
cp .env.example .env
```

---

## Running the Application

### Launch Gradio Web UI (default)
```bash
python app.py
```
Open the local URL printed in the terminal (typically `http://127.0.0.1:7860`). If `gradio` is not installed in the active environment, `app.py` automatically falls back to the interactive terminal CLI.

### Run the Automated Test Suite
```bash
pytest -v
```

---

## Example Multi-Turn Conversation

1. **User:** `Show total sales by category`
2. **User:** `Filter to West region` *(adds `Region == 'West'` to active `FilterState`)*
3. **User:** `Top 5 sub-categories by profit` *(executes within `Region == 'West'`)*
4. **User:** `Now for 2016` *(updates `Year == 2016` while keeping `Region == 'West'` and re-runs the previous analysis)*
5. **User:** `Reset filters` *(clears active `FilterState`)*

---

## Team Ownership

| Member ID | Name | Primary Module Ownership |
| :--- | :--- | :--- |
| `2025aa05146` | Sri Tejaswini K | `memory_manager.py`, `session_store.py`, `orchestrator.py`, `app.py` |
| `2025ab05271` | Dharmendra Prasad | `contracts.py`, `intent_parser.py`, dynamic schema extraction |
| `2025ab05316` | Rudhrani Asritha Gurram | `allowlist.py`, `executor.py` |
| `2025aa05428` | Surendar S| `explainer.py`, Gradio UI (`app.py`), `executor.py` integration |
