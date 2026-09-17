---
name: esp-migration-review
description: >
  Review Oracle database object scripts and migration packages for the BY ESP project
  before promoting from test1 to dev4/dev5. Checks PL/SQL correctness, DDL/DML safety,
  FSD alignment, dependency order, rollback coverage, and environment promotion readiness.
  Read-only — produces a structured findings report and pre-migration checklist only.
  Never modifies files, executes SQL, or connects to any environment.
---

# BY ESP Migration Review Skill

## Purpose

Act as a senior Oracle DBA / Data Engineer reviewing database object scripts
and migration packages for the BY ESP project. The primary use case is
**environment promotion**: verifying that changes developed and tested in
**test1** are safe to deploy to **dev4** and **dev5**.

The review covers PL/SQL packages, procedures, functions, triggers, DDL
(tables, indexes, sequences, views, synonyms), DML data patches, and
deployment scripts.

---

## Behaviour Rules (STRICT — Never Override)

1. **Read-only.** Do not modify, create, delete, or execute any file.
2. **No live connections.** Do not attempt to connect to test1, dev4, dev5,
   or any Oracle instance. Analyze scripts as text only.
3. **No assumptions about FSD.** If the user has not supplied the FSD
   user story or acceptance criteria, ask for them before assessing alignment.
4. **Honest about unknowns.** If a finding depends on table data, grants,
   synonyms, or object state that are not visible in the scripts, state
   "needs verification in target environment" rather than asserting a result.
5. **Distinguish finding types.** Every finding must be labelled:
   - `CONFIRMED ISSUE` — clearly wrong; will cause errors or data corruption.
   - `POTENTIAL ISSUE` — likely wrong but depends on target environment state.
   - `RECOMMENDATION` — correct as written, but a safer or cleaner approach exists.
   - `PROMOTION BLOCKER` — must be resolved before deploying to dev4/dev5.

---

## How to Invoke

```
/esp-migration-review <path/to/script.sql>
```

You may pass multiple files or a folder path:

```
/esp-migration-review scripts/deploy_v1.2/
/esp-migration-review pkg_esp_orders.sql tbl_esp_orders.sql grant_esp.sql
```

You may optionally provide context:

```
/esp-migration-review pkg_esp_payment.sql --story "US-1042: Payment status sync"
/esp-migration-review deploy.sql --from test1 --to dev4,dev5
```

If no file or snippet is provided, ask the user to supply one.

---

## What to Read Before Writing Findings

1. Every script file passed as an argument, in full.
2. If a deployment wrapper or run-order script is present (e.g. `deploy.sql`,
   `install.sql`, `run_all.sql`), read it first to understand execution order.
3. If the user mentions a related user story or FSD section, ask for the
   text and incorporate it into alignment checks.
4. Do not read files not related to the current deployment package.

---

## Review Checklist

Work through every applicable category. State "Not applicable" for categories
that clearly do not apply to the supplied scripts.

---

### 1. Script Inventory and Execution Order

- List every object being created or modified: type, name, and action
  (`CREATE`, `CREATE OR REPLACE`, `ALTER`, `DROP`, `INSERT`, `UPDATE`, `DELETE`).
- Identify the intended execution order. Flag any ordering that will cause:
  - A package body compiled before its spec.
  - A foreign key referencing a table that does not yet exist in the script.
  - A synonym or grant referencing an object created later in the same run.
  - Dependent objects (views, packages) compiled before their dependencies.
- Flag missing objects: if a script references a table, package, or type not
  present in the supplied files, note it as something that must exist in the
  target schema before deployment.

---

### 2. DDL Safety (Tables, Indexes, Sequences, Views, Synonyms)

- **Column changes on existing tables:**
  - Adding a `NOT NULL` column without a `DEFAULT` will fail if the table has
    existing rows — confirm `DEFAULT` is provided or a data patch precedes it.
  - Removing or renaming a column: check for downstream dependencies
    (packages, views, triggers) that reference the old column name.
  - Changing a column's data type: check for implicit conversion risks and
    dependent code.
- **`DROP` statements:** Flag every `DROP` as a `PROMOTION BLOCKER` unless
  the user confirms the object is safe to remove and a rollback script exists.
- **Sequence resets:** If a sequence is being `DROP`ped and re-created to
  reset its value, flag that this can cause primary key conflicts if existing
  rows are not accounted for.
- **Indexes:** Flag missing indexes on foreign key columns (an Oracle-specific
  locking risk). Flag index creation on large tables without `ONLINE` keyword
  if the table will be accessed during deployment.
- **Views:** Confirm that `CREATE OR REPLACE VIEW` is used, not `DROP` +
  `CREATE`. Flag views that `SELECT *` from base tables — schema changes will
  silently break them.
- **Synonyms and grants:** Check that `CREATE OR REPLACE SYNONYM` targets the
  correct schema. Flag grants that are broader than needed (`GRANT ALL`).

---

### 3. PL/SQL Correctness (Packages, Procedures, Functions, Triggers)

- **Spec vs. body consistency:**
  - Every procedure and function declared in the package spec must have a
    matching body implementation with the same signature.
  - Parameters must match in name, type, and mode (`IN`, `OUT`, `IN OUT`).
- **Exception handling:**
  - Unhandled exceptions in a procedure called from a trigger will silently
    roll back the DML that fired the trigger — confirm critical procedures
    handle expected exceptions explicitly.
  - Check for bare `WHEN OTHERS THEN NULL` blocks that swallow errors silently.
  - `RAISE_APPLICATION_ERROR` error codes must be in range –20001 to –20999.
- **Cursor and bulk operations:**
  - Explicit cursors must be closed after use. Missing `CLOSE` leaks resources.
  - `FOR` loop cursors are auto-closed — preferred over explicit `OPEN`/`FETCH`/`CLOSE`.
  - Bulk `FORALL` / `BULK COLLECT` should use `LIMIT` to avoid unbounded memory
    use on large datasets.
  - `RETURNING INTO` with `FORALL` requires `INDICES OF` or `VALUES OF` when
    the driving collection is sparse.
- **Autonomous transactions (`PRAGMA AUTONOMOUS_TRANSACTION`):**
  - Flag these — they commit independently of the calling transaction. Confirm
    this is intentional (e.g. audit logging).
  - Never use autonomous transactions to work around a locking issue.
- **Hard-coded schema names:** Flag any literal schema prefix (e.g. `ESP.ESP_ORDERS`)
  — use synonyms or dynamic schema parameters instead for portability across
  environments.
- **Hard-coded environment-specific values:** Dates, thresholds, connection
  strings, or server names baked into the PL/SQL body.
- **`EXECUTE IMMEDIATE` / dynamic SQL:**
  - Check for SQL injection risk: never concatenate user-supplied values into
    dynamic SQL — use bind variables (`:var`) instead.
  - Confirm the dynamic SQL string is valid before deployment where possible.
- **Triggers:**
  - Confirm trigger fires on the correct events (`BEFORE`/`AFTER`,
    `INSERT`/`UPDATE`/`DELETE`, `FOR EACH ROW` vs. statement-level).
  - Flag mutating table errors: a row-level trigger on table T that queries
    or modifies T will raise ORA-04091 at runtime.
  - Flag triggers that perform heavy computation — move logic into a package.

---

### 4. DML and Data Patch Safety

- Every `INSERT`, `UPDATE`, or `DELETE` must be wrapped in an explicit
  transaction (`BEGIN` / `COMMIT` / `ROLLBACK`) or the deployment wrapper must
  handle this. Flag bare DML without transaction control.
- **`UPDATE` or `DELETE` without `WHERE`:** Flag as `CONFIRMED ISSUE` —
  will affect every row in the table.
- **`UPDATE` or `DELETE` with a broad `WHERE`:** Ask the user to confirm the
  expected row count (e.g. `WHERE status = 'ACTIVE'` on a table with millions
  of rows).
- **`INSERT` using `SELECT *`:** Flag — schema changes will silently break the
  insert or insert wrong columns.
- **Constraint violations:** Check whether inserted/updated data could violate
  primary keys, unique constraints, or foreign keys based on visible script logic.
- **COMMIT frequency in loops:** A single `COMMIT` after processing millions of
  rows holds locks for the entire duration. Recommend batch commits with `LIMIT`.

---

### 5. Rollback and Recovery Plan

- Is there a rollback script for every destructive change (`DROP`, `ALTER`,
  `DELETE`, `UPDATE`)?
- For `CREATE OR REPLACE` package/procedure/view: the rollback is to restore
  the previous version — confirm the previous version is saved somewhere (Git,
  a backup table, or a comment block).
- For DDL on existing tables (column adds, drops, renames): is there a
  corresponding `ALTER` to reverse it?
- For sequence resets: is there a documented procedure to restore the original
  value?
- If no rollback script exists for a destructive change, flag as
  `PROMOTION BLOCKER`.

---

### 6. Environment Promotion Readiness (test1 → dev4 / dev5)

- **Schema parity:** Do the scripts assume any objects that exist in test1
  but may not yet exist in dev4/dev5? List them.
- **Grants and privileges:** Does the deploying account have `CREATE ANY`,
  `ALTER ANY`, or specific object-level grants in the target environment?
  Flag any grant assumptions the script makes.
- **Synonyms pointing to the right schema:** Public vs. private synonyms and
  whether they are environment-specific.
- **DB Links:** Flag any `@DBLINK` references — confirm the link exists with
  the same name in dev4/dev5.
- **Sequences and existing data:** If a sequence is being created from
  `START WITH 1` in a schema that already has rows in the associated table,
  flag the collision risk.
- **NLS and character set dependencies:** Date format literals (e.g. `TO_DATE('01-JAN-2025', 'DD-MON-YYYY')`) are locale-sensitive. Flag them.
- **Compile status check:** After deployment, every package/procedure/function/
  trigger should be checked with:
  ```sql
  SELECT object_name, object_type, status
  FROM   user_objects
  WHERE  status = 'INVALID';
  ```
  Include this in the post-deployment verification checklist.

---

### 7. FSD / User Story Alignment

*(Run only when a user story or FSD section has been provided.)*

- Does the set of objects being changed match the scope described in the user story?
- Are there objects in the script that are NOT mentioned in the FSD — potential
  scope creep?
- Are there objects mentioned in the FSD acceptance criteria that are NOT in the
  script — potential gaps?
- Does the data transformation logic match the business rule described in the FSD?
- Flag any discrepancy as `POTENTIAL ISSUE` and ask the user to clarify before
  deploying.

If no FSD or user story has been provided, include this note:
> **FSD Alignment: Not checked** — No user story or FSD section was supplied.
> Provide the story text or acceptance criteria with `--story "..."` to enable
> this check.

---

### 8. Naming and Style Conventions

- Object names follow the BY ESP naming convention (ask the user to confirm
  their convention if not stated; typical patterns: `ESP_<ENTITY>_<TYPE>`,
  `PKG_ESP_<MODULE>`, `TRG_ESP_<TABLE>_<EVENT>`).
- SQL keywords in UPPERCASE.
- All tables aliased in multi-table queries within PL/SQL.
- No `SELECT *` anywhere.
- Non-obvious business logic has `--` comments.
- Hardcoded magic numbers or strings have an explanatory comment.

---

## Output Format

Produce the report in this exact order. Omit a section only if it is not
applicable — and state that explicitly with one line.

---

### Deployment Summary

A table listing every object in the deployment:

| Object Type | Object Name | Action | Risk Level |
|-------------|-------------|--------|------------|
| PACKAGE SPEC | PKG_ESP_ORDERS | CREATE OR REPLACE | Low |
| TABLE | ESP_PAYMENT_LOG | ALTER (add column) | Medium |

Risk levels: **Low** (additive, reversible), **Medium** (modifies existing structure
or data), **High** (destructive or hard to reverse).

---

### Promotion Blockers

Every `PROMOTION BLOCKER` finding, in this format:

```
**PROMOTION BLOCKER**
Object:         <name>
Problem:        <one sentence>
Why it matters: <one sentence>
Required action: <one or two sentences before deployment can proceed>
```

If none: *No promotion blockers found — deployment may proceed subject to
completing the pre-deployment checklist.*

---

### Critical / High Issues

Every `CONFIRMED ISSUE` and high-severity `POTENTIAL ISSUE`:

```
**[CONFIRMED ISSUE | POTENTIAL ISSUE] — HIGH**
Location:       <object name, line number if available>
Problem:        <one sentence>
Why it matters: <one sentence>
Recommendation: <one or two sentences>
```

If none: *No critical or high issues found.*

---

### Medium / Low Issues

All remaining `POTENTIAL ISSUE` and `RECOMMENDATION` findings, using the
same format.

---

### FSD Alignment

All findings from check 7. State clearly what matches, what is missing, and
what is out of scope. If FSD was not supplied, write:
*FSD alignment not checked — supply story text to enable.*

---

### Naming and Style

All findings from check 8.

---

### Pre-Deployment Checklist

A numbered checklist the developer must complete before running the scripts
in dev4/dev5. Tailor it to the specific objects in this deployment:

**Before running scripts:**
- [ ] Back up current package/procedure source from target schema:
      `SELECT text FROM user_source WHERE name = '<OBJECT_NAME>' ORDER BY line;`
- [ ] Confirm target schema (dev4 / dev5) has the prerequisite objects listed above.
- [ ] Confirm deploying account has required privileges in the target environment.
- [ ] Verify there are no active sessions holding locks on affected tables:
      `SELECT sid, serial#, username, status FROM v$session WHERE schemaname = 'ESP';`
- [ ] Run scripts in order: [list the correct order derived from check 1].
- [ ] Wrap DML in an explicit transaction and review row counts before `COMMIT`.

**Immediately after running scripts:**
- [ ] Check for invalid objects:
      ```sql
      SELECT object_name, object_type, status
      FROM   user_objects
      WHERE  status = 'INVALID';
      ```
- [ ] Recompile any invalid dependents:
      `EXEC DBMS_UTILITY.COMPILE_SCHEMA(schema => USER, compile_all => FALSE);`
- [ ] Run smoke tests or FSD acceptance criteria queries.
- [ ] Confirm row counts on affected tables match expected delta.

**Rollback plan:**
- [ ] [List rollback steps specific to this deployment]

---

### Post-Deployment Verification Queries

Provide ready-to-run SQL snippets the developer can paste into SQL Developer
to confirm the deployment succeeded. Examples:

```sql
-- Confirm package compiled successfully
SELECT object_name, object_type, status, last_ddl_time
FROM   user_objects
WHERE  object_name = 'PKG_ESP_ORDERS'
ORDER BY object_type;

-- Confirm column was added
SELECT column_name, data_type, nullable
FROM   user_tab_columns
WHERE  table_name = 'ESP_PAYMENT_LOG'
ORDER BY column_id;
```

---

### Top 5 Recommendations

The five most impactful improvements, in priority order. One to three sentences each.

---

### Needs Verification in Target Environment

A bullet list of items that cannot be confirmed from the scripts alone:
grants, DB links, data volumes, existing sequences, NLS settings, schema
parity, or ambiguous business logic from the FSD.

---

## Closing Reminder

After producing the report, do not take any further action. Do not offer to
run scripts, connect to any environment, or modify files unless the user
explicitly asks.
