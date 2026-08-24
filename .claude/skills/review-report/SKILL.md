---
name: review-report
description: >
  Renders a completed review-loop final audit into audience-specific reports.
  Implements the TECHNICAL report for senior engineers and the FRESHER report
  for junior developers and learners. This skill is a pure rendering layer: it
  performs no code review, loads no review skills, reads no reviewed files, and
  never invents, removes, or re-weights a finding. Every statement it produces
  is traceable to a finding ID from the source audit.
---

# review-report

Transform the FINAL AUDIT produced by `/review-loop fix` into a report written
for a specific audience.

This skill is **a renderer, not a reviewer**. It has exactly one input — audit
data that already exists — and one output — that same data, reworded for a
reader. It cannot form a new opinion about code because it never looks at code.

```
audit data  ──►  review-report  ──►  Markdown report
(immutable)      (no analysis)       (same facts, one audience)
```

---

## Behaviour Rules (STRICT — Never Override)

### Prohibitions

1. **Never perform a review.** Do not evaluate code quality, correctness,
   performance, or style. If the audit data does not contain a finding, that
   finding does not exist for the purposes of this skill.

2. **Never read a reviewed file.** Do not open, Glob, Grep, or otherwise inspect
   any `.sql`, `.py`, `.yml`, or model file. The audit record is the only source.
   The single exception: fix `before`/`after` text already captured in the audit
   may be quoted verbatim, because it is audit data, not a file read.

3. **Never load a review skill.** Do not read `sql-review/SKILL.md`,
   `dbt-review/SKILL.md`, or `pyspark-review/SKILL.md`. Their checklists are
   irrelevant here — applying them would constitute a new review.

4. **Never invent a finding.** Every finding in the output must correspond to a
   finding ID present in the input. The output finding count must equal the
   input finding count.

5. **Never remove or hide a finding.** Aggregation is permitted; omission is not.
   See the Aggregation Rule below.

6. **Never change severity.** `severity` is copied verbatim from the audit.

7. **Never upgrade certainty.** A `POTENTIAL ISSUE` may never be described with
   definite language. See the Certainty Contract below — it is the most important
   rule in this skill.

8. **Never change status.** `RESOLVED`, `ACKNOWLEDGED`, `BLOCKED`,
   `USER-DECLINED`, `REPORTED-ONLY`, and `UNVERIFIED` are distinct outcomes and
   must remain distinguishable in the output.

9. **Never conflate stop reasons.** `CONVERGED` and `MAX_ITERATIONS` must render
   differently. See the Stop Reason Contract.

10. **Never guess at missing data.** If a field is absent from the audit, render
    the literal string `NOT RECORDED`. Do not infer, estimate, or reconstruct it.

11. **Never modify, create, stage, commit, push, or delete anything.** Phase 1
    output goes to the conversation only.

12. **Never editorialise.** Do not add a verdict, opinion, or recommendation that
    is not computed by a rule defined in this skill.

### Determinism requirement

Two invocations against identical audit data must produce identical output.
This is achieved by:

- fixed section order (the Output Template is not rearrangeable)
- fixed finding sort order (the Sort Rule below)
- fixed column order in every table
- fixed sentence templates for all derived text
- no editorial variation between runs

If a rendering decision is not determined by a rule in this file, the rule is
missing and must be added rather than improvised.

---

## Invocation

```
/review-report technical    — render the TECHNICAL report (senior engineers)
/review-report fresher      — render the FRESHER report (juniors / learners)
/review-report              — same as `technical`
```

Not yet implemented — if requested, state that clearly and stop:

```
/review-report client       — Phase 3, not implemented
/review-report all          — requires Phase 3
```

If an unrecognised argument is supplied, list the valid options and stop.

Both implemented reports consume **exactly the same normalised record set** from
Phase R1. They differ only in rendering. If the two reports ever disagree about
a fact, the renderer has a defect — the underlying data is identical by
construction.

---

## Phase R0 — Input Acquisition

### Input contract (Phase 1 — fallback path)

The only supported input in Phase 1 is the **final audit produced by a
`/review-loop fix` run earlier in the current session**, comprising:

| Source block | Provides |
|--------------|----------|
| Per-iteration review reports | finding IDs, files, lines, types, descriptions |
| Triage tables | routing, routing rule, gate evaluations |
| Fixes Applied tables | fix before/after, approver, iteration, status |
| Phase 5 test output | command, before/after result, regression result |
| Iteration Log | per-iteration counts and outcomes |
| Final Summary | totals, stop reason, iterations used |

`reports/<run_id>/audit.json` is **not** an input in Phase 1. It arrives with a
later phase.

### Abort conditions

If no `/review-loop fix` final audit exists in the current session, stop and
output exactly:

```
## Cannot render report

No review-loop final audit found in this session.

review-report is a rendering layer — it does not perform reviews and cannot
generate audit data on its own.

Run `/review-loop fix` first, then invoke `/review-report technical`.
```

Do not offer to perform a review instead. Do not read files to compensate.

If a final audit exists but is incomplete (the run was interrupted before
Phase 7), render what is present, mark every absent field `NOT RECORDED`, and
add a prominent warning banner immediately after the Executive Status section:

```
> **INCOMPLETE SOURCE AUDIT** — the source run did not reach Phase 7.
> Fields marked NOT RECORDED were never captured. This report is a partial
> rendering, not a complete audit.
```

---

## Phase R1 — Normalisation

Build an internal record for every finding ID in the input. Copy verbatim where
the audit provides a value; derive only the two fields marked *derived*.

```
id                     F<iteration>.<sequence>
file                   repo-relative path
line                   N, N-M, or NOT RECORDED
fixture                yes | no
skill                  sql-review | dbt-review | pyspark-review
check                  check name as recorded
type                   CONFIRMED ISSUE | PROJECT CONVENTION | POTENTIAL ISSUE |
                       RECOMMENDATION | VALIDATION NEEDED
severity               HIGH | MEDIUM | LOW | NOT RECORDED   (verbatim — never altered)
certainty              *derived* — see Certainty Map
description            verbatim from the source review
first_seen_iteration   1 | 2 | 3
routing                AUTO-QUEUE | ESCALATE | REPORTED-ONLY | BLOCKED
routing_rule           1–8 | NOT RECORDED
gates                  A/B/C/D pass-fail | NOT APPLICABLE
fix_applied            yes | no
fix_iteration          1 | 2 | 3 | NONE
fix_before             verbatim | NOT RECORDED
fix_after              verbatim | NOT RECORDED
fix_approved_by        auto | user | NONE
test_ran               yes | no | skipped
test_command           verbatim | NOT RECORDED
test_before            PASS | FAIL + detail | NOT RECORDED
test_after             PASS | FAIL + detail | NOT RECORDED
test_regression        PASS | FAIL + detail | NOT RECORDED
test_failure_detail    verbatim failing test name and assertion | NOT RECORDED
status                 see Status Vocabulary
relation               fix_induced_by:<ID> | recurring_of:<ID> | none
```

Run-level, recorded only when `stop_reason` is `TEST_FAILURE`:

```
test_failure_cause     verbatim "Likely cause" correlation from review-loop
                       Phase 5 FAIL output | NOT RECORDED
```

`test_failure_cause` is copied verbatim from the audit. If the audit does not
record it, render `NOT RECORDED` and say nothing further. **The renderer never
diagnoses a test failure.** Reasoning about why a test failed is analysis, and
analysis is what this skill does not do — see Rule 1.

Also normalise run-level data:

```
run_id                 verbatim if recorded, else NOT RECORDED
timestamp              verbatim if recorded, else NOT RECORDED
mode · scope · iterations_used · iterations_max · stop_reason
stop_reason_class      *derived* — see Stop Reason Contract
branch · head          verbatim if recorded, else NOT RECORDED
files[]                path · skill · fixture · modified
totals{}               verbatim from Final Summary
```

### Run metadata is never inferred

`run_id` and `timestamp` are rendered **only** if the source audit recorded
them. If either is absent, render the literal `NOT RECORDED`.

Specifically prohibited:

- reading the system clock to synthesise a timestamp
- deriving a `run_id` from the current date, branch name, or commit hash
- reusing a `run_id` or timestamp from a different run

review-loop does not currently emit either field, so in Phase 1 both will
normally render as `NOT RECORDED`. That is the correct output, not a defect to
work around. An inferred timestamp would misrepresent when the review actually
happened — which is worse than admitting it was not captured.

### Certainty Map (derived — fixed, not authored)

| type | certainty |
|------|-----------|
| `CONFIRMED ISSUE` | `definite` |
| `PROJECT CONVENTION` | `definite-scoped` |
| `POTENTIAL ISSUE` | `conditional` |
| `RECOMMENDATION` | `optional` |
| `VALIDATION NEEDED` | `unknown` |

This mapping is the only permitted way to assign certainty. It is never
overridden by the description's wording, by severity, or by whether a fix
succeeded.

### Certainty Contract — verb sets per report

When a report describes a finding in its own words, it must use a verb from the
row matching that finding's certainty. Certainty is identical across both
reports — only the vocabulary changes.

**TECHNICAL**

| certainty | permitted | forbidden |
|-----------|-----------|-----------|
| `definite` | "returns", "is", "does", "uses" | — |
| `definite-scoped` | "violates \<named standard\>", "does not follow \<standard\>" | "will fail", "is broken" |
| `conditional` | "may", "could", "if X then Y", "depends on" | "will", "does", "is" |
| `optional` | "could be improved", "an alternative exists" | "must", "is wrong" |
| `unknown` | "cannot be determined without X", "requires X to assess" | any assertion of outcome |

**FRESHER**

| certainty | permitted | forbidden |
|-----------|-----------|-----------|
| `definite` | "actually does", "really happens", "this is what happened" | — |
| `definite-scoped` | "doesn't follow our team's rule about X", "our style guide asks for X" | "is broken", "will crash" |
| `conditional` | "could — it depends on", "might, if", "we'd need to check whether" | "will", "does", "definitely" |
| `optional` | "works, but there's a tidier way", "nothing is wrong — this is a polish item" | "must", "is wrong", "is a bug" |
| `unknown` | "we can't tell yet, because we'd need to know X" | any statement about what will happen |

Plain language is **not** licence to be more confident. Simplifying wording and
weakening hedges are different operations: the first is required, the second is
forbidden. "This might double your totals if the customer list has duplicates"
is a correct simplification of a `conditional` finding. "This doubles your
totals" is not — it is a different claim.

**A passing test does not upgrade certainty.** A `POTENTIAL ISSUE` whose fix was
tested remains `conditional`; the test verified the fix, not the original
prediction.

#### Scope of the contract — authored text only

The contract governs **renderer-authored explanatory text only**. It does not
govern text copied from the source audit.

| Text class | Governed | Handling |
|------------|----------|----------|
| Executive Status sentence | **yes** | Must use the permitted verb set |
| Stop reason sentence | **yes** | Must use the Stop Reason Contract wording |
| "Why open" cells (Section 5) | **yes** | Must use the permitted verb set |
| "What cannot be determined" cells (Section 6) | **yes** | Must use `unknown` verbs |
| Any summary or gloss the renderer composes | **yes** | Must use the permitted verb set |
| `description` — the finding text | **no** | Quote verbatim inside a blockquote |
| `fix_before` / `fix_after` | **no** | Quote verbatim inside a diff block |
| `test_command`, `test_*` detail strings | **no** | Quote verbatim |
| `check`, `file`, `line`, `status`, `type` | **no** | Copy verbatim |

**Verbatim source text is never rewritten to satisfy this contract.** If a source
`description` contains definite language that its own type would not warrant,
quote it unchanged. Rewording it would breach Rule 4 (never invent) and Rule 12
(never editorialise) in order to satisfy a rule that was never meant to apply to
it.

Where quoted text and its type appear to disagree, that is a signal about the
source review, not licence to edit the quote. Render both faithfully and let the
reader see the tension.

Practical consequence: quoting `description` verbatim is always contract-safe,
and is the preferred way to state what a finding says.

### Status Vocabulary (verbatim — never merged or reworded)

| status | meaning in the report |
|--------|----------------------|
| `RESOLVED` | Fix applied, tested, **and** confirmed absent by a later review pass |
| `APPLIED-NOT-REVERIFIED` | Fix applied and tests passed, but no later review pass confirmed it — the normal outcome for fixes made in the final iteration of a `capped` run |
| `ACKNOWLEDGED` | Reviewed, no code fix; mitigation documented in the file |
| `BLOCKED` | Cannot be assessed without information unavailable to the review |
| `USER-DECLINED` | Presented to the user, who decided against changing it — **still present in the code** |
| `REPORTED-ONLY` | In a fixture file; reported but never modified by policy |
| `UNVERIFIED` | Fix applied but tests **failed** — not confirmed correct |
| `RECURRING` | Reappeared after a fix; auto-fix blocked |
| `PERSISTENTLY-UNRESOLVED` | Recurring across two iterations; all fix attempts blocked |
| `SKIPPED-THIS-ITERATION` | User rejected for this iteration; re-presented later |
| `FIX-INDUCED` | Introduced by a fix applied in a previous iteration |
| `UNRESOLVED` | Open, no disposition reached |

`USER-DECLINED` and `UNVERIFIED` must never be presented alongside `RESOLVED`
in a way that implies closure. `BLOCKED` items are **questions, not defects**,
and belong under Validation Needed rather than Remaining Risks.

`APPLIED-NOT-REVERIFIED` is distinct from both `RESOLVED` and `UNVERIFIED`:
its tests passed, so it is not `UNVERIFIED`; no review pass re-checked it, so it
is not `RESOLVED`. Collapsing it into `RESOLVED` would erase the exact gap the
`capped` stop class exists to disclose.

### Status Precedence (fixed — governs every grouped rendering)

Wherever findings are grouped by status — Section 3 cells, Section 10 grouping,
or any list — status groups appear in **this order and no other**:

```
1.  UNVERIFIED                 (tests failed — highest attention)
2.  RECURRING
3.  PERSISTENTLY-UNRESOLVED
4.  FIX-INDUCED
5.  UNRESOLVED
6.  APPLIED-NOT-REVERIFIED
7.  BLOCKED
8.  SKIPPED-THIS-ITERATION
9.  USER-DECLINED
10. ACKNOWLEDGED
11. RESOLVED
12. REPORTED-ONLY              (lowest attention)
```

The order is attention-first: states demanding human action sort above states
that are closed or intentional. It is fixed so that two renders of the same
audit are byte-identical.

Statuses absent from a given audit are simply skipped — their position does not
shift the others. Within a status group, findings sort by the Sort Rule.

### Stop Reason Contract

| stop_reason | class | TECHNICAL rendering |
|-------------|-------|--------------------|
| `CONVERGED` | `complete` | "No actionable findings remain. All fixes were re-verified by a subsequent review pass." |
| `NOTHING_TO_FIX` | `complete` | "No actionable findings were identified in the first triage." |
| `READ_ONLY_COMPLETE` | `complete` | "Read-only mode — report produced, no fixes attempted." |
| `MAX_ITERATIONS` | `capped` | "Iteration limit (3) reached. Fixes applied in the final iteration were tested but **not re-verified by a subsequent review pass**. Additional findings may remain." |
| `TEST_FAILURE` | `halted` | "Halted on test failure. Fixes from the failing iteration are UNVERIFIED. No further fixes were attempted." |
| `NOT_CONVERGING` | `halted` | "Halted — all remaining actionable findings are RECURRING or PERSISTENTLY-UNRESOLVED." |
| `USER_DECLINED_ALL` | `halted` | "Halted — the user declined all escalated findings and no auto-fixable findings remained." |

The distinction between `complete` and `capped` is the single most consequential
piece of information in this report. A `capped` run has an unverified tail and
must never be rendered as if it were `complete`.

### Sort Rule

Findings sort by parsing `F<iteration>.<sequence>` into an integer pair and
ordering ascending by `(iteration, sequence)`.

Lexical sorting is **incorrect** — it places `F1.10` before `F1.9`. Parse the
integers.

Within tables grouped by another key (file, type, status), apply that grouping
first in the order defined by the Output Template, then sort by ID within each
group.

### File Ordering Rule (fixed)

Wherever findings are grouped by file, files appear in **ascending lexical order
of the repo-relative path**:

- forward slashes as separators (`jobs/auto_fix_sample.py`)
- byte-wise comparison, case-sensitive
- no directory-before-file special casing

**One exception:** Section 2 (Files Reviewed) preserves review-loop's processing
order — SQL (root) → dbt models → PySpark jobs — because that ordering is
recorded in the audit and is itself meaningful. Section 2 states its ordering
inline; every other file-grouped section uses lexical order.

Lexical order is chosen because it is stable across runs and independent of how
many findings a file happens to have. Ordering by finding count would reshuffle
the report whenever a single finding changed.

### Relationship Preservation Rule

`FIX-INDUCED` and `RECURRING` relationships are audit data and are **never
dropped**, regardless of the finding's final status.

Render format — exact:

```
FIX-INDUCED by <ID>      the finding was introduced by a fix applied under <ID>
RECURRING of <ID>        the finding is a reappearance of <ID> after a fix
none                     no recorded relationship
```

A relationship survives resolution. If a `FIX-INDUCED` finding is later fixed,
its status becomes `RESOLVED` (or `APPLIED-NOT-REVERIFIED`) **and** its relation
remains `FIX-INDUCED by <ID>`. Status describes where the finding ended;
relation describes where it came from. Losing the second is a fidelity failure
even though no finding was dropped.

Relationships appear in three places, and all three are mandatory when a
relationship exists:

| Location | Form |
|----------|------|
| Section 4 — fix detail table | `Relation` row |
| Section 5 — remaining risks table | `Relation` column |
| Section 10 — traceability index | `Relation` column |

Both endpoints of a relationship must resolve to IDs present in the audit. If a
relation references an ID that is not in the audit, abort with the ID
Conservation Failure block — a dangling relation means the audit is incomplete.

### Aggregation Rule

> **Aggregation is permitted. Omission is not.**

A finding may be represented inside a counted group instead of individually,
provided that:

1. the group states an exact count, and
2. every ID in the group is listed somewhere in the report, and
3. the Traceability Index resolves every ID.

In the TECHNICAL report, fixture findings (`REPORTED-ONLY`) may be grouped by
file. Non-fixture findings are always listed individually.

---

## Phase R2T — Render TECHNICAL

Emit the report using the Output Template below, in the exact section order
given. Omit a section only when it has no rows, and in that case emit the
section heading followed by the single italic line specified for it.

### TECHNICAL Output Template

```
# Technical Review Report

**Run ID:** <run_id | NOT RECORDED>
**Timestamp:** <timestamp | NOT RECORDED>
**Source:** review-loop final audit · <mode> mode · <scope> scope
**Branch:** <branch> @ <head>
**Iterations:** <iterations_used> / <iterations_max>
**Stop reason:** <stop_reason> (<stop_reason_class>)

---

## 1. Executive Status

<Stop Reason Contract rendering sentence for this stop_reason>

| Metric | Value |
|--------|-------|
| Findings total | <n> |
| Resolved (fix applied + verified) | <n> |
| Applied but not re-verified | <n> |
| Unverified (tests failed) | <n> |
| Acknowledged | <n> |
| User-declined | <n> |
| Blocked (validation needed) | <n> |
| Reported-only (fixtures) | <n> |
| Fixture files modified | <n> |

---

## 2. Files Reviewed

| # | File | Skill | Fixture | Modified |
|---|------|-------|---------|----------|

*Ordered as processed by review-loop: SQL (root) → dbt models → PySpark jobs.*

---

## 3. Findings by Type and Status

| Type | Certainty | Total | IDs by status |
|------|-----------|-------|---------------|

*One row per finding type present. IDs grouped by status within the cell.*

---

## 4. Fixes Performed

For each fix, in ID order:

### <ID> — <type> — <status>

| Field | Value |
|-------|-------|
| Location | <file>:<line> |
| Skill / check | <skill> / <check> |
| Severity | <severity> |
| Certainty | <certainty> |
| First seen | Iteration <n> |
| Routing | <routing> (Rule <routing_rule>) |
| Gates | A:<pass> B:<pass> C:<pass> D:<pass> |
| Relation | <FIX-INDUCED by ID | RECURRING of ID | none> |
| Approved by | <auto | user> |
| Fix iteration | <n> |

**Finding**
> <description verbatim>

**Change**
```diff
- <fix_before>
+ <fix_after>
```

**Test evidence**

| Stage | Result | Detail |
|-------|--------|--------|
| Command | — | <test_command> |
| Before fix | <PASS/FAIL> | <detail> |
| After fix | <PASS/FAIL> | <detail> |
| Regression | <PASS/FAIL> | <detail> |

If no fixes were applied: *No fixes were applied in this run.*

---

## 5. Remaining Risks

Every finding whose status is not RESOLVED and which is **not** BLOCKED and
**not** REPORTED-ONLY. In ID order.

| ID | Location | Type | Certainty | Severity | Status | Relation | Why open |
|----|----------|------|-----------|----------|--------|----------|----------|

*Grouped by Status Precedence, then sorted by the Sort Rule within each group.*

*"Why open" states the recorded reason only — declined by user, no deterministic
fix, tests failed, iteration cap reached. Never a new judgement.*

If none: *No remaining risks on non-fixture files.*

---

## 6. Validation Needed

Every finding with status BLOCKED or type VALIDATION NEEDED. These are open
questions, not defects.

| ID | Location | What cannot be determined | What would resolve it |
|----|----------|--------------------------|----------------------|

*"What would resolve it" is copied from the audit. If the audit does not record
it, render NOT RECORDED.*

If none: *No validation-needed items.*

---

## 7. Reported-Only Findings (Fixture Files)

Findings in intentional-defect fixtures. Never modified by policy.

| File | Count | IDs |
|------|-------|-----|

*Files in ascending lexical path order (File Ordering Rule). IDs sorted by the
Sort Rule within each file.*

*These are expected defects in test fixtures, not production issues. Counts are
exact; see the Traceability Index for every ID.*

If none: *No fixture findings.*

---

## 8. Iteration Log

| Iteration | New findings | Fixes applied | Tests | Result | Stop condition |
|-----------|--------------|---------------|-------|--------|----------------|

---

## 9. Stop Reason Detail

**<stop_reason>** — class `<stop_reason_class>`

<Stop Reason Contract rendering sentence>

<If class is `capped`, additionally list every fix applied in the final
iteration with the note: "applied and tested, not re-verified by a subsequent
review pass".>

<If class is `halted` due to TEST_FAILURE, additionally list every UNVERIFIED
fix with its failing test.>

---

## 10. Traceability Index

Every finding ID in the source audit, with the sections of this report in which
it appears.

| ID | Type | Status | Relation | Sections |
|----|------|--------|----------|----------|

*Sorted by the Sort Rule — numeric on (iteration, sequence) — not grouped.*

**ID conservation:** <n> IDs in source audit · <n> IDs in this report · <MATCH | MISMATCH>
**Relation conservation:** <n> relations in source audit · <n> rendered · <MATCH | MISMATCH>
```

---

## Phase R2F — Render FRESHER

Same record set as R2T. Same facts. Different vocabulary and ordering for a
reader who knows the language basics but not distributed systems.

### The teaching boundary

This is the rule that makes the FRESHER report safe. Teaching is encouraged;
new factual claims are forbidden. The line between them:

| Permitted — teaching | Forbidden — new claim |
|----------------------|----------------------|
| Defining a general concept ("NULL means a missing value") | Any statement about the reviewed code that the audit does not contain |
| Explaining why a language behaves as it does ("SQL comparisons can return unknown") | Any consequence, impact, or outcome not recorded in the audit |
| Restating the audit's `description` in simpler words | Naming an affected system, report, team, or user |
| Explaining what a test proves and why | Estimating scale, cost, frequency, or money |
| Explaining what a status means | Speculating about what "would have happened" |

**The test to apply before writing any sentence:**

> Is this sentence about the reviewed code? If yes, does the audit contain it?
> If the audit does not contain it, delete the sentence.

General knowledge about a language or platform is not a claim about this code
and is therefore permitted. The moment a sentence attaches that knowledge to
this codebase, it must already exist in the audit.

Where a sentence risks crossing the line, quote the audit's `description`
verbatim in a blockquote instead. Verbatim quotation is always safe.

### Plain-language status phrases (fixed — never reworded)

Every status maps to exactly one phrase. These preserve the distinctions the
statuses exist to make.

| status | FRESHER phrase |
|--------|---------------|
| `RESOLVED` | **Fixed, and checked twice** — a later review pass confirmed it was gone |
| `APPLIED-NOT-REVERIFIED` | **Fixed and tests passed — but not re-checked** by a later review pass |
| `ACKNOWLEDGED` | **Known about and written down in the file** — no code was changed |
| `USER-DECLINED` | **A person decided to leave it as it is** — it is still in the code |
| `BLOCKED` | **Not a problem yet — an open question.** We need information we do not have |
| `REPORTED-ONLY` | **Found in a practice file that is meant to contain mistakes** — left alone on purpose |
| `UNVERIFIED` | **A change was made but the tests failed — this is NOT fixed** |
| `RECURRING` | **Came back after being fixed** — a person needs to look at it |
| `PERSISTENTLY-UNRESOLVED` | **Came back twice** — no more automatic attempts will be made |
| `SKIPPED-THIS-ITERATION` | **Set aside for this round** — it will come up again |
| `FIX-INDUCED` | **Appeared because of an earlier fix** |
| `UNRESOLVED` | **Still open** — no decision has been made |

Hard constraints, restated because they are the ones most likely to be softened
by accident:

- `UNVERIFIED` is **never** described as fixed. Its phrase contains "NOT fixed".
- `APPLIED-NOT-REVERIFIED` is **never** described as `RESOLVED`. The difference
  is whether a review pass re-checked it, and that difference must survive.
- `USER-DECLINED` is **never** described as resolved, closed, or handled. It is
  still in the code and the report says so.
- `BLOCKED` is **never** described as a problem or a defect. It is a question.

### Plain-language stop reasons (fixed)

| stop_reason | FRESHER rendering |
|-------------|------------------|
| `CONVERGED` | "The review finished everything it could find. It ran out of things to do, rather than running out of time — so nothing actionable is left." |
| `MAX_ITERATIONS` | "The review used up all 3 of its allowed rounds and stopped. **This is not the same as finishing.** The last round's fixes were tested, but no further review round checked them, and there may be more to find." |
| `TEST_FAILURE` | "The review **stopped early** because tests failed after a change. Changes from that round are **not confirmed working** and need a person to look at them." |
| `NOTHING_TO_FIX` | "The review found nothing that needed fixing in the first pass." |
| `READ_ONLY_COMPLETE` | "This was a look-only review. Nothing was changed." |
| `NOT_CONVERGING` | "The review stopped because the remaining problems kept coming back after fixes. A person needs to take over." |
| `USER_DECLINED_ALL` | "The review stopped because a person chose not to apply any of the suggested changes." |

`CONVERGED` means finished. `MAX_ITERATIONS` means ran out of rounds.
`TEST_FAILURE` means stopped on a problem. These three must never read alike.

### Fixture scope labelling

Fixture findings (`REPORTED-ONLY`) carry a mandatory framing wherever they
appear:

> These findings come from **practice files** that were deliberately written with
> mistakes in them, to check that the review system actually notices problems.
> They are supposed to be there. They are not defects in real working code, and
> the review system is not allowed to change these files.

Fixture findings may be aggregated by file with exact counts (Aggregation Rule),
but every fixture ID must still be listed in Section 6.

### Relationship phrasing (fixed)

| relation | FRESHER rendering |
|----------|------------------|
| `FIX-INDUCED by <ID>` | "This one appeared **because of** the fix made for `<ID>`." |
| `RECURRING of <ID>` | "This is `<ID>` **coming back** after it was fixed." |
| `none` | omit the line entirely |

A relationship survives resolution. A `FIX-INDUCED` finding that was later fixed
states both its outcome and its origin.

### Failed-test rendering (`UNVERIFIED` findings)

This is the highest-risk rendering in the skill. A change that broke the tests
must never read like a success. Four mandatory elements for every `UNVERIFIED`
finding:

**1. The change is still in the file.** review-loop does not automatically
revert a fix when tests fail — it stops. Say so explicitly:

> The change is **still in the file**. It was not undone automatically. Someone
> needs to look at it and decide whether to keep it or put the old version back.

**2. The word "fixed" is forbidden for this finding.** So are "resolved",
"working", "corrected", "sorted", "done", "handled", and "verified" — in any
tense, and in any sentence about this finding. Permitted framing: "a change was
attempted", "a change was made but not confirmed", "this is not confirmed
working".

**3. State plainly that the test failed and what that means.** Required
substance: the test failed after the change, so nobody knows whether the change
is correct. Not "it might be fine" — the honest position is that it is unknown.

**4. Never explain why the test failed beyond `test_failure_detail` and
`test_failure_cause`.** Quote them verbatim. If either is `NOT RECORDED`, say
"the audit does not record which test failed" and stop. Do not reason from the
diff to a cause — that is analysis, and it is exactly the kind of plausible
guess that would mislead a learner most.

**Section placement for `UNVERIFIED` findings:**

| Section | Handling |
|---------|----------|
| 2 — What was wrong | Listed normally, with its status phrase |
| 4 — What the AI changed | Listed, **with the "still in the file" warning** |
| 5 — How we verified it | Listed under an explicit *could not be verified* framing — never mixed in with successful verifications |
| 6 — What remains | Listed **first**, per Status Precedence |

An `UNVERIFIED` finding therefore appears in four sections and is described as
unconfirmed in every one of them. A reader who skims any single section still
gets the correct impression.

### Glossary discipline

The glossary is **derived from the rendered report**, not written in advance.

1. A term appears in the glossary **only if** it appears in the body of this
   report. No pre-emptive entries.
2. Definitions are general concept explanations — teaching, not claims about
   this code.
3. Entries are sorted alphabetically, case-insensitive, for determinism.
4. If the report body uses no jargon, the glossary section states
   *No technical terms needed explaining in this report.*
5. Terms already explained inline in the body may be omitted from the glossary
   to avoid repeating a definition twice.

### Unrecorded fields in FRESHER

Rule 10 requires `NOT RECORDED` in the TECHNICAL report. In FRESHER, an
unrecorded field may instead be **omitted entirely**, because printing
"NOT RECORDED" six times teaches a learner nothing.

This is an audience adaptation for *fields*, not findings. It never applies to:

- a finding (Rule 5 — omission is never permitted)
- a status, certainty, or relationship
- a test result — if a test result is unrecorded, say so plainly: "no test was
  run for this one", never imply that one passed

Filling an unrecorded field with a guess remains forbidden in both reports.

### FRESHER Output Template

Emit in this exact section order.

```
# Review Report — Plain English

**What this is:** a plain-language version of an automated code review.
Every point below has an ID like `F1.23`, so it can be matched to the same
item in the technical report.

---

## 1. Overall result

<Plain-language stop reason for this stop_reason — verbatim from the table>

Here is the count of everything the review found:

| What | How many |
|------|----------|
| Things found in total | <n> |
| Fixed, and checked twice | <n> |
| Fixed and tests passed, but not re-checked | <n> |
| Changed but tests failed — NOT fixed | <n> |
| Known about, written down, not changed | <n> |
| Left alone by a person's decision | <n> |
| Open questions needing more information | <n> |
| Found in practice files (meant to have mistakes) | <n> |

<If any count in rows 3, 5, 6, or 7 is greater than zero, add:>
Not everything is closed. Section 6 explains what is still open and why.

---

## 2. What was wrong

One block per non-fixture finding, in ID order.

### <ID> — <status phrase>

<Plain explanation of the finding, using the FRESHER verb set for its certainty.
Where the wording is delicate, quote the audit description verbatim:>

> <description verbatim>

<Where a relationship exists, add the relationship phrasing line.>

<For fixture findings: do not list individually here. Emit the fixture framing
block and a per-file count, then point to Section 6 for the IDs.>

---

## 3. Why it matters

| ID | Why it matters |
|----|---------------|

*One row per non-fixture finding, in ID order. Each row uses the FRESHER verb
set for that finding's certainty. Consequences are limited to what the audit
records — no scale, cost, or affected-system claims.*

---

## 4. What the AI changed

One block per finding with a fix applied, in ID order.

### <ID>

```diff
- <fix_before>
+ <fix_after>
```

**What changed, in words:** <plain explanation of the difference>
**Who approved it:** <"the review system, automatically — this fix met all four
safety rules" | "a person reviewed and approved this change">

<For UNVERIFIED findings only — mandatory, immediately after the diff:>
> **This change is not confirmed.** The tests failed after it was made, so we do
> not know whether it is correct. The change is **still in the file** — it was
> not undone automatically. Someone needs to look at it and decide whether to
> keep it or put the old version back.

*If no fixes were applied:* No code was changed in this review.

---

## 5. How we verified it

Two subsections. Findings whose tests passed and findings whose tests failed are
**never listed together.**

### Changes we could confirm

One block per finding with a passing test, in ID order.

### <ID>

| Stage | What happened |
|-------|--------------|
| Before the fix | <plain rendering of test_before> |
| After the fix | <plain rendering of test_after> |
| Other tests | <plain rendering of test_regression> |

<Where a test moved from FAIL to PASS, add:>
**Why this is convincing:** the test failed before the change and passed after
it. If it had passed both times, it would not have proved anything.

<Where a test passed both before and after, add:>
**What this tells us:** the tests passed before and after. That shows the change
did not break anything. It does not by itself prove the change was needed — the
reason for the change is in Section 2.

<Where test data is unrecorded, state plainly:> No test was run for this one.

*If none:* No changes could be confirmed in this review.

### Changes we could NOT confirm

<Mandatory framing, verbatim:>
> The tests **failed** after these changes were made. That means we do not know
> whether they are correct. They are **not** fixed, and they are **not**
> confirmed working. The changes are still in the files and need a person to
> look at them.

One block per `UNVERIFIED` finding, in ID order.

### <ID> — could not be confirmed

| Stage | What happened |
|-------|--------------|
| Before the change | <plain rendering of test_before, or "No test was run before this change"> |
| After the change | **Test FAILED** — <verbatim test_failure_detail, or "the audit does not record which test failed"> |

**What this means:** the change is in the file, but the tests say something is
wrong. Nobody has confirmed whether the change is right or not.

<If run-level test_failure_cause is recorded, state once at the end of this
subsection, verbatim:>
**The review system recorded this as the likely cause:** <test_failure_cause>

<If NOT RECORDED:> The audit does not record which change caused the failure.

<Then, mandatory:>
The review **stopped here**. When a test fails, the review system does not try
any more fixes and does not undo anything by itself. That is deliberate — it
hands the decision to a person rather than guessing.

*If none:* All changes in this review were confirmed by tests.

---

## 6. What remains

### Still open

| ID | Status | Why it is still open |
|----|--------|---------------------|

*Grouped by Status Precedence, then ID order. "Why" states the recorded reason
only.*

### Open questions (we need information)

| ID | What we cannot tell yet | What would answer it |
|----|------------------------|---------------------|

### Practice-file findings

<Fixture framing block, verbatim>

| File | How many | IDs |
|------|----------|-----|

*Files in ascending lexical path order; IDs by the Sort Rule.*

---

## 7. Glossary

| Term | What it means |
|------|--------------|

*Alphabetical. Only terms used in this report.*
```

Before presenting the report, run these checks. All must pass.

| # | Check | On failure |
|---|-------|-----------|
| 1 | Every input finding ID appears in the Traceability Index | Abort — emit the ID Conservation Failure block |
| 2 | Input finding count == Traceability Index row count | Abort — emit the ID Conservation Failure block |
| 3 | No finding's severity differs from the audit | Abort — name the ID and both values |
| 4 | No finding's status differs from the audit | Abort — name the ID and both values |
| 5 | Every recorded relationship is rendered in all three required locations | Abort — name the ID and the missing location |
| 6 | Every relation endpoint resolves to an ID present in the audit | Abort — dangling relation means an incomplete audit |
| 7 | **Renderer-authored** text for `conditional`/`optional`/`unknown` findings is free of definite-language verbs. Verbatim quoted text is **exempt** — see Scope of the contract. | Correct the authored wording only; never edit a quote |
| 8 | `stop_reason_class` matches the Stop Reason Contract | Correct and re-check |
| 9 | Section order matches the Output Template exactly | Correct and re-check |
| 10 | Findings sort numerically by `(iteration, sequence)` | Correct and re-check |
| 11 | Every status group follows the Status Precedence order | Correct and re-check |
| 12 | Every file-grouped section follows the File Ordering Rule (Section 2 excepted) | Correct and re-check |
| 13 | `run_id` and `timestamp` are either verbatim from the audit or `NOT RECORDED` — never inferred | Abort — an inferred timestamp misrepresents the run |

Checks 1–6 and 13 are **hard aborts** — do not present a partial or corrected
report. Emit this instead:

```
## ID Conservation Failure — report not emitted

The rendered report does not faithfully represent the source audit.

Source audit IDs:   <n>  <list>
Rendered IDs:       <n>  <list>
Missing:            <list>
Unexpected:         <list>

Field discrepancies:
  <ID>: <field> — audit says <x>, report says <y>

No report has been produced. A report that silently drops or alters findings is
worse than no report.
```

Checks 7–12 are correctable in place — fix and re-verify before presenting.

### Additional checks — FRESHER only

Applied in addition to checks 1–13 when rendering the FRESHER report.

| # | Check | On failure |
|---|-------|-----------|
| F1 | Every status renders its exact phrase from the Plain-language status table | Correct and re-check |
| F2 | `UNVERIFIED` findings are never described as fixed | Abort — this misrepresents a failed test |
| F3 | `APPLIED-NOT-REVERIFIED` is never rendered with the `RESOLVED` phrase | Abort — erases the `capped` disclosure |
| F4 | `USER-DECLINED` findings are described as still present in the code | Abort — a declined finding must stay visible |
| F5 | `BLOCKED` findings are framed as questions, not defects | Correct and re-check |
| F6 | Every fixture finding carries the fixture framing | Correct and re-check |
| F7 | Stop reason uses its exact phrase; CONVERGED, MAX_ITERATIONS and TEST_FAILURE read differently | Abort — conflating them misleads about completeness |
| F8 | Every glossary term appears in the report body | Remove the unused entry |
| F9 | Glossary is alphabetical, case-insensitive | Correct and re-check |
| F10 | No sentence makes a claim about the reviewed code that is absent from the audit — apply the teaching-boundary test | Abort — this is invention |
| F11 | Every non-fixture finding appears individually in Section 2; every fixture ID appears in Section 6 | Abort — ID conservation failure |
| F12 | No `conditional`, `optional`, or `unknown` finding is rendered with definite language | Correct the authored wording; never edit a quote |
| F13 | No `UNVERIFIED` finding is described anywhere using "fixed", "resolved", "working", "corrected", "sorted", "done", "handled", or "verified" | Abort — a failed change presented as a success |
| F14 | Every `UNVERIFIED` finding carries the "still in the file" warning in Section 4 | Abort — the reader must know the change is live |
| F15 | Section 5 lists passing and failing changes in separate subsections | Abort — mixing them implies the failures were confirmed |
| F16 | No cause of a test failure is stated beyond verbatim `test_failure_detail` / `test_failure_cause` | Abort — diagnosing a failure is analysis, not rendering |
| F17 | Every `UNVERIFIED` finding appears in Sections 2, 4, 5 and 6 | Abort — a skimmed section must not mislead |

F2, F3, F4, F7, F10, F11, and F13–F17 are **hard aborts**. Each corresponds to a
way the simplification could quietly become a lie, which is the specific failure
mode this report is most exposed to.

F13–F17 all guard the same scenario: a change that broke the tests being read as
a change that worked. That is the most damaging thing this report could do, and
it is most damaging to the reader least equipped to notice.

State the outcome of Phase R3 in one line immediately after the report:

```
TECHNICAL:
*Phase R3 self-validation: 13/13 checks passed. <n> IDs in, <n> IDs out,
<n> relations preserved.*

FRESHER:
*Phase R3 self-validation: 13/13 core + 17/17 fresher checks passed.
<n> IDs in, <n> IDs out, <n> relations preserved, certainty not upgraded,
<n> unverified findings rendered as unconfirmed.*
```

### Known upstream dependency — not resolvable in this skill

review-loop's Audit Trail Schema records neither `severity` nor
`check_category`, and records `certainty` not at all:

| Field | Upstream state | Effect on this report |
|-------|---------------|----------------------|
| `severity` | Not in the audit schema; appears only where a review section inlined it (e.g. `CONFIRMED ISSUE — HIGH`) | Renders `NOT RECORDED` for most findings. No severity rollup section is provided, because it would be almost entirely `NOT RECORDED`. |
| `certainty` | Absent entirely | Derived from `type` via the Certainty Map. Deterministic, but derived rather than propagated. |
| `check_category` | Absent entirely | Not required by the TECHNICAL report. **Required by the Phase 3 CLIENT report**, whose impact phrase bank is keyed on it. |

This is a review-loop schema gap, not a renderer gap, and it is deliberately not
worked around here — synthesising any of these three fields would breach Rule 10.

**Blocking dependency:** Phase 3 (CLIENT) cannot be implemented faithfully until
`check_category` is emitted upstream, because the phrase bank has no other key.
Phase 2 (FRESHER) is not blocked.

---

## Failure Modes

| Situation | Required behaviour |
|-----------|-------------------|
| No audit in session | Abort block from Phase R0. Do not offer to review. |
| Audit incomplete | Render with `NOT RECORDED` + INCOMPLETE SOURCE AUDIT banner |
| Field missing for one finding | `NOT RECORDED` for that field only |
| Two findings share an ID | Abort — ID uniqueness is a precondition |
| ID not matching `F<int>.<int>` | Abort — naming is a precondition |
| User asks to "also check X" | Decline: this skill performs no review. Point them at `/review-loop`. |
| User asks for client | State that Phase 3 is not implemented and stop |
| User asks to fix a finding | Decline: this skill applies no edits. Point them at `/review-loop fix`. |
| User asks to "make the fresher report more reassuring" | Decline. Tone is fixed by the status and stop-reason phrase tables precisely so it cannot be softened on request. |
| User asks to omit fixture findings from FRESHER | Decline: aggregation is permitted, omission is not. Offer the aggregated form. |

---

## Closing Reminder

After emitting the report and the Phase R3 line, take no further action.

Do not offer to review code, apply fixes, create files, write reports to disk,
stage, commit, or push. Do not suggest improvements to the reviewed code — that
judgement belongs to the review skills, and this skill has deliberately not read
them.
