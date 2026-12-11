# Contributions

Project: P12 - Natural-Language Data Analytics Assistant

| Member                 | Email                              | Main part                                        | Main files                                                        | Contribution |
| ---------------------- | ---------------------------------- | ------------------------------------------------ | ----------------------------------------------------------------- | ------------ |
| Dharmendra Prasad      | 2025ab05271@wilp.bits-pilani.ac.in | Shared contracts, intent parser, orchestrator    | `src/contracts.py`, `src/intent_parser.py`, `src/orchestrator.py` | 25%          |
| Gurram Asritha Rudrani | 2025ab05316@wilp.bits-pilani.ac.in | Allowlisted read-only pandas executor            | `src/allowlist.py`, `src/executor.py`                             | 25%          |
| K Sritejaswini         | 2025aa05146@wilp.bits-pilani.ac.in | Filter-context memory and persistent sessions    | `src/memory_manager.py`, `src/session_store.py`                   | 25%          |
| Surendar S             | 2025aa05428@wilp.bits-pilani.ac.in | Result explainer, Gradio user interface, dataset | `src/explainer.py`, `app.py`, `data/sample.csv`                   | 25%          |

## Details

**Dharmendra Prasad**

- Defined FilterState, QueryPlan, ExecutionResult and DatasetSchema.
- Built the rule-based intent parser, including refusal of unsafe, unsupported and unknown-value requests.
- Built the conversation orchestrator and the dynamic schema support.

**Gurram Asritha Rudrani**

- Implemented the allowlist and the executor: column, metric, aggregation, sort and top-k validation.
- Added the executor tests.

**K Sritejaswini**

- Implemented the memory manager with preview/commit, so state changes only on success.
- Implemented the JSON session store.
- Added the memory and session tests.

**Surendar S**

- Implemented the result explainer and the Gradio chat interface.
- Prepared the Superstore dataset used by the app (`data/sample.csv`).
- Added the explainer tests.

## Shared work

- Integration of all modules through `app.py` and the orchestrator.
- Final fixes after review: unknown-value and comparison refusals, distinct order counts, chronological trends, session resume on restart.
- Test execution, evidence collection and the final report.
