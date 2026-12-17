# Lumen Analyst: AI Business Analyst Agent

Ask questions about a sales database in plain English. The agent writes SQL, runs it read-only, and returns a chart, a table, and a plain-English explanation. Follow-ups remember context, and every query is audit-logged.

## Run
```bash
pip install -r requirements.txt
cp .env.example .env      # then set XAI_API_KEY
streamlit run app.py
```
The sample database (`business.db`) is created on first launch. Reset it with `python database.py`.

## Files
- `app.py` — Streamlit UI (Ask, Dashboard, Data explorer, Audit log) with custom CSS
- `agent.py` — Grok (xAI) prompt, SQL validation, read-only execution, self-correction, audit logging
- `database.py` — seeds regions, employees, customers, products, orders, order_items
- `audit.db` — created automatically; stores the query log

## Safety layers
1. Only a single `SELECT`/`WITH` statement; comments and write keywords are rejected.
2. SQLite opened with `mode=ro`.
3. A SQLite authorizer denies everything except reads.
4. Results capped at 1,000 rows.
