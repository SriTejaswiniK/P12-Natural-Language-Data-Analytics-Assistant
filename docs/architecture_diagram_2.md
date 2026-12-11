# Architecture Diagram 2 - Query Processing and Data Flow

```mermaid
flowchart TD
    A[User Query] --> B[Intent Parser]
    B --> C{Is Request Supported?}
    C -->|No| D[Return Blocked Response]
    C -->|Yes| E[Memory Manager: preview]
    S[(Filter State)] -. READ active filters .-> E
    E --> F[Prepare Query Plan]
    F --> G[Safe DataFrame Executor]
    G --> H[Validate Operation and Filters]
    H -->|Not allowlisted| D
    H -->|Allowed| I[Apply Filters to Dataset]
    I --> J[Perform Pandas Analysis]
    J --> K[Create Execution Result]
    K --> L[Memory Manager: commit]
    L -. WRITE updated filters .-> S
    L --> M[Result Explainer]
    M --> N[Display Response]
    D --> N
```

## Description

The user submits a query, which is processed by the Intent Parser. The Memory Manager reads the active filter state to build a preview of the query plan. The executor validates the request against the allowlist and performs the read-only operation on the dataset. Only after the execution succeeds does the Memory Manager commit (write) the updated filter state, so blocked or failed queries never change the conversation context. The Result Explainer prepares the response for the user.
