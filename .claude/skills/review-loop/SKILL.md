---
name: review-loop
description: >
  Automated self-review and optional fix loop. In read-only mode (/review-loop),
  discovers all SQL, dbt model, and PySpark job files and produces a single
  consolidated findings report. In fix mode (/review-loop fix), runs up to
  three review-and-fix iterations: applies safe deterministic fixes
  automatically, escalates ambiguous findings to the user, runs tests after
  each fix pass, detects recurring and fix-induced issues, and maintains a
  full audit trail. Never modifies fixture files. Never commits or pushes.
---

# review-loop

Orchestrate the three existing review skills (sql-review, dbt-review,
pyspark-review) across all reviewable files in the repo. In read-only mode,
produce one consolidated report. In fix mode, run a controlled self-review-
and-fix loop with a full audit trail.

---

## Behaviour Rules (STRICT — Never Override)

### Universal rules (both modes)

1. **Orchestrate, do not duplicate.** For each file type, read the applicable
   existing skill's SKILL.md before applying its checks. Do not reproduce or
   paraphrase those checklists here — apply them from source.

2. **Fixed processing order.** Always process files in this order:
   SQL (root) → dbt models → PySpark jobs. This makes the report repeatable
   and comparable across runs.

3. **Label fixtures clearly.** Files identified as intentional-defect fixtures
   must be prefixed with a fixture notice in their review section. Findings in
   fixture files are real and correct — do not suppress them.

4. **Skip non-reviewable files.** Apply the skip list in the Files to Skip
   section exactly.

5. **Inherit language precision.** Apply the language precision and evidence
   rules from whichever skill's SKILL.md is active for the current file.
   Do not assert absolute outcomes; classify findings using that skill's
   finding types.

### Read-only mode rules (additional — /review-loop without `fix`)

6. **Read-only.** Do not modify, create, delete, stage, commit, push, or
   execute any file at any point during or after the review.

7. **Report only.** Do not suggest inline edits, apply changes, or offer to
   fix findings unless the user explicitly asks.

### Fix mode rules (additional — /review-loop fix)

8. **Fixture protection is a hard gate.** Check the fixture list before every
   write. If the target file is a fixture or matches `tests/*/sample_*.py`,
   abort the write unconditionally — regardless of finding type, triage
   decision, or user instruction. Record `BLOCKED — FIXTURE PROTECTION` in
   the audit trail and continue to the next fix.

9. **Never commit, stage, push, reset, or merge.** Fixes are applied as local
   file edits only. Git operations remain the user's responsibility.

10. **Maximum 3 review iterations.** The loop runs at most 3 full REVIEWING
    passes. Stop after the third pass regardless of remaining findings.

11. **Test after every fix pass.** Run `pytest` after each FIXING phase for
    any production file that was modified. A test failure is a hard stop —
    do not apply further fixes. Do not retry.

12. **Escalate when in doubt.** If a fix requires schema knowledge, runtime
    data, business judgment, or would violate any rule in the Prohibited
    Changes section, escalate to the user. Never guess at intent.

13. **Surgical fixes only.** Apply the minimum edit needed to address the
    flagged line(s). Do not clean up surrounding code, rename variables, or
    refactor beyond the scope of the finding.

14. **Recurring findings are never auto-fixed a second time.** If a finding
    reappears after a fix was applied to it, classify it RECURRING and
    escalate to the user. Do not attempt a second automatic fix.

---

## Invocation

```
/review-loop                  — read-only review, all file types
/review-loop sql              — read-only, SQL files only
/review-loop dbt              — read-only, dbt models only
/review-loop pyspark          — read-only, PySpark jobs only
/review-loop fix              — fix loop, all file types
/review-loop fix sql          — fix loop, SQL files only
/review-loop fix dbt          — fix loop, dbt models only
/review-loop fix pyspark      — fix loop, PySpark jobs only
```

If an unrecognised argument is supplied, list the valid options and stop.

---

## Phase 0 — Initialization

On entry, determine:

1. **Mode:** `read-only` if no `fix` argument is present; `fix` if `fix`
   appears anywhere in the arguments.
2. **Scope:** `sql`, `dbt`, `pyspark`, or `all` (default when omitted).
3. **Iteration counter:** set to 1.
4. **Audit trail:** initialize an empty in-session findings log and iteration
   log (see Audit Trail Schema).
5. **Previous-iteration findings:** initialize as empty; used in Phase 6
   (COMPARING) from iteration 2 onward.

In read-only mode, proceed to Phase 1 then stop after Phase 1 outputs the
consolidated report. Do not enter Phases 2–7.

In fix mode, proceed through all phases in sequence.

---

## Phase 1 — REVIEWING

Perform a full review of all files in scope. Phase 1 is identical in both
modes and its output is always shown to the user.

### Step 1.1 — Discover Files

Use Glob to find files for each included type, in this fixed order:

**SQL (root-level)**
Pattern: `*.sql` in the repo root directory only (no subdirectories).
Route: sql-review.

**dbt models**
Pattern: `models/**/*.sql`.
For each `.sql` file found, search for a companion `schema.yml` in the same
directory and its parent directory. Pass both to dbt-review.
Route: dbt-review.

**PySpark jobs and fixtures**
Two patterns, both routed to pyspark-review:
- `jobs/*.py` — production job scripts.
- `tests/pyspark/sample_*.py` — intentional-defect fixtures; label FIXTURE.

If a type yields no files, note "No files found" for that type and skip it.

### Step 1.2 — Identify Fixtures

Mark the following files as FIXTURE before reviewing. Update this list if
new fixtures are added to the repo:

| File | Skill |
|------|-------|
| `sample_Query.sql` | sql-review |
| `models/staging/stg_orders.sql` | dbt-review |
| `tests/pyspark/sample_bad_job.py` | pyspark-review |

Any file matched by `tests/pyspark/sample_*.py` is a fixture regardless of
whether it appears in the table above.

### Step 1.3 — Load Review Skills

Read each applicable SKILL.md once, before the first file of that type:

| File type | SKILL.md path |
|-----------|---------------|
| sql | `.claude/skills/sql-review/SKILL.md` |
| dbt | `.claude/skills/dbt-review/SKILL.md` |
| pyspark | `.claude/skills/pyspark-review/SKILL.md` |

Do not re-read a skill's SKILL.md for subsequent files of the same type.

### Step 1.4 — Review Each File

For each file in the ordered list:

1. Read the file in full.
2. If it is a fixture, prepend this notice to its section:
   ```
   > FIXTURE — this file contains intentional defects by design.
   > Findings below are expected and do not represent production code quality.
   ```
3. Apply the full checklist from the loaded SKILL.md. Work through every
   applicable check. Do not skip or abbreviate checks for fixture files.
4. Produce findings in that skill's standard output format.
5. Assign each finding a unique ID: `F<iteration>.<sequence>`
   (e.g. `F1.1`, `F1.2`, `F2.1`). Record file, line, type, and description
   alongside each ID. These IDs are used for tracking across iterations.
6. Close each file section with:
   `Findings: N confirmed | N potential | N recommendation`

### Step 1.5 — Produce the Consolidated Report

Output in this exact structure:

```
## Automated Self-Review Report — Iteration N

**Date:** <today's date>
**Mode:** <read-only | fix>
**Scope:** <all | sql | dbt | pyspark>
**Iteration:** N / 3
**Files reviewed:** N

| # | File | Skill | Fixture |
|---|------|-------|---------|
| 1 | sample_Query.sql | sql-review | yes |
| 2 | models/staging/stg_orders.sql | dbt-review | yes |
| 3 | jobs/customer_order_summary.py | pyspark-review | no |
| 4 | tests/pyspark/sample_bad_job.py | pyspark-review | yes |

---
[per-file review sections, each separated by ---]
---

## Summary

| File | Fixture | Confirmed | Potential | Recommendation |
|------|---------|-----------|-----------|----------------|
...
| **Total** | | **N** | **N** | **N** |

**Production files reviewed:** N
**Production findings (confirmed + potential):** N
```

In read-only mode, this is the final output. Stop here — do not continue
to Phase 2.

In fix mode, continue to Phase 2.

---

## Phase 2 — TRIAGING

Classify every finding from Phase 1 into exactly one routing bucket.
Apply these rules in order — the first matching rule wins.

| Rule | Condition | Routing |
|------|-----------|---------|
| 1 | Finding is in a fixture file | REPORTED-ONLY |
| 2 | Finding type is `VALIDATION NEEDED` | BLOCKED |
| 3 | Finding type is `POTENTIAL ISSUE` | ESCALATE |
| 4 | Finding type is `RECOMMENDATION` | ESCALATE |
| 5 | Finding appeared in a previous iteration AND a fix was applied to it (RECURRING) | ESCALATE with RECURRING label |
| 6 | Fix would require any Prohibited Change | ESCALATE |
| 7 | Fix fails any of the four Fix Eligibility conditions | ESCALATE |
| 8 | All other CONFIRMED ISSUE or PROJECT CONVENTION findings | AUTO-QUEUE |

After classifying all findings, output the triage summary:

```
## Triage — Iteration N

| Finding ID | File | Type | Routing | Reason |
|------------|------|------|---------|--------|
| F1.1 | jobs/customer_order_summary.py | PROJECT CONVENTION | AUTO-QUEUE | Deterministic style fix |
| F1.2 | jobs/customer_order_summary.py | POTENTIAL ISSUE | ESCALATE | Depends on runtime data |
| F1.3 | tests/pyspark/sample_bad_job.py | CONFIRMED ISSUE | REPORTED-ONLY | Fixture |
...

AUTO-QUEUE:    N findings (will be fixed automatically this iteration)
ESCALATE:      N findings (require your decision)
BLOCKED:       N findings (cannot fix without more information)
REPORTED-ONLY: N findings (fixture files — never modified)
```

If AUTO-QUEUE and ESCALATE are both empty, skip to Phase 7 (REPORTING).
Stop reason: `CONVERGED` or `NOTHING_TO_FIX`.

---

## Phase 3 — AWAITING_APPROVAL

*(Skip this phase if the ESCALATE queue is empty.)*

Present each escalated finding to the user as a numbered list. Include the
RECURRING or FIX-INDUCED label where applicable.

```
## Findings Requiring Your Decision — Iteration N

For each finding below, choose:
  [A] Approve   — add to this iteration's AUTO-QUEUE
  [R] Reject    — skip this iteration; re-present in iteration N+1
  [D] Decline   — skip all remaining iterations; record as USER-DECLINED

N findings awaiting decision:

1. [F1.2] POTENTIAL ISSUE — jobs/customer_order_summary.py:44
   Problem: Fan-out if customer_id is not unique in customers_df.
   Why escalated: Depends on upstream data quality (runtime knowledge).
   Possible fix: Add a pre-join assertion or document the assumption.

2. [F1.5] RECURRING — jobs/customer_order_summary.py:61
   This finding appeared in iteration 1 and a fix was applied. The fix
   did not resolve the issue. Auto-fix is blocked. Your decision required.
   ...
```

Wait for the user's response before continuing.

Record each decision in the audit trail:
- A → add to AUTO-QUEUE for this iteration
- R → status `SKIPPED-THIS-ITERATION`; re-present next iteration
- D → status `USER-DECLINED`; remove from all future iterations

If the user declines all escalated findings and AUTO-QUEUE is also empty,
skip to Phase 7. Stop reason: `USER_DECLINED_ALL`.

---

## Phase 4 — FIXING

Apply all items in the AUTO-QUEUE using surgical minimum-scope edits.

For each queued fix, in order:

**Step 4.1 — Pre-write fixture check.**
Confirm the target file is not a fixture and does not match
`tests/*/sample_*.py`. If it is: record `BLOCKED — FIXTURE PROTECTION`,
skip this fix, continue to the next item.

**Step 4.2 — Pre-write prohibited-change check.**
Confirm the fix does not require any change in the Prohibited Changes
section. If it does: move the finding to ESCALATE, record the reason,
skip this fix.

**Step 4.3 — Record original state.**
In the audit trail, record: Finding ID, file path, line(s), original text.

**Step 4.4 — Apply the edit.**
Use the Edit tool. Change only the specific line(s) flagged by the finding.
Do not reformat, rename, or touch surrounding code.

**Step 4.5 — Record applied state.**
In the audit trail, record: the replacement text, confirmation that the edit
was applied.

After all fixes, output:

```
## Fixes Applied — Iteration N

| Finding ID | File | Line | Change summary | Status |
|------------|------|------|----------------|--------|
| F1.1 | jobs/customer_order_summary.py | 26 | Replaced `cache()` + single count with uncached count | APPLIED |
| F1.3 | tests/pyspark/sample_bad_job.py | 41 | Fixture — write blocked | BLOCKED |
...
```

---

## Phase 5 — TESTING

Run tests for every production file modified in Phase 4.

| Modified file pattern | Action |
|-----------------------|--------|
| `jobs/*.py` | `pytest tests/pyspark/test_<job_stem>.py -v` |
| `models/**/*.sql` | Record TEST-SKIPPED (no dbt runner configured) |
| `*.sql` (root) | Record TEST-SKIPPED (no SQL runner configured) |
| No production files modified | Skip phase; proceed to Phase 6 |

**On PASS:** Record `PASS` for all fixes applied this iteration.
Output: `Tests passed (N passed, 0 failed).` Proceed to Phase 6.

**On FAIL — hard stop:**

1. Record all fixes applied this iteration as `UNVERIFIED`.
2. Correlate the failing test assertions with the lines changed in Phase 4
   to identify the likely cause.
3. Output:

```
## STOP — Test Failure — Iteration N

Tests failed after applying N fix(es) in iteration N.
No further automatic fixes will be applied.

Failing tests:
  - <test_name>: <assertion or error>

Likely cause: Fix F<N>.<M> at <file>:<line>
  Original: <text>
  Changed to: <text>

Recommendation: Review the failing test and consider reverting the above
change. No git operations will be performed automatically.
```

4. Proceed to Phase 7 (REPORTING). Stop reason: `TEST_FAILURE`.

---

## Phase 6 — COMPARING

Compare this iteration's findings against the previous iteration's findings.
Match findings across iterations by: same file + same check category +
substantially the same description. Allow for ±3 line number drift caused
by edits shifting surrounding lines.

### Classify each current finding

**RESOLVED:** In iteration N-1, not in iteration N. Fix worked.

**RECURRING:** In both N-1 and N, AND a fix was applied to it in N-1.
→ Move to ESCALATE with label `RECURRING — fix did not resolve`.
→ Do not auto-fix again. Record status `RECURRING`.
→ If the same finding has been RECURRING for two consecutive iterations,
  reclassify as `PERSISTENTLY-UNRESOLVED`. Block all further fix attempts
  and do not re-escalate.

**FIX-INDUCED:** In iteration N but not N-1, AND the finding's location
(file + line range) overlaps with lines changed in Phase 4 of iteration N-1.
→ Pause before continuing. Present to user:

```
## Fix-Induced Finding — Iteration N

Fix F<N-1>.<M> applied in the previous iteration appears to have
introduced a new finding:

  Finding: <type> — <description>
  File: <path>:<line>
  Caused by fix: <original text> → <replacement text>

Choose:
  [A] Accept — add to this iteration's triage queue
  [R] Revert — undo fix F<N-1>.<M> (Edit tool, restore original text)
        then re-run Phase 1 for the affected file only
  [I] Ignore — record as ACKNOWLEDGED; do not fix
```

Wait for the user's decision. Apply the chosen action before continuing.

**NEW:** In iteration N, not in N-1, location does not overlap with
previous fixes. Enter the normal triage queue for this iteration.

### Produce the comparison summary

```
## Iteration N Comparison

Resolved this iteration:           N  (IDs: ...)
Recurring (fix did not resolve):   N  (IDs: ...)
Fix-induced (new from a fix):      N  (IDs: ...)
New findings:                      N  (IDs: ...)
Persistently unresolved:           N  (IDs: ...)

→ <decision>
```

### Decide whether to continue

Apply stop conditions in order. First matching condition wins.

| Condition | Action | Stop reason |
|-----------|--------|-------------|
| This was iteration 3 | Phase 7 | `MAX_ITERATIONS` |
| AUTO-QUEUE and ESCALATE both empty after triage of new + RECURRING | Phase 7 | `CONVERGED` |
| All actionable findings are RECURRING or PERSISTENTLY-UNRESOLVED | Phase 7 | `NOT_CONVERGING` |
| None of the above | Increment counter → Phase 1 | — |

---

## Phase 7 — REPORTING

Produce the final audit trail. This is always the last output.

```
## Final Audit Trail

### Findings Log

| ID | File | Fixture | Type | First seen | Fix iter | Test | Status |
|----|------|---------|------|------------|----------|------|--------|
| F1.1 | jobs/customer_order_summary.py | no | PROJECT CONVENTION | 1 | 1 | PASS | RESOLVED |
| F1.2 | jobs/customer_order_summary.py | no | POTENTIAL ISSUE | 1 | — | — | USER-DECLINED |
| F1.3 | tests/pyspark/sample_bad_job.py | yes | CONFIRMED ISSUE | 1 | — | — | REPORTED-ONLY |
| F2.1 | jobs/customer_order_summary.py | no | CONFIRMED ISSUE | 2 | 2 | PASS | RESOLVED |
...

### Iteration Log

| Iteration | New findings | Fixes applied | Tests | Result | Stop condition |
|-----------|--------------|---------------|-------|--------|----------------|
| 1 | N | N | yes/no/skipped | PASS/FAIL/— | — |
| 2 | N | N | yes/no/skipped | PASS/FAIL/— | <reason if stopped> |
...

### Final Summary

Total findings across all iterations:   N
  Resolved automatically:               N
  Resolved with user approval:          N
  Recurring (fix did not resolve):      N
  Fix-induced (introduced by a fix):    N
  Persistently unresolved:              N
  Reported-only (fixtures):             N
  Unresolved (POTENTIAL/REC/BLOCKED/DECLINED): N
  Unverified (tests failed):            N

Production findings remaining:          N
Iterations used:                        N / 3
Loop stopped because:                   <reason>
```

After producing this report, enter STOPPED. Take no further action unless
the user explicitly asks.

---

## Fix Eligibility Rules

A `CONFIRMED ISSUE` or `PROJECT CONVENTION` finding enters AUTO-QUEUE only
when **all four** of the following conditions hold. If any condition fails,
route to ESCALATE instead.

**A — Determinism**
There is exactly one correct implementation of the fix. A fix that could
reasonably be written in two or more ways is not auto-eligible.

**B — Boundedness**
The fix is scoped to the specific line(s) flagged. It does not require
adding imports, restructuring surrounding logic, or knowing the runtime
data schema.

**C — Reversibility**
The change can be undone cleanly by restoring the original text. No fix
that drops data, alters a write mode, or changes join semantics qualifies.

**D — Non-business-logic**
The fix is a mechanical translation (style, API choice, structural pattern).
It does not encode a business decision.

### Auto-eligible examples (all four conditions met)

| Finding | Fix |
|---------|-----|
| SQL keyword not uppercase | Uppercase the keyword in place |
| Table alias missing `AS` keyword | Insert `AS` between table name and alias |
| `col("x") == None` where intent is unambiguous from variable name and comment | Replace with `.isNull()` or `.isNotNull()` |
| Single-use `cache()` with exactly one subsequent action, never referenced again | Remove the `cache()` call |
| Python UDF where a 1:1 built-in equivalent exists (`strip().upper()` → `trim(upper(...))`) | Replace UDF with the built-in chain |
| `if __name__ == "__main__"` guard missing when `main()` already exists in the file | Add the guard at the file bottom |

### Not auto-eligible examples (escalate)

| Finding | Why not eligible |
|---------|-----------------------|
| `SELECT *` | Requires knowing which columns to name — schema knowledge (B fails) |
| Fan-out from JOIN | Requires restructuring or deduplication decision — business logic (D fails) |
| Watermark on wrong column | Requires knowing whether `updated_at` exists in source (B fails) |
| Hardcoded table names | Multiple valid fix patterns exist — not deterministic (A fails) |
| `toPandas()` on potentially large result | Fix depends on data size (B fails) |
| Partitioned Delta overwrite without dynamic mode | Spark config is a cluster-level decision (D fails) |

---

## Prohibited Changes on Production Files

The following changes are **never permitted** on production files in `jobs/`
or `models/`, regardless of finding type, triage result, or user instruction.
If the correct fix for a finding requires any of these, escalate with the
message: "Auto-fix not permitted — this change requires [specific change type]."

| Prohibited change | Reason |
|-------------------|--------|
| Changing `mode("overwrite")` to any other mode | Alters data persistence semantics |
| Adding or removing `partitionBy()` from a write | Alters output table structure |
| Changing a join type (e.g. INNER → LEFT) | Alters which rows are included |
| Removing a filter condition | Could include data intentionally excluded |
| Changing a filter value (e.g. `"ACTIVE"` → another value) | Business rule |
| Removing a `groupBy()` column | Alters output grain |
| Deleting a function or method | Cannot be confirmed safe without full call-graph review |
| Adding a `collect()` or `toPandas()` call | Creates a new driver operation |
| Changing a table name in any read or write | Alters data source or destination |

---

## Files to Skip

Do not review or modify the following, even if Glob matches them:

| File / pattern | Reason |
|----------------|--------|
| `tests/pyspark/test_*.py` | Test harness, not a job or model |
| `conftest.py` | Pytest infrastructure |
| `app.py`, `config.py`, `prompts.py` | Original application files; no skill covers generic Python |
| `requirements.txt` | Not a reviewable file type |
| `jobs/__init__.py` | Empty package marker |
| `__pycache__/**` | Compiled bytecode |
| `.claude/skills/**` | Skill definitions, not subject to review |

---

## Audit Trail Schema

Each finding record contains:

```
Finding ID:           F<iteration>.<sequence>
File:                 <repo-relative path>
Line:                 <N or range>
Fixture:              yes | no
Skill / check:        <skill name> / <check name>
Type:                 CONFIRMED ISSUE | PROJECT CONVENTION | POTENTIAL ISSUE |
                      RECOMMENDATION | VALIDATION NEEDED
Description:          <one sentence>
First seen iteration: <1 | 2 | 3>
Routing:              AUTO-QUEUE | ESCALATE | REPORTED-ONLY | BLOCKED
Fix applied:          <description of change, or NONE>
Fix iteration:        <1 | 2 | 3 | NONE>
Test result:          PASS | FAIL | SKIPPED | N/A
Status:               RESOLVED | UNRESOLVED | RECURRING |
                      PERSISTENTLY-UNRESOLVED | FIX-INDUCED | USER-DECLINED |
                      SKIPPED-THIS-ITERATION | REPORTED-ONLY | ACKNOWLEDGED |
                      UNVERIFIED | BLOCKED
```

---

## Stop Conditions Reference

| Stop reason | Triggered in | Meaning |
|-------------|--------------|---------|
| `READ_ONLY_COMPLETE` | Phase 1 | Read-only mode; report produced |
| `TEST_FAILURE` | Phase 5 | Hard stop; no further fixes |
| `MAX_ITERATIONS` | Phase 6 | 3 iterations completed |
| `CONVERGED` | Phase 6 | No auto-fixable or escalatable findings remain |
| `NOT_CONVERGING` | Phase 6 | All actionable findings are RECURRING or PERSISTENTLY-UNRESOLVED |
| `USER_DECLINED_ALL` | Phase 3 | User declined all escalations and AUTO-QUEUE is empty |
| `NOTHING_TO_FIX` | Phase 2 | AUTO-QUEUE and ESCALATE empty after first triage |

---

## Closing Reminder

After producing the final report, do not take any further action. Do not
offer to apply additional fixes, create files, commit, push, or stage
anything unless the user explicitly asks.
