# SemantiQuery

**Natural Language to SQL Semantic Search Engine with Query Memory**

---

## Overview

SemantiQuery is an AI-powered semantic search system that allows users to query a structured enterprise database using plain English instead of SQL.

The system understands a user's intent using Natural Language Processing (NLP) and Sentence-BERT embeddings, maps it to predefined database logic, generates SQL queries automatically, executes them on an Azure SQL database, and stores reusable query views for future requests.

This project demonstrates a practical implementation of a Natural Language Interface to Databases (NLIDB) commonly used in enterprise analytics, procurement systems, and internal business intelligence tools.

---

## Problem Statement

In many organizations, important operational data exists inside relational databases. However:

* Non-technical users cannot write SQL queries
* Business teams depend on developers or data teams
* Repeated queries waste computational resources
* Systems lack learning from previous user interactions

This project solves these problems by enabling users to retrieve database information through natural language while also learning frequently asked queries.

---

## Key Features

* Natural language query understanding
* Semantic intent matching using Sentence-BERT
* Automatic SQL query generation
* Azure SQL database integration
* Query caching using SQL Views
* Query usage analytics
* Failed query logging for improvement
* Keyword extraction using RAKE + SpaCy NER

---

## System Architecture

User Query → NLP Processing → Semantic Intent Matching → SQL Logic Mapping → SQL View Creation → Database Execution → Result Retrieval → Query Memory Storage

---

## How It Works

### 1. Keyword Extraction

The system extracts important words from the user query using:

* RAKE (Rapid Automatic Keyword Extraction)
* SpaCy Named Entity Recognition (NER)

Example:

```
User: "Show me AI vendors with active contracts"
Extracted: ["AI vendors", "active contracts"]
```

---

### 2. Semantic Intent Matching

The query is embedded using Sentence-BERT (`all-MiniLM-L6-v2`).
It is compared against an intent catalog stored in the database (`dummy_dataset.csv`).

The system finds the most semantically similar intent using cosine similarity.

---

### 3. SQL Query Generation

Each intent in the catalog contains predefined SQL logic:

Example catalog entry:

```
Intent: AI solution providers
Logic: Contract_Overview LIKE '%Artificial Intelligence%'
```

Generated SQL:

```
SELECT * FROM vendors_demo
WHERE Contract_Overview LIKE '%Artificial Intelligence%'
```

---

### 4. SQL View Creation (Query Caching)

Instead of executing the SQL every time, the system creates a persistent SQL View:

```
CREATE VIEW filtered_queryview_xxx AS SELECT ...
```

If a similar query is asked again, the system directly executes the existing view instead of recomputing AI logic.

This significantly improves performance and simulates real enterprise search caching.

---

### 5. Query Memory & Analytics

The system stores queries in a `UserQuery` table:

* user query
* extracted keywords
* created SQL view
* number of times asked

This enables search analytics and optimization.

---

### 6. Failed Query Logging

If no intent matches the query, it is logged into `FailedQueries`.
This helps improve the intent catalog over time.

---

## Database Tables

### vendors_demo

Main vendor dataset containing:

* Vendor name
* Contact details
* Contract information
* Sales performance
* Certification status

### dataset

Intent catalog mapping natural language → SQL logic.

### UserQuery

Stores successful user queries and tracks frequency.

### FailedQueries

Stores unrecognized queries for system improvement.

---

## Tech Stack

* Python
* Sentence-Transformers (SBERT)
* SpaCy
* RAKE-NLTK
* PyTorch
* Pandas
* Azure SQL Database
* PyODBC
* dotenv

---

## Installation

### 1. Clone the repository

```
git clone https://github.com/yourusername/SemantiQuery.git
cd SemantiQuery
```

### 2. Install dependencies

```
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python -m nltk.downloader stopwords

```

### 3. Configure environment variables

Create a `.env` file:

```
DB_HOST=your_server.database.windows.net
DB_PORT=1433
DB_NAME=your_database
DB_USER=your_username
DB_PASSWORD=your_password
```

---

## Running the Project

```
python main.py
```

Enter queries such as:

```
AI vendors
active contracts
cloud service providers
vendors with highest revenue
female owned vendors
```

Type `exit` to stop.

---

## Example Query

Input:

```
show cloud service providers
```

Output:
Returns vendor records whose contract overview contains AWS, Azure, or Google Cloud.

---

## Project Contributions

This project demonstrates:

* Applied NLP
* Semantic search
* Enterprise database integration
* NL2SQL architecture
* Query optimization and caching

---

## Future Improvements

* Replace intent catalog with LLM SQL generation
* Add conversational chat interface
* Integrate with Power BI dashboards
* Support dynamic filtering (date ranges, numeric queries)
* Add vector database retrieval (FAISS)

---

## License

MIT License
