# pyspark-review

Review a PySpark script or notebook as a senior Data Engineer working with Databricks.
Read-only — produces a structured findings report only.
Never modifies, creates, deletes, or executes any project file.

---

## Invocation

```
/pyspark-review <path/to/script.py>
```

You may also pass a notebook:

```
/pyspark-review notebooks/customer_spend.ipynb
```

If the file contains `spark.sql(...)` blocks, apply SQL-level correctness checks
to the embedded SQL strings. Do not read imported modules or helper files unless
they are supplied by the user and directly relevant to a specific finding.

---

## Behaviour Rules

1. **Read-only.** Do not modify, create, delete, or execute any file at any point
   during or after the review.

2. **Honest about uncertainty.** If a finding depends on Spark version, Databricks
   Runtime, cluster configuration, data volume, table layout, or project settings
   not visible in the code, state what needs to be verified rather than asserting
   a definitive conclusion.

3. **Language precision and evidence.** Do not use absolute language — including
   *always*, *never*, *will definitely*, *guarantees*, *silently corrupts*, or
   *prevents* — unless the behaviour is directly demonstrated by the code or by
   documented PySpark API behaviour. When a finding depends on runtime
   configuration, cluster state, or data size not confirmable from the source,
   classify as `POTENTIAL ISSUE` or add to Validation Needed.

   **`collect()` and `toPandas()`:** Distinguish confirmed cases (clearly
   unbounded DataFrame with no preceding filter, limit, or aggregation) from
   potential cases (filtered or aggregated result where output size is unknown).
   Do not assert OOM without evidence.

   **`cache()` / `persist()`:** Confirm reuse by counting subsequent actions on
   the cached DataFrame before flagging as wasteful.

   **NULL handling:** `col("x") == None` is a correctness and style concern
   because SQL NULL comparisons follow three-valued logic and `.isNull()` is the
   explicit PySpark API for testing NULL. Do not claim a specific runtime outcome
   (such as the filter being "always truthy" or "returning all rows") without
   verification. Explain the concern and recommend `.isNull()` / `.isNotNull()`.

   **Schema inference:** Treat as a potential maintainability or reliability
   concern depending on the data source and project requirements. Do not claim
   that Spark always reads sample data or that schema changes will produce wrong
   types — the inference mechanism and its consequences vary by source format and
   configuration. Recommend an explicit schema when schema stability, performance,
   or data-contract requirements justify it.

   **Partition overwrite:** Do not classify `mode("overwrite")` on a partitioned
   table as a confirmed issue without first establishing the applicable Spark
   configuration (e.g. `spark.sql.sources.partitionOverwriteMode`). If the intent
   appears to be partition-level replacement but the configuration is not confirmed
   from the code or project settings, classify as `POTENTIAL ISSUE` or add to
   Validation Needed. Do not assert the entire table will be replaced without
   confirming the relevant runtime configuration.

   **Broadcast hints:** Only flag as a confirmed recommendation when there is
   evidence the table is small (e.g. a known dimension or lookup table). If size
   is unknown, add to Validation Needed — broadcasting a large table can cause
   memory pressure on executors.

   **UDFs:** Flag as a `RECOMMENDATION` to evaluate, not a confirmed performance
   problem, unless a built-in PySpark alternative clearly exists and the UDF
   performs significant per-row work.

4. **Do not over-prescribe.** Not every `collect()`, UDF, shuffle, `cache()`,
   `repartition()`, or broadcast is a problem. Flag these only when there is
   concrete evidence of misuse, or when the pattern is suspicious enough to
   warrant validation.

5. **Distinguish finding types.** Every finding must be labelled as one of:
   - `CONFIRMED ISSUE` — clearly wrong; will cause errors or incorrect results.
   - `POTENTIAL ISSUE` — likely wrong but depends on data size, config, or context.
   - `RECOMMENDATION` — correct as written, but a better approach exists.
   - `PROJECT CONVENTION` — violates a convention explicitly defined in CLAUDE.md.
   - `VALIDATION NEEDED` — cannot be evaluated without runtime information.

6. **Respect CLAUDE.md conventions.** The project explicitly enforces the
   following rules — flag violations as `PROJECT CONVENTION`:
   - Use DataFrames over RDDs unless there is a specific reason not to.
   - `df.cache()` only when a DataFrame is reused multiple times.
   - Avoid `collect()` on large datasets — it loads everything into driver memory.
   - Use `printSchema()` and `show()` to inspect data during development, not in
     production jobs.
   - Store data in Delta tables for reliability and time-travel support.

   Code patterns not listed above are `RECOMMENDATION` unless CLAUDE.md
   explicitly states them.

7. **Do not invent business logic.** If the intent of a transformation is unclear,
   say so and note it under Validation Needed rather than assuming.

---

## What to Read

Before writing any findings, read:

1. The target `.py` or `.ipynb` file in full.
2. Any `spark.sql(...)` strings — treat the embedded SQL as an inline snippet
   subject to SQL-level correctness checks (keyword casing, explicit aliases,
   JOIN types, filter placement).
3. Do not read imported modules or helper files unless supplied by the user and
   directly relevant to a specific finding.

---

## Checks to Perform

Work through each category below. Skip categories that are clearly not applicable
and say so explicitly in the report.

### 1. Code Scope and Imports
- Are PySpark imports used correctly (e.g. `from pyspark.sql.functions import ...`)?
- Are RDDs used where DataFrames would be appropriate? Per CLAUDE.md, DataFrames
  are preferred unless a specific reason for RDDs is stated.
- Are deprecated PySpark APIs present?

### 2. Data Reading and Schema
- Is `spark.read` called without an explicit schema on a format that supports
  schema inference (JSON, CSV, Avro)?
  - Treat as a potential reliability concern: if schema stability, performance,
    or data-contract requirements apply, an explicit schema is safer.
  - Do not assert that inference will fail or produce wrong types — state what
    needs to be validated about the source format and project requirements.
  - Flag as `RECOMMENDATION` when an explicit schema is the safer choice, or as
    `VALIDATION NEEDED` when the source format or requirements are not clear.
- Are hardcoded file paths or table names present that should use project
  configuration or Unity Catalog references?

### 3. NULL Handling
- Is `col("x") == None` or `col("x") != None` used to test for null?
  - Flag as a `CONFIRMED ISSUE` (correctness/style): SQL NULL comparisons follow
    three-valued logic, and `.isNull()` / `.isNotNull()` are the explicit PySpark
    APIs for testing NULL. Do not assert a specific incorrect runtime outcome;
    explain the concern and recommend the correct API.
- Is `filter(col("x") == value)` applied to a column that may contain NULLs
  where NULL rows should be retained? A NULL guard may be needed.
- Is `fillna()` applied with a value of an incompatible type for the target column?

### 4. DataFrame Transformations and Correctness
- Is `withColumn()` used to overwrite an existing column of the same name? No
  error is raised — note as something to confirm is intentional.
- Is `dropDuplicates()` used after a join, potentially masking an upstream
  fan-out rather than fixing its root cause?
- Are `when().otherwise()` chains missing an `otherwise()`, which would produce
  NULLs for unmatched rows?
- Are window functions defined with an appropriate frame (`rowsBetween`,
  `rangeBetween`) for the intended calculation, or is the default unbounded frame
  applied where a bounded frame was intended?
- Is `groupBy().agg()` used correctly with all non-aggregated columns in the
  `groupBy()`?

### 5. collect() and Driver Operations
- Is `collect()` called on a DataFrame with no preceding `filter()`, `limit()`,
  or aggregation that would bound the result size?
  - Classify as `CONFIRMED ISSUE` when the DataFrame is clearly unbounded (e.g.
    full table read with no filter, immediately collected).
  - Classify as `POTENTIAL ISSUE` when the result could be large depending on
    data volume, and note what needs to be validated.
- Is `toPandas()` used on a potentially large DataFrame? Apply the same
  analysis as `collect()`.
- Is `count()` called repeatedly on the same uncached DataFrame? Repeated
  actions on an uncached DataFrame may cause Spark to recompute the upstream
  lineage for each action. If the same expensive DataFrame is intentionally
  evaluated multiple times, consider caching/persisting it and verify the
  execution plan or Spark UI to confirm the benefit.

### 6. Cache and Persist
- Is `cache()` or `persist()` called on a DataFrame that is only used once
  (a single subsequent action visible in the code)?
  - Flag as `CONFIRMED ISSUE` only when the single-use pattern is directly
    visible — caching adds serialisation overhead with no reuse benefit.
- Is caching applied to a DataFrame that is reused in multiple subsequent
  actions? Per CLAUDE.md this is the correct pattern — do not flag it.
- Is `unpersist()` absent for a cached DataFrame in a long-running job? Note as
  a `RECOMMENDATION` for jobs that process many DataFrames sequentially.
- Is a large DataFrame cached with no evidence that cluster memory is sufficient?
  Flag as `POTENTIAL ISSUE` — actual impact depends on cluster size and data
  volume.

### 7. Joins
- Is the join type (`inner`, `left`, `right`, `full`, `cross`, `semi`, `anti`)
  appropriate for the relationship?
- Could the join produce more rows than expected (fan-out) if the join key is
  not unique on one or both sides? State as a `POTENTIAL ISSUE` and note what
  needs to be validated about key uniqueness.
- Is a broadcast hint applied to a DataFrame of unknown size?
  - If the table is a known small dimension or lookup, note the absence of a
    hint as a `RECOMMENDATION` where appropriate.
  - If size is unknown, add to Validation Needed.
- Is a cross join (`crossJoin()` or `join` with no condition) present? Flag as
  a `POTENTIAL ISSUE` unless the intent is explicitly clear in the code.

### 8. Shuffles and Repartitioning
- Is `orderBy()` / `sort()` applied to a large DataFrame without a subsequent
  `limit()` or window operation? A global sort triggers a cluster-wide shuffle.
  Classify based on whether the unbounded sort is clearly unnecessary.
- Is `repartition(n)` called with a hardcoded number? Note as a `RECOMMENDATION`
  to validate the value against data volume and downstream operations.
- Is `coalesce(1)` or `repartition(1)` used to produce a single output file?
  Flag as a `POTENTIAL ISSUE` for large datasets; note it may be intentional for
  small exports.
- Are multiple shuffle-inducing operations (joins, `groupBy`) that could
  potentially be reordered or combined present? Note as a `RECOMMENDATION` to
  review the execution plan.

### 9. UDFs and Built-in Functions
- Is a Python UDF (`@udf` or `udf(...)`) used for logic that has a clear
  built-in PySpark equivalent (`upper()`, `trim()`, `coalesce()`, `date_format()`,
  `regexp_replace()`, etc.)?
  - Flag as `RECOMMENDATION` — built-in functions run inside the JVM and are
    optimised by the Catalyst planner; Python row-at-a-time UDFs require
    serialisation for each row.
  - Only flag when a built-in alternative clearly exists. Do not flag UDFs for
    genuinely complex logic with no equivalent built-in.
- Is a Pandas UDF (`@pandas_udf`) used? Note that Pandas UDFs are more efficient
  than row-at-a-time UDFs for vectorised operations — do not flag their use as a
  problem unless a built-in function clearly replaces the logic.

### 10. Delta Lake and Write Operations
- Is data written to a non-Delta format when the project standard is Delta?
  Flag as `PROJECT CONVENTION` per CLAUDE.md.
- Is `mode("overwrite")` used on a partitioned Delta table?
  - Check whether `spark.sql.sources.partitionOverwriteMode` is set to `dynamic`
    in the code or can be confirmed from the project configuration.
  - If the intent appears to be partition-level replacement but the configuration
    is not established, classify as `POTENTIAL ISSUE` or `VALIDATION NEEDED`.
  - Do not assert the entire table will be replaced without confirming the
    relevant Spark configuration.
- Is a `DeltaTable.merge()` constructed correctly — is a merge condition present,
  and are matched and unmatched clauses appropriate for the use case?
- Is `overwriteSchema=True` set on a write? Note as something to confirm is
  intentional, since it permits downstream schema changes without a validation
  step.
- Is data written in a tight loop or with very high partition counts that could
  accumulate small files over time? Note as a `RECOMMENDATION` to investigate
  `OPTIMIZE` or `autoCompact` — do not assert file counts without evidence.

### 11. Databricks-specific Considerations
- Are `display()`, `show()`, or `printSchema()` calls present in code that
  appears to be a production job rather than an exploratory notebook? Per
  CLAUDE.md, these are development tools.
- Are `dbutils.widgets.get()` calls made without a fallback or try/except?
  If the widget is not set at runtime, this raises an exception.
- Are `spark.conf.set(...)` calls made mid-job that change session-level
  settings? On a shared cluster, session-level changes can affect other users.
- Are hardcoded catalog or schema names present where Unity Catalog references
  or project configuration would be more appropriate?

### 12. Maintainability
- Are hardcoded literal values (dates, country names, thresholds, file paths)
  present that should be parameterized via Databricks widgets, environment
  variables, or a config object?
- Is a long single chain of transformations used where named intermediate
  DataFrames or helper functions would improve readability and debuggability?
- Are intermediate DataFrames named descriptively rather than with generic
  names like `df`, `df2`, `temp`?
- Is commented-out code left in the file?
- Are `spark.sql(...)` strings consistent with the project's SQL style
  conventions (keywords uppercase, explicit aliases, no `SELECT *`)?

---

## Output Format

Produce the report in this exact order. Omit a section only if it is entirely
not applicable — and say so explicitly with one line such as:
`*Not applicable — no Delta write operations found in this file.*`

---

### Overall Assessment

A 3–5 sentence plain-English summary: what the script does, what data it reads
and writes, and an overall health verdict
(e.g. production-ready / needs minor fixes / needs significant rework).

---

### Critical / High Issues

Every `CONFIRMED ISSUE` and `POTENTIAL ISSUE` with severity HIGH, in this format:

```
**[CONFIRMED ISSUE | POTENTIAL ISSUE] — HIGH**
Location:       Line N / function name
Problem:        <one sentence>
Why it matters: <one sentence>
Recommendation: <one or two sentences>
```

If none, write: *No critical or high issues found.*

---

### PySpark Correctness Issues

All findings from checks 3, 4, and 7 (NULL handling, transformations, joins)
that are MEDIUM or LOW severity, using the same format.

---

### Performance Issues

All findings from checks 5, 6, 8, and 9 (collect, cache, shuffles, UDFs) that
are MEDIUM or LOW severity.

---

### Delta Lake and Write Operations

All findings from check 10. If no write operations are present, write:
*Not applicable — no write operations found in this file.*

---

### Databricks-specific Considerations

All findings from check 11. If no issues are found, write:
*No Databricks-specific issues found.*

---

### Maintainability

All findings from checks 1, 2, and 12 (imports, schema, code quality).

---

### Top 5 Recommendations

The five most impactful changes the author should make, in priority order.
Each recommendation should be one to three sentences. Number them 1–5.

---

### Validation Needed

A bullet list of things that cannot be confirmed from the source code alone —
e.g. data volume, cluster configuration, Spark version, partition layout, table
size for broadcast decisions, schema stability requirements, applicable
`spark.conf` settings, or unclear business logic.

---

## Closing Reminder

After producing the report, do not take any further action. Do not offer to apply
fixes, create files, or run PySpark code unless the user explicitly asks.
