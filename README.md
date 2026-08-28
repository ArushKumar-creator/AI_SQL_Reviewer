# AI SQL Reviewer

[![CI](https://github.com/ArushKumar-creator/AI_SQL_Reviewer/actions/workflows/ci.yml/badge.svg)](https://github.com/ArushKumar-creator/AI_SQL_Reviewer/actions/workflows/ci.yml)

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
| **`.claude/skills/`** | Five Claude Code skills. The review logic itself. | Working, exercised on real data |
| **`app.py`, `reviewer.py`** | A Python orchestrator that runs the reviews through the Claude API. | Working — read-only review, tests, reporting |
| **`config.py`, `prompts.py`** | Constants and an early prompt stub. | Placeholder — a few lines total |

**The review logic is written in Markdown, not Python.** Each skill is a
detailed instruction set that a model follows. There are two ways to run them:

- **Inside Claude Code** — type `/review-loop`. Full capability, including the
  interactive fix loop.
- **Via `python app.py review`** — the orchestrator reads the skill definitions,
  sends them to the Claude API alongside each file, and writes reports. Read-only.

The orchestrator is deliberately not an agentic loop. File discovery is
deterministic, so Python reads the skill and the target file and makes one
request per file. Fix mode stays in Claude Code, because its approval gates need
a human to answer them — there is no safe unattended equivalent.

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

11 PySpark tests and 24 orchestrator tests. Expect roughly 70 seconds — each
Spark session starts a JVM. The orchestrator tests alone run in under a second:

```bash
python -m pytest tests/test_reviewer.py -q
```

### Run a review — in Claude Code

Open the repository in Claude Code and type `/review-loop`. Start with read-only
mode; add `fix` once you have read [how it decides what to change](#how-the-fix-loop-decides-what-to-change).

### Run a review — from the command line

```bash
python app.py list                  # what would be reviewed, and by which skill
python app.py review --dry-run      # exactly what would be sent, calling nothing
python app.py review                # review everything (needs an API key)
python app.py review --scope sql    # SQL only
python app.py test                  # the test suite
python app.py all                   # tests, then review
```

`list`, `test`, and `--dry-run` need no credentials. `review` needs
`ANTHROPIC_API_KEY` in the environment, or an `ant auth login` profile:

```bash
export ANTHROPIC_API_KEY='sk-ant-...'
```

> ### ⚠️ The live API path is untested
>
> `python app.py review` has **never been executed against the Claude API.** No
> API credentials were available in the environment where it was built, so the
> request is constructed from the documented SDK surface but has not been
> exercised against a real server.
>
> Everything that does not require credentials **is** tested: 35 passing tests
> covering file discovery, skill routing, fixture classification, request
> construction, and the credential preflight — plus `list`, `test`, and
> `--dry-run` verified working.
>
> Three things specifically unverified, any of which could fail on first run:
>
> - the beta streaming call with refusal fallbacks
>   (`client.beta.messages.stream` with `betas` + `fallbacks`)
> - `output_config={"effort": ...}` acceptance on the installed SDK version
> - prompt-cache hit rates — files sharing a skill *should* re-use the cached
>   prefix; check `cache_read_tokens` in the report index to confirm
>
> **On first use, run one file:** `python app.py review --scope sql`. That is the
> cheapest way to find out whether the request shape is correct.

Reports are written to `reports/<timestamp>/` — one Markdown file per reviewed
file plus an index. That directory is gitignored, since the reports are
regenerable output rather than source.

Useful flags: `--effort` (`low` through `max`, default `high`) trades cost
against depth, and `--dry-run -v` prints the full prompt for each file so you can
see precisely what the model receives.

---

## Repository layout

```
.claude/skills/            The actual project
  sql-review/              Single-file SQL reviewer
  dbt-review/              Single-file dbt model reviewer
  pyspark-review/          Single-file PySpark reviewer
  review-loop/             Orchestration + controlled fix loop
  review-report/           Audit → audience-specific reports

.github/workflows/
  ci.yml                   Tests + review smoke check on every PR

jobs/                      PySpark jobs, each with a main() entry point
  __init__.py                  Package marker, so tests can import jobs.*
  customer_order_summary.py    Production: per-customer order aggregation
  auto_fix_sample.py           Fixture for the auto-fix experiment

models/staging/            dbt models
  stg_orders.sql               Practice file — intentional defects
  schema.yml                   Model and column documentation

tests/
  test_reviewer.py               24 tests for the orchestrator (no Spark, no API)
  pyspark/
    test_customer_order_summary.py   10 tests for the production job
    test_auto_fix_sample.py          1 test for the auto-fix fixture
    sample_bad_job.py                Practice file — intentional defects

sample_Query.sql           Practice file — intentional defects
conftest.py                Shared session-scoped SparkSession fixture

app.py                     CLI entry point — review, list, test, all
reviewer.py                Orchestration: discovery, API calls, reporting
config.py                  Constants (APP_NAME, VERSION, AUTHOR)
prompts.py                 Prompt template stub — superseded by the skills

reports/                   Generated review output (gitignored)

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
| Single Python entry point for the whole workflow | Done — but the live API call is [untested](#️-the-live-api-path-is-untested) |
| Fix mode from the command line | Not planned — the approval gates need a human |
| CI with GitHub Actions | Done — tests and dry-run smoke check on every PR |
| Automated AI review on pull requests | Wired but dormant — needs an org-approved API key in repository secrets |
| A user interface | Not started |
| SQL optimization and rewrite suggestions | Not started |

---

## Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every pull request
into `main`, and can be triggered manually from the Actions tab.

| Step | What it proves |
|------|---------------|
| Set up Python 3.14 and Java 17 | The environment PySpark actually needs |
| `python app.py list` | File discovery and skill routing resolve |
| `python -m pytest tests/test_reviewer.py` | 24 orchestrator tests, under a second — fast failure |
| `python app.py review --dry-run` | Prompt assembly works end to end, no network call |
| `python -m pytest tests/` | Full suite, 35 tests |

Any non-zero exit fails the run. Steps are ordered cheapest-first, so a broken
orchestrator surfaces in seconds rather than after the Spark tests.

**The workflow needs no credentials.** Everything above runs without an
Anthropic API key.

### Adding AI review later

The workflow ends with an AI review step guarded by
`if: env.ANTHROPIC_API_KEY != ''`. It is skipped today. If an
organisation-approved key is added to repository secrets as
`ANTHROPIC_API_KEY`, that step begins running automatically and uploads its
reports as a build artifact — no workflow change required.

It is deliberately `continue-on-error: true`: a review that reports findings has
done its job rather than failed, and those findings are for a human to weigh.
Blocking merges on them would be a separate decision.

Note that `python app.py review --fix` does not exist and is not planned. The fix
loop's approval gates need a human, so there is no honest unattended version.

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
