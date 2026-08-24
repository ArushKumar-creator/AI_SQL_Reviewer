# AI SQL Reviewer

An AI code reviewer for data engineering work — SQL queries, dbt models, and
PySpark jobs — built as a set of [Claude Code](https://claude.com/claude-code)
skills.

The idea: a senior engineer's review checklist normally lives in their head,
which makes reviews slow, inconsistent, and impossible to hand over. This
project writes that checklist down in detail and gives it to an AI assistant, so
the same review runs the same way every time.

> **This is a learning project.** It is not a packaged tool and there is nothing
> to `pip install`. See [What this repository actually is](#what-this-repository-actually-is)
> before you go looking for an application.

---

## What this repository actually is

Two things, of very unequal weight:

| | What it is | State |
|---|---|---|
| **`.claude/skills/`** | Five Claude Code skills. This is the substance of the project. | Working, exercised on real data |
| **`app.py`, `config.py`, `prompts.py`** | A Python entry point that prints a constant and a prompt string. | Placeholder — a few lines total |

The review logic is written in Markdown, not Python. Claude Code reads a skill's
instructions and follows them. There is no Python code that performs a review,
and the Python files do not call the skills. Consolidating them into a real
orchestrator is [on the roadmap](#roadmap), not done.

The rest of the repository is code *to be reviewed*: one production PySpark job,
some deliberately broken practice files, and tests.

---

## The five skills

Invoke these from inside Claude Code, in this repository.

### Single-file reviewers

| Skill | Reviews | Examples of what it checks |
|-------|---------|---------------------------|
| `/sql-review` | SQL files | JOIN correctness, row multiplication, NULL handling, `SELECT *`, functions on filter columns, partition pruning |
| `/dbt-review` | dbt models | `ref()`/`source()` usage, layer naming, incremental config, merge-key tests, YAML documentation |
| `/pyspark-review` | PySpark scripts | Unbounded `collect()`/`toPandas()`, pointless `cache()`, join fan-out, Python UDFs with built-in equivalents, Delta write modes |

All three are read-only. They produce a findings report and change nothing.

Each finding is labelled with its confidence, and that labelling is the point:

- `CONFIRMED ISSUE` — demonstrably wrong from the code alone
- `POTENTIAL ISSUE` — depends on data, configuration, or scale not visible here
- `RECOMMENDATION` — correct as written; a better approach exists
- `PROJECT CONVENTION` — violates a rule stated in [CLAUDE.md](CLAUDE.md)
- `VALIDATION NEEDED` — cannot be judged without runtime information

The skills are written to say "this may prevent partition pruning — check the
execution plan" rather than "this causes a full table scan", because the second
claim usually cannot be made from source code. A reviewer that overstates its
confidence gets ignored.

### Orchestration

**`/review-loop`** — finds every reviewable file itself, routes each to the right
skill, and produces one consolidated report.

```bash
/review-loop              # read-only, everything
/review-loop sql          # read-only, SQL only
/review-loop fix          # review → fix → test → re-review → audit
```

`fix` mode runs up to three iterations of: review, sort findings, apply safe
fixes, run the tests, review again to check its own work, and write an audit
trail. It stops on `CONVERGED` (nothing left to do), `MAX_ITERATIONS` (ran out of
rounds — not the same thing), or `TEST_FAILURE` (hard stop, no retry).

**`/review-report`** — turns a completed audit into a report for a specific
reader.

```bash
/review-report technical  # for engineers: diffs, line numbers, routing rules
/review-report fresher    # for juniors: plain language, glossary, teaching
```

It performs no review of its own. It reads the audit and nothing else — not even
the files the audit describes — so it is structurally unable to form a new
opinion. Every statement traces back to a finding ID.

---

## How the fix loop decides what to change

This is the part worth understanding before running `fix` mode.

A finding is only fixed automatically when **all four** of these hold:

1. **Determinism** — exactly one correct fix exists. Two reasonable approaches
   means it asks instead of choosing.
2. **Boundedness** — the change touches only the flagged lines. No
   restructuring, no new imports, no schema knowledge.
3. **Reversibility** — restoring the original text undoes it completely.
4. **Non-business-logic** — a mechanical translation. Correcting *how* code is
   written is in scope; deciding *what it should do* never is.

Everything else is escalated for a human decision.

**Nine changes are refused on production files even if you approve them**,
because the consequences are too large to automate: altering a write mode,
adding or removing partitioning, changing a join type, removing or changing a
filter, dropping a `groupBy` column, deleting a function, adding a driver-side
`collect()`, or changing a table name.

**Practice files are protected by a hard gate** checked before every write. The
repository deliberately contains files with mistakes in them, to verify the
reviewers actually notice problems. The loop reviews them and reports honestly,
but is structurally prevented from editing them — otherwise it would "fix" the
examples that make the tests meaningful.

**It never touches Git.** No staging, no commits, no pushes, no merges. Changes
land as local file edits for you to inspect. Tests run after every fix pass, and
a failure is a hard stop with no retry — the changes stay in the files, clearly
marked as unverified, for a human to resolve.

---

## Quick start

### Prerequisites

- **Python 3.9+** — developed against 3.14
- **Java 17 or 21** — required by PySpark 4.x. Without a JVM every test fails at
  setup with `JAVA_GATEWAY_EXITED`, because PySpark is a wrapper around a Java
  process rather than a reimplementation.
- **Claude Code** — the skills only run inside it

```bash
# Install Java (Windows)
winget install --id EclipseAdoptium.Temurin.17.JDK --exact --source winget

# Python dependencies
pip install -r requirements.txt
```

### Run the tests

```bash
python -m pytest tests/pyspark/ -v
```

11 tests, all passing. Expect roughly 90 seconds — each session starts a JVM.

### Run a review

Open the repository in Claude Code and type `/review-loop`. Start with read-only
mode; add `fix` once you have read [how it decides what to change](#how-the-fix-loop-decides-what-to-change).

### Run the placeholder app

```bash
python app.py
```

Prints the application name and a prompt string. That is genuinely all it does
today.

---

## Repository layout

```
.claude/skills/            The actual project
  sql-review/              Single-file SQL reviewer
  dbt-review/              Single-file dbt model reviewer
  pyspark-review/          Single-file PySpark reviewer
  review-loop/             Orchestration + controlled fix loop
  review-report/           Audit → audience-specific reports

jobs/                      PySpark jobs, each with a main() entry point
  __init__.py                  Package marker, so tests can import jobs.*
  customer_order_summary.py    Production: per-customer order aggregation
  auto_fix_sample.py           Fixture for the auto-fix experiment

models/staging/            dbt models
  stg_orders.sql               Practice file — intentional defects
  schema.yml                   Model and column documentation

tests/pyspark/
  test_customer_order_summary.py   10 tests for the production job
  test_auto_fix_sample.py          1 test for the auto-fix fixture
  sample_bad_job.py                Practice file — intentional defects

sample_Query.sql           Practice file — intentional defects
conftest.py                Shared session-scoped SparkSession fixture

app.py / config.py         Placeholder entry point and constants
prompts.py                 Prompt template stub

CLAUDE.md                  Engineering conventions and safety rules
PROJECT_OVERVIEW.md        Plain-language explanation of the whole project
presentation.html          18-slide deck with speaker notes
```

### Practice files

Four files contain deliberate mistakes: `sample_Query.sql`,
`models/staging/stg_orders.sql`, `tests/pyspark/sample_bad_job.py`, and
`jobs/auto_fix_sample.py`. They exist so the reviewers can be checked against
known problems. Findings in them are correct and expected, and reports label
them as practice findings so they are never confused with real defects.

`jobs/auto_fix_sample.py` is committed in its **post-fix** state — the loop
already corrected it. Restoring `col("customer_id") == None` at line 32 re-arms
that experiment.

---

## What has been validated

Not just written — run, with results checked:

- **Full-repository review.** 42 findings across 5 files. Practice files
  correctly separated from production code. The one real risk found in the
  production job was correctly *refused* for auto-fix and escalated, because the
  right answer depended on business context.
- **Auto-fix, end to end.** A planted `col("x") == None` defect was found,
  gated against the four conditions, corrected to `.isNull()`, and its test moved
  from `assert 0 == 2` to passing. The loop was never told what fix to apply.
- **Self-correction.** The loop detected that one of its own fixes had left a
  comment stale, flagged it as fix-induced, and paused for a decision.
- **Failure reporting.** A synthetic failing-test audit was rendered to confirm a
  broken change is never reported as a success — including stating that the
  change is still in the file, since the loop stops rather than reverting.

---

## Roadmap

| | Status |
|---|---|
| Three single-file review skills | Done |
| Orchestrated review across the repository | Done |
| Controlled auto-fix with tests and audit trail | Done |
| Technical and fresher reports | Done |
| Client (non-technical) report | Blocked — needs a `check_category` field the audit does not yet record |
| Single Python entry point for the whole workflow | Not started |
| Automated review on pull requests | Not started |
| CI with GitHub Actions | Not started |
| A user interface | Not started |
| SQL optimization and rewrite suggestions | Not started |

---

## Contributing

Read [CLAUDE.md](CLAUDE.md) first — it holds the SQL, dbt, PySpark, Databricks,
and Git conventions this repository is reviewed against, plus its safety rules.

Work on a feature branch off `main`, and open a pull request rather than merging
directly.

---

## Further reading

- **[PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md)** — the same story in plain
  language, for a non-specialist reader
- **[presentation.html](presentation.html)** — an 18-slide deck with speaker
  notes; open it in a browser, arrow keys to navigate, `N` for notes
