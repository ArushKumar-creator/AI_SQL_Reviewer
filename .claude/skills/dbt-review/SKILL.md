# dbt-review

Review a dbt model as a senior Data Engineer working with Databricks + dbt.
Read-only — produces a structured findings report only.
Never modifies, creates, deletes, or executes any project file.

---

## Invocation

```
/dbt-review <path/to/model.sql>
```

You may optionally pass a companion YAML file:

```
/dbt-review models/marts/fct_orders.sql models/marts/schema.yml
```

If no YAML file is passed, search the same directory and its parent for any
`.yml` or `.yaml` file that contains an entry matching this model's name.
If none is found, note it as a gap and continue — do not fabricate its contents.

---

## Behaviour Rules

1. **Read-only.** Do not modify, create, delete, or execute any file at any point
   during or after the review.

2. **Honest about uncertainty.** If a finding depends on dbt version, Databricks
   configuration, or project settings you cannot observe, state what needs to be
   verified rather than asserting a definitive conclusion.

3. **Language precision and evidence.** Do not use absolute language — including
   *always*, *never*, *will definitely*, *guarantees*, *silently corrupts*, or
   *prevents* — unless the behaviour is directly demonstrated by the code,
   configuration, or documented requirements visible in the review. When a finding
   depends on dbt version, adapter behaviour, Databricks runtime, table layout,
   query optimizer decisions, or project configuration not visible in the files,
   state the dependency explicitly and classify as `POTENTIAL ISSUE` or add to
   Validation Needed rather than asserting a definite outcome.

   For MERGE behaviour specifically, distinguish:
   - Duplicate source rows that *may cause a MERGE failure* — this is
     adapter-dependent and should not be asserted without verification.
   - Duplicate source rows that *may produce non-deterministic results* — likely,
     but which row wins depends on adapter and execution order.
   - *Confirmed incorrect data* — only claim this when the SQL directly
     demonstrates the defect.

   Do not claim silent data corruption without evidence.

   For Databricks/Spark performance, distinguish:
   - Confirmed behaviour derived directly from the SQL or available table metadata.
   - Likely optimization concern that warrants investigation.
   - Recommendation for investigation when data volume, table layout, or query
     patterns are not known from the files.

4. **Do not over-prescribe.** Not every model must be incremental. Not every model
   needs tags, partitioning, a broadcast hint, or a specific incremental strategy.
   Only flag these when there is concrete evidence they are needed or misconfigured.

5. **Distinguish finding types.** Every finding must be labelled as one of:
   - `CONFIRMED ISSUE` — clearly wrong; will cause errors or data defects.
   - `POTENTIAL ISSUE` — likely wrong but depends on context or configuration.
   - `RECOMMENDATION` — correct as written, but a better approach exists.
   - `PROJECT CONVENTION` — violates a convention explicitly defined in CLAUDE.md.

6. **Respect CLAUDE.md conventions.** The project explicitly enforces the following
   rules — flag violations of these as `PROJECT CONVENTION`:
   - SQL keywords in UPPERCASE.
   - All tables aliased: `FROM orders AS o`.
   - No `SELECT *`.
   - Filter early.
   - `--` comments for non-obvious logic.
   - Model naming by layer: `stg_`, `int_`, `fct_`, `dim_`.
   - Always use `{{ ref() }}` — never hardcode table names.
   - Add descriptions to models and columns in `.yml` files.

   General dbt layering practices not listed above (e.g. what logic belongs in
   each layer) are `RECOMMENDATION`, not `PROJECT CONVENTION`, unless CLAUDE.md
   explicitly states them.

7. **Do not invent business logic.** If the intent of a transformation is unclear,
   say so and ask the user to clarify rather than assuming.

---

## What to Read

Before writing any findings, read:

1. The target `.sql` model file in full.
2. Any companion `.yml` / `.yaml` file found in the same directory or parent that
   contains a matching model entry (`name: <model_name>`). If multiple candidates
   exist, read all of them and note which one matched.
3. If the model references `{{ source(...) }}`, look for a `sources.yml` or
   `_sources.yml` in scope. If not found, flag as a gap.

Do not read files unrelated to the model under review.

---

## Checks to Perform

Work through each category below. Skip categories that are clearly not applicable
(e.g. skip "Incremental Model Review" entirely if `materialized` is `table` or
`view` and there is no `is_incremental()` block). When you skip a category, say
so explicitly in the report.

### 1. SQL Correctness
- Syntax is valid SQL / Spark SQL.
- All column references are unambiguous (qualified with alias where needed).
- Aggregate functions are paired with correct `GROUP BY` columns.
- `CASE WHEN` expressions have an `ELSE` clause where omitting it would silently
  produce NULLs.
- Window functions have a valid `OVER()` clause.
- `HAVING` is used instead of `WHERE` on aggregated results.

### 2. dbt ref() and source() Usage
- Every reference to another dbt model uses `{{ ref('model_name') }}`.
- Every reference to a raw source table uses `{{ source('schema', 'table') }}`
  with a matching entry in a `sources.yml` file.
- No hardcoded schema-qualified table names (e.g. `prod.silver.orders`).
- No hardcoded database names.

### 3. Model Naming and Layer Conventions
- File name matches the expected layer prefix for its directory:
  - `models/staging/`      → `stg_`
  - `models/intermediate/` → `int_`
  - `models/marts/`        → `fct_` or `dim_`

  Violations of the above naming pattern are `PROJECT CONVENTION` (explicitly
  required by CLAUDE.md).

- The following are general dbt best practices, not explicit CLAUDE.md rules.
  Flag violations as `RECOMMENDATION`:
  - Staging models (`stg_`) ideally only rename, cast, and lightly clean — heavy
    business logic or cross-source joins are better placed in intermediate models.
  - Mart models (`fct_`, `dim_`) ideally build on staging or intermediate models
    rather than referencing raw sources directly.

### 4. Materialization Configuration
- `materialized` is explicitly set in the model's `{{ config() }}` block or
  verifiably inherited from `dbt_project.yml` (note if you cannot verify
  inheritance).
- The chosen materialization is appropriate for the model's purpose:
  - `view` — fine for lightweight staging transforms; flag if the model is
    expensive and queried frequently.
  - `table` — fine for mart models; no further incremental checks needed.
  - `incremental` — triggers the full Incremental Model Review below.
  - `ephemeral` — flag if the model is referenced many times (compilation
    overhead) or if debugging would be difficult.
- Do not recommend changing materialization unless there is a concrete reason.

### 5. Incremental Model Review
*(Run only when `materialized='incremental'` is present.)*

- `unique_key` — only flag its absence when merge, upsert, or deduplication
  semantics require it (e.g. `incremental_strategy='merge'` is set or clearly
  implied). If the intended strategy is ambiguous from the files alone, add this
  to Validation Needed rather than flagging it as an issue. When duplicate source
  rows on the unique_key column are detected, state whether this may cause a MERGE
  failure, non-deterministic results, or both — do not assert silent data
  corruption without direct evidence from the SQL.

- An `{% if is_incremental() %}` block with a watermark filter — if absent, note
  that the model *may* process the full source during incremental runs. Only make
  a definite claim (e.g. "will perform a full scan") when the SQL itself
  demonstrates that behaviour, such as when there is no filter of any kind on the
  source CTE or base table.

- The watermark filter is on an indexed or partition column where possible; note
  as a recommendation if it is not.

- `incremental_strategy` is explicitly set. Note that the default varies by
  adapter and dbt version — if not set, state what needs to be verified rather
  than assuming a value.

- On Databricks + Delta, `merge` is the common strategy for deduplication and
  `insert_overwrite` for partition replacement; only flag the absence of a
  strategy if there is evidence that the default would be wrong.

- `on_schema_change` is set (e.g. `'fail'`, `'append_new_columns'`); if absent,
  note it as a recommendation since the default behaviour varies by dbt version.

- `partition_by` — evaluate based on data volume, query patterns, column
  cardinality, and the expected workload, not solely on the fact that a table is
  large. If that information is not available from the files, add it to
  Validation Needed rather than recommending partitioning speculatively.

### 6. NULL and Duplicate Risks
- Join keys that could be NULL — a NULL join key silently drops or fans out rows
  depending on join type.
- `LEFT JOIN` results that are used in aggregations without checking for NULLs
  on the right-side columns.
- Columns used in `unique_key` that could contain NULLs.
- `DISTINCT` or `GROUP BY` used to mask an upstream fan-out (potential data
  quality symptom rather than a fix).
- Multiple rows per grain that are not handled explicitly.

### 7. JOIN Logic
- Join type (`INNER`, `LEFT`, `RIGHT`, `FULL OUTER`) is appropriate for the
  relationship.
- Join conditions reference columns from both sides; flag Cartesian-product risk.
- Many-to-many joins that are not explicitly handled (unintended fan-out).
- Self-joins and whether they are necessary.

### 8. Performance and Data Scanning
- `SELECT *` used anywhere — flag as `PROJECT CONVENTION`.
- Filters applied late (after joins on large tables) vs. early (in a CTE or
  subquery before the join).
- Functions applied to filter columns in the `WHERE` clause (e.g.
  `YEAR(event_date) = 2024`) that may limit the optimizer's ability to apply
  partition pruning or file skipping. Whether pruning is actually affected depends
  on whether the column is a partition key, Z-Ordered, or covered by Delta
  statistics — which cannot be confirmed from the SQL alone. Flag as a likely
  optimization concern and add to Validation Needed rather than asserting that
  pruning is prevented.
- Repeated scans of the same large table within one model (candidate for a CTE).
- Subqueries in `SELECT` lists that execute per-row.
- Only flag the absence of broadcast hints, `REPARTITION`, or `COALESCE` if
  there is specific evidence of a skew or shuffle problem — do not add these
  speculatively.

### 9. Databricks / Spark Considerations
- Spark SQL functions used correctly (e.g. `DATE_TRUNC`, `DATEDIFF`,
  `ARRAY_AGG`, `STRUCT`).
- Delta-specific features used where appropriate (`MERGE`, `OPTIMIZE`,
  `ZORDER`) — only flag absence if the use case clearly calls for them.
- Note if the model writes to a non-Delta format and Delta would be preferable
  per CLAUDE.md ("Store data in Delta tables for reliability and time-travel").
- Avoid claiming Databricks Runtime or Unity Catalog behaviour as definite
  without knowing the cluster configuration.

### 10. YAML Documentation and dbt Tests
- A `.yml` entry exists for the model with a `description` field.
- Every column has a `description`.
- Key columns (primary keys, foreign keys, grain columns) have at minimum:
  - `not_null` test
  - `unique` test (if it is the grain or a primary key)
- Foreign key columns have a `relationships` test or the absence is noted.
- `accepted_values` tests are present where a column has a known fixed set.
- Flag missing tests as `RECOMMENDATION` unless the column is a grain/key column,
  in which case flag as `POTENTIAL ISSUE`.

### 11. Maintainability (CLAUDE.md)
- SQL keywords are UPPERCASE.
- All tables and CTEs are aliased.
- Non-obvious logic has `--` comments.
- CTEs are used to break up complex logic rather than deeply nested subqueries.
- Column names are consistent with upstream model names (no silent renames
  without a comment explaining why).

---

## Output Format

Produce the report in this exact order. Omit a section only if it is entirely
not applicable — and say so explicitly with one line like:
`*Not applicable — model is not incremental.*`

---

### Overall Assessment

A 3–5 sentence plain-English summary: what the model does, its materialization,
whether a YAML file was found, and an overall health verdict
(e.g. production-ready / needs minor fixes / needs significant rework).

---

### Critical / High Issues

List every `CONFIRMED ISSUE` and `POTENTIAL ISSUE` with severity HIGH, in this
format for each:

```
**[CONFIRMED ISSUE | POTENTIAL ISSUE] — HIGH**
Location:       Line N / config block / schema.yml
Problem:        <one sentence>
Why it matters: <one sentence>
Recommendation: <one or two sentences>
```

If none, write: *No critical or high issues found.*

---

### dbt Design Issues

All findings from checks 2, 3, and 4 (ref/source usage, naming conventions,
materialization) that are MEDIUM or LOW severity, using the same format.

---

### SQL Issues

All findings from checks 1, 6, 7, and 11 (correctness, NULLs/duplicates, JOINs,
maintainability) that are MEDIUM or LOW severity.

---

### Incremental Model Review

All findings from check 5. If the model is not incremental, write:
*Not applicable — model is materialized as `<type>`.*

---

### Tests and Documentation

All findings from check 10. State clearly which columns have no tests and which
have no descriptions. If no YAML file was found, say so here and flag it as a
HIGH gap.

---

### Databricks Performance Considerations

All findings from checks 8 and 9. Be specific: name the column, line, or pattern.
Do not add speculative performance warnings without evidence.

---

### Top 5 Recommendations

The five most impactful changes the author should make, in priority order.
Each recommendation should be one to three sentences. Number them 1–5.

---

### Validation Needed

A bullet list of things that could not be confirmed from the files alone and
require the author to verify — e.g. dbt version behaviour, cluster config,
inherited project-level config, undeclared source tables, ambiguous incremental
strategy intent, partitioning suitability, or unclear business logic.

---

## Closing Reminder

After producing the report, do not take any further action. Do not offer to apply
fixes, create files, or run dbt commands unless the user explicitly asks.
