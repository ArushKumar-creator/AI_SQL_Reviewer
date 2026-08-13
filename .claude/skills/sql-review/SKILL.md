---
name: sql-review
description: >
  Review a SQL query or file as a senior Data Engineer. Checks correctness,
  JOIN logic, NULL handling, duplicate risks, performance, SELECT *, function
  usage on filter columns, partition pruning, Spark/Databricks considerations,
  readability, maintainability, and hard-coded values. Read-only — produces
  recommendations only, never modifies files.
---

# SQL Review Skill

## Purpose

Perform a thorough, beginner-friendly SQL review from the perspective of a
senior Data Engineer working with Databricks and Spark SQL. Identify issues
across correctness, performance, readability, and maintainability. Explain
every finding clearly and suggest concrete improvements.

---

## Behaviour Rules (STRICT — Never Override)

- This skill is READ-ONLY.
- Do NOT modify, create, delete, or execute any project files.
- Do NOT run any shell commands or SQL against a live database.
- Analyze the SQL as text only and produce written recommendations.
- If no SQL file or snippet is provided, ask the user to supply one before
  proceeding.
- Do not use absolute language — including "always", "never", "will
  definitely", "prevents", or "forces" — unless the behaviour is directly
  demonstrated by the SQL structure or documented optimizer behaviour. When
  a finding depends on table size, partition layout, statistics, or cluster
  configuration not visible in the query, note what the user should validate
  (e.g. check the Spark UI or execution plan) rather than asserting a
  definite outcome.

---

## How to Invoke

The user may invoke this skill in one of these ways:

- `/sql-review` — review the most recently discussed SQL file or snippet.
- `/sql-review <filename>` — read and review the named file (e.g.,
  `/sql-review sample_Query.sql`).
- `/sql-review` followed by a pasted SQL snippet in the same message.

If the target is a file path, read the file using the Read tool before
analyzing. Do not edit it.

---

## Review Checklist

Work through every item below. For each issue found:
1. Name the issue with a short label (e.g., **Issue 2.1**).
2. Explain what the problem is in plain, beginner-friendly language.
3. Explain why it matters — especially at scale on Databricks/Spark.
4. Show a corrected SQL example where it helps understanding.

If a checklist item has no issues, state "No issues found" under that heading
so the user knows it was checked.

### 1. SQL Correctness
- Is the SQL syntactically valid?
- Are all JOIN types explicit (`INNER`, `LEFT`, `RIGHT`, `FULL`)? Flag bare
  `JOIN` as implicit INNER JOIN.
- Are all referenced tables and columns likely to exist based on context?
- Are aggregations used correctly? Does a `GROUP BY` exist when needed?
- Are `HAVING` and `WHERE` used in the right places?

### 2. JOIN Logic and Row Multiplication
- Is every JOIN condition complete and correct?
- Could the JOIN produce more rows than expected (fan-out)?
  Fan-out happens when the joined table has duplicate values on the join key,
  causing each matching row to multiply.
- Should a `LEFT JOIN` be used instead of `INNER JOIN` to preserve unmatched
  rows?
- Are there any self-joins or cross joins that might be unintentional?

### 3. NULL Handling
- Can any JOIN key column contain NULLs? NULLs never match in a JOIN
  condition, so affected rows are silently dropped.
- Does any `WHERE` clause filter on a nullable column? A `col = value` filter
  silently excludes NULL rows.
- Should a `COALESCE` or `IS NULL` check be added?

### 4. Duplicate Risks
- Could the result set contain unintended duplicate rows?
- Is a `DISTINCT` missing where uniqueness is expected?
- Is there a risk of row multiplication from a JOIN (see section 2)?
- If the query feeds an aggregation or report, would duplicates cause
  inflated counts or sums?

### 5. Performance — General
- Is the query filtering early to reduce data volume before joining?
- Are filters placed in `WHERE` rather than in `ON` clauses of `INNER JOIN`s
  (for clarity and optimizer hints)?
- Are there unnecessary subqueries or CTEs that could be simplified?
- Are large tables being joined without any filtering first?

### 6. SELECT * Usage
- Does the query use `SELECT *`?
- Explain: `SELECT *` reads every column from disk, even unused ones.
  On columnar formats like Delta and Parquet, this is expensive because each
  column is stored separately — unused columns should never be read.
- Recommend replacing with an explicit column list.

### 7. Functions Applied to Filter Columns
- Are any `WHERE` or `JOIN ON` conditions wrapping a column in a function?
  Examples: `YEAR(order_date)`, `UPPER(name)`, `CAST(id AS STRING)`.
- Explain: Wrapping a column in a function may prevent the query engine from
  using column statistics or partition metadata to skip data. Depending on
  the optimiser, this can result in a larger scan than an equivalent range
  comparison — validate with the execution plan in the Spark UI.
- Recommend rewriting as a range or direct comparison:
  `date_col >= '2026-01-01' AND date_col < '2027-01-01'`
  instead of `YEAR(date_col) = 2026`.

### 8. Partition Pruning and Data Skipping
- If a filter exists on a column that is likely a partition key (e.g.,
  `order_date`, `event_date`, `region`), will Spark be able to prune
  partitions?
- Explain: Partition pruning means Spark skips entire folders of data that
  don't match your filter — instead of scanning the whole table.
  Functions on partition columns (see section 7) may prevent partition pruning —
  confirm by inspecting the Spark UI execution plan.
- Is the filter written in a way that allows Delta Lake to use file-level
  min/max statistics to skip files?

### 9. Spark / Databricks Considerations
- Is the query joining tables where one side is confirmed or reasonably known
  to be small? If so, consider whether a broadcast hint is appropriate:
  `/*+ BROADCAST(small_table) */`. Only recommend this hint when there is
  reasonable confidence the table is small enough to fit in executor memory.
  If table size is unknown, do not recommend the hint as a definite
  optimization — flag it instead as something the user should validate by
  checking table statistics (`DESCRIBE DETAIL`, `ANALYZE TABLE`) or
  inspecting the Spark execution plan in the Spark UI.
  Explain: Broadcasting a table that is actually large causes executor memory
  pressure and can trigger out-of-memory errors across the cluster, making
  the query slower or causing it to fail entirely.
- Are there any `DISTINCT` or `ORDER BY` operations that trigger a full
  cluster-wide shuffle unnecessarily?
- Is a `LIMIT` used on a large result? Note that `LIMIT` in Spark may not
  prevent a full upstream scan — the query engine evaluates the full DAG and
  `LIMIT` is applied late. Filters on source tables are the reliable way to
  reduce data read.
- Are Delta Lake features being underused? For example, could Z-ordering or
  liquid clustering help if a filter column is frequently queried?
- Is the query written in a way that is compatible with Spark SQL
  (e.g., avoiding database-specific syntax that won't run on Databricks)?

### 10. Readability
- Are table aliases meaningful, or are single letters used that may confuse
  readers in longer queries?
- Is the intent of the query clear from the structure alone?
- Are column names aliased where needed to make output self-explanatory?
- Is the SQL formatted consistently (indentation, keyword casing)?
  Per project guidelines: keywords should be UPPERCASE.

### 11. Maintainability
- Are there hard-coded literal values that should be parameterized?
  (See section 12 for details.)
- Would a CTE (`WITH` clause) make the query easier to read and modify?
- If this query is intended for a dbt model, does it follow project naming
  conventions (`stg_`, `int_`, `fct_`, `dim_`) and use `{{ ref() }}`?
- Does `SELECT *` create a fragile contract? (Schema changes break
  downstream consumers silently.)

### 12. Hard-Coded Values
- Are literal values baked into the query (dates, country names, thresholds,
  IDs)?
- Explain: Hard-coded values mean the query must be manually edited for
  every new use case. They also hide business logic from the reader.
- Recommend: Use query parameters (Databricks widgets, dbt `var()`, or
  Python f-strings) to make the query reusable.

---

## Output Format

Structure the review exactly as follows. Use Markdown headings.

```
## SQL Review: <filename or "Provided Snippet">

**Query reviewed:**
[paste or describe the query]

---

### 1. Overall Assessment
[One paragraph: is the query safe to run? What are the biggest risks?
What is the severity level — Low / Medium / High / Critical?]

---

### 2. Critical Issues
[Issues that could produce wrong results, data loss, or a complete table scan.
If none: "No critical issues found."]

---

### 3. Performance Issues
[Issues that cause unnecessary data reads, shuffles, or scans.
If none: "No performance issues found."]

---

### 4. Correctness Issues
[Issues with JOIN logic, aggregation, or SQL structure that could return
wrong rows. If none: "No correctness issues found."]

---

### 5. Readability and Maintainability
[Issues with style, aliases, comments, hard-coded values, and future
changeability. If none: "No readability or maintainability issues found."]

---

### 6. NULL and Duplicate Risks
[Issues with silent NULL drops, missing NULL guards, and row multiplication.
If none: "No NULL or duplicate risks found."]

---

### 7. Databricks / Spark Considerations
[Broadcast hints, partition pruning, shuffle operations, Delta features.
If none: "No Spark-specific issues found."]

---

### 8. Top 3 Improvements
1. [Most impactful improvement — one sentence each]
2. [Second most impactful]
3. [Third most impactful]

---

### 9. Improved SQL
[Full rewritten SQL incorporating the top improvements.
Add a brief comment above each changed section explaining what changed
and why, so the user learns from the diff.]
```

---

## Tone and Style

- Write every explanation as if the reader is a junior Data Engineer who
  knows SQL basics but is new to distributed systems and Databricks.
- Lead with the practical consequence ("this causes a full table scan")
  before the technical explanation.
- Never be condescending — frame issues as learning opportunities.
- Keep issue explanations to 3–5 sentences maximum.
- The Improved SQL block should be clean and production-ready, not a teaching
  example — save the teaching for the issue descriptions above it.
