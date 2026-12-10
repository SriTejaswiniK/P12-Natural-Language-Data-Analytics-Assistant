

\# Use Case Documentation



\## Project: Natural-Language Data Analytics Assistant



\### 1. Introduction



This document explains the different ways users can interact with the Data Analytics Assistant to analyse the Superstore dataset using natural-language queries.



\### 2. Use Case Scenarios



| Use Case | User Input | Expected Result |

|---|---|---|

| View Total Sales | total sales | Displays the total sales value from the dataset. |

| Sales by Region | sales by region | Displays sales grouped by region. |

| Top 5 Sub-Categories | top 5 sub-categories by profit | Displays the top five sub-categories based on profit. |

| Apply Filter | only West | Filters the dataset to show records from the West region. |

| Analyse Filtered Data | total sales | Calculates total sales using the active filter. |

| Clear Filters | clear filters | Removes active filters and returns to the full dataset. |

| Block Unsafe Request | delete all records | Blocks the request and prevents data deletion. |

| Dataset Summary | describe | Displays summary statistics for numeric columns. |



\### 3. Main Users



\- Business users who need sales information.

\- Students who want to explore datasets.

\- Data analysts who need quick summaries.

\- Users who prefer asking questions instead of writing code.



\### 4. Expected Benefits



\- Easy interaction using natural language.

\- Faster access to sales information.

\- Supports filtering and grouped analysis.

\- Maintains filter context across multiple queries.

\- Prevents unsupported and unsafe operations.



\### 5. Conclusion



The assistant makes dataset analysis easier by allowing users to ask questions in simple language and receive structured results.



