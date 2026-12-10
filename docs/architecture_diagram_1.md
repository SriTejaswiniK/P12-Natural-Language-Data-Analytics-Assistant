
# Architecture Diagram 1 - Overall System Architecture

```mermaid
flowchart TD
    A[User] --> B[Gradio User Interface]
    B --> C[Orchestrator]
    C --> D[Intent Parser]
    C --> E[Memory Manager]
    C --> F[Safe DataFrame Executor]
    F --> G[Allowlist Validation]
    F --> H[Pandas Data Processing]
    H --> I[Superstore CSV Dataset]
    F --> J[Execution Result]
    J --> K[Result Explainer]
    K --> B
    C --> L[Session Store]
    L --> M[Conversation History]
```

## Description

The user enters a question through the interface. The Orchestrator handles the request and connects the parser, memory manager and executor. The executor checks the request and processes the dataset using Pandas. The result is explained and shown to the user.
