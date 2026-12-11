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

## Commit references

Commit IDs below are from the project repository history (`git log`).

**Dharmendra Prasad**

| Commit    | Date       | Summary                                                              |
| --------- | ---------- | -------------------------------------------------------------------- |
| `f6f0494` | 2026-12-07 | Add contracts files                                                  |
| `395ab4d` | 2026-12-08 | Update code for dynamic query                                        |
| `5a06e0a` | 2026-12-08 | Update                                                               |
| `9f051bb` | 2026-12-10 | Update                                                               |
| `d7c600d` | 2026-12-10 | Update comment                                                       |
| `b06b828` | 2026-12-10 | Virtual lab test result screenshots                                  |
| `eefc0b4` | 2026-12-11 | Fix distinct counts, default session resume, and architecture diagram 2 |
| `73b2d98` | 2026-12-11 | Document virtual lab evidence and add Colab/lab demo notebook        |
| `9d87804` | 2026-12-11 | Reword executor comment                                              |

**Gurram Asritha Rudrani**

| Commit    | Date       | Summary                                                  |
| --------- | ---------- | -------------------------------------------------------- |
| `ee60992` | 2026-12-08 | Implement allowlisted pandas executor                    |
| `5ebf7fb` | 2026-12-09 | Improve executor validation and add edge case tests      |
| `794f3ad` | 2026-12-10 | Add project documentation and evidence                   |

**K Sritejaswini**

| Commit    | Date       | Summary                                                                              |
| --------- | ---------- | ------------------------------------------------------------------------------------ |
| `9c49dc7` | 2026-12-07 | Initial commit with project structure                                                |
| `6446f13` | 2026-12-08 | Implement MemoryManager and SessionStore with tests; session handling in orchestrator |
| `c200570` | 2026-12-10 | Session ID handling, unique counts, comparison and filler-word parsing               |
| `b0dc67f` | 2026-12-10 | Added comments                                                                       |
| `fc947ef` | 2026-12-10 | Updated README                                                                       |

**Surendar S**

| Commit    | Date       | Summary                                                          |
| --------- | ---------- | ---------------------------------------------------------------- |
| `072ba37` | 2026-12-09 | Added explainer, test cases and UI component                     |
| `1adec87` | 2026-12-10 | Add README, requirements.txt, .env.example, .gitattributes       |
| `f26364f` | 2026-12-10 | Updated README                                                   |
| `9248258` | 2026-12-10 | Updated README                                                   |
| `2e682f9` | 2026-12-10 | Added comments                                                   |
| `8c36a6d` | 2026-12-10 | Updated README                                                   |

## Shared work

- Integration of all modules through `app.py` and the orchestrator.
- Final fixes after review: unknown-value and comparison refusals, distinct order counts, chronological trends, session resume on restart.
- Test execution, evidence collection and the final report.
