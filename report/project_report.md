

\# PROJECT REPORT



\# Natural-Language Data Analytics Assistant



\## 1. Abstract



The Natural-Language Data Analytics Assistant is a Python-based application that allows users to analyse data by entering questions in simple English.



The application uses Pandas to process the Superstore dataset and provides results such as total sales, sales by region, top-performing categories and filtered data.



The system also maintains filter information across multiple queries and blocks unsupported operations to protect the dataset.



\## 2. Introduction



Data analysis often requires users to understand programming languages and write queries to retrieve information.



This project provides a simple way to interact with a dataset using natural-language questions. Users can enter their questions and receive analytical results without writing Pandas code themselves.



The application is developed using Python, Pandas and Gradio.



\## 3. Project Objectives



\- Allow users to analyse data using natural-language queries.

\- Provide sales and profit summaries.

\- Support filtering and grouping operations.

\- Maintain filter information across multiple queries.

\- Validate user requests before execution.

\- Prevent unsafe operations on the dataset.

\- Display results in an understandable format.



\## 4. Dataset Description



The project uses the Superstore dataset.



The dataset contains 9,994 records and 21 original columns.



Some important columns include:



\- Order ID

\- Order Date

\- Ship Mode

\- Customer Name

\- Segment

\- Region

\- State

\- City

\- Category

\- Sub-Category

\- Product Name

\- Sales

\- Quantity

\- Discount

\- Profit



The application also prepares Year and Month columns from Order Date when they are not already available.



\## 5. System Architecture



The application contains the following main components:



1\. User Interface – Accepts questions from users.

2\. Intent Parser – Identifies the type of user request.

3\. Orchestrator – Coordinates the application components.

4\. Memory Manager – Maintains filter information.

5\. Safe DataFrame Executor – Executes validated operations.

6\. Allowlist Validation – Checks permitted operations and columns.

7\. Pandas – Processes the dataset.

8\. Result Explainer – Prepares the response.

9\. Session Store – Maintains session information.



The architecture diagrams are available in the docs folder.



\## 6. Technologies Used



| Technology | Purpose |

|---|---|

| Python | Application development |

| Pandas | Data processing |

| Gradio | User interface |

| Pytest | Automated testing |

| CSV | Dataset storage |

| Git | Version control |

| GitHub | Team collaboration |

| Mermaid | Architecture diagrams |



\## 7. Main Features



\### 7.1 Natural-Language Queries



Users can enter questions such as:



\- total sales

\- sales by region

\- top 5 sub-categories by profit

\- describe



\### 7.2 Data Filtering



Users can apply filters to the dataset.



Example:



only West



The application filters the records based on the selected region.



\### 7.3 Filter Memory



The application maintains active filters across multiple queries.



For example:



1\. Enter only West.

2\. Enter total sales.

3\. The application calculates sales for the West region.



\### 7.4 Reset Filters



Users can enter clear filters to remove active filters and return to the full dataset.



\### 7.5 Safe Execution



The application checks operations, columns, aggregation methods and filter operators before processing requests.



Unsupported and unsafe operations are blocked.



\### 7.6 Dataset Summary



Users can request summary statistics for numeric columns.



\## 8. Implementation



The application is developed using Python.



Pandas is used to load and process the Superstore dataset. The Intent Parser identifies the user's request and prepares a query plan.



The Orchestrator coordinates the parser, memory manager and executor. The Safe DataFrame Executor validates the request and performs the required operation.



The Result Explainer prepares the final output for the user.



\## 9. Testing and Results



The project was tested using Pytest.



Latest full test execution:



| Test Result | Count |

|---|---:|

| Total Tests | 84 |

| Passed | 84 |

| Failed | 0 |



Execution time: 2.92 seconds.



The tests cover dataset loading, filtering, grouping, aggregation, sorting, memory management, session storage and invalid requests.



The detailed test results are available in the evidence folder.



\## 10. Sample Use Cases



| User Query | Expected Output |

|---|---|

| total sales | Total sales value |

| sales by region | Sales grouped by region |

| top 5 sub-categories by profit | Top five sub-categories |

| only West | Records from West region |

| clear filters | Reset active filters |

| delete all records | Request blocked |



\## 11. Security and Validation



The application uses allowlisted operations and columns to control data access.



It supports equality filters and validates filter values based on their data types.



Unsupported operations and invalid requests are rejected. The executor works on a copy of the DataFrame for processing.



\## 12. Limitations



\- The supported query patterns are limited to the implemented parser rules.

\- Only allowlisted operations and columns are supported.

\- Equality filters are supported in the current phase.

\- The application analyses the configured dataset rather than automatically connecting to external databases.



\## 13. Future Enhancements



\- Support more natural-language query patterns.

\- Add more filtering options.

\- Support additional datasets.

\- Improve visualisation of analytical results.

\- Add more analytical features.



\## 14. Conclusion



The Natural-Language Data Analytics Assistant provides a simple way to analyse structured data using natural-language queries.



The project combines Python, Pandas, Gradio and automated testing to provide data analysis, filtering, memory management and safe execution.



The successful execution of all 84 tests demonstrates that the implemented test cases are passing.



\## 15. Project Evidence



The project evidence is organised into the following folders:



\- evidence – Conversation transcripts and test execution results.

\- docs – Architecture diagrams, use cases and technology choices.

\- report – Project report.



