# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Purpose

A learning project for a Data Engineer building skills in SQL, Python, PySpark, Databricks, dbt, and Git. The tool uses AI to review SQL queries for correctness, performance, and maintainability — and will grow to cover dbt models, PySpark jobs, and optimization suggestions.

## Running the Project

```bash
python app.py
```

To launch the reviewer UI (Streamlit):

```bash
python -m streamlit run ui/streamlit_app.py
```

## Project Structure

- `app.py` — entry point; runs the application
- `config.py` — application constants (`APP_NAME`, `VERSION`, `AUTHOR`)
- `prompts.py` — stores prompt templates used to instruct the AI reviewer
- `requirements.txt` — Python dependencies (`pyspark`, `pytest`)
- `jobs/` — PySpark transformation jobs; each script is a standalone job with a `main()` entry point
- `models/` — dbt models organised by layer (`stg_`, `int_`, `fct_`, `dim_`)
- `tests/` — unit tests; `tests/pyspark/` contains PySpark job tests using in-memory DataFrames
- `.claude/skills/` — Claude Code review skills (`sql-review`, `dbt-review`, `pyspark-review`, `esp-migration-review`)

## Engineering Guidelines

### SQL
- Use uppercase for keywords: `SELECT`, `FROM`, `WHERE`, `JOIN`.
- Always alias tables: `FROM orders AS o`.
- Avoid `SELECT *` — name columns explicitly.
- Filter early to reduce data scanned.
- Use `--` comments to explain non-obvious logic.

### dbt
- Name models by layer: `stg_`, `int_`, `fct_`, `dim_`.
- Use `{{ ref('model_name') }}` to reference models — never hardcode table names.
- Add descriptions to models and columns in `.yml` files.
- Test a single model with: `dbt run --select model_name`.

### PySpark
- Use DataFrames over RDDs unless there is a specific reason not to.
- Cache (`df.cache()`) only when a DataFrame is reused multiple times.
- Avoid `collect()` on large datasets — it loads everything into driver memory.
- Use `printSchema()` and `show()` to inspect data during development.

### Databricks
- Detach notebooks from clusters when not actively working.
- Store data in Delta tables for reliability and time-travel support.
- Use Databricks Repos to keep notebooks in sync with this Git repository.
- Prefix experiment notebooks with your initials or a ticket number.

### Git
- Work on feature branches: `git checkout -b feature/your-feature-name`.
- Write clear commit messages: `Add SQL style guide to prompts`.
- Pull from `main` before starting new work to avoid merge conflicts.
- Open a pull request and request a review before merging into `main`.

## Safety Rules

- Never expose secrets, API keys, or passwords in code or commit messages.
- Never commit `.env` files — they are git-ignored for a reason.
- Never modify production data directly; use dev or staging environments.
- Ask before running destructive operations (`DROP`, `DELETE`, `TRUNCATE`, `git reset --hard`).
- Always branch from `main` — do not commit directly to `main`.
- When business logic or requirements are unclear, ask the user for clarification instead of making assumptions.
