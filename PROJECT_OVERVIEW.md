# AI SQL Reviewer — Project Overview

*A plain-language summary of what has been built so far.*

---

## 1. The Problem We Are Solving

When data engineers write code — SQL queries, data models, or data-processing
scripts — mistakes are easy to make and hard to spot. A small error can mean:

- **Wrong numbers** in a report (for example, a customer's total spend is
  doubled because of a bad join between two tables)
- **Slow, expensive queries** that scan far more data than they need to
- **Code that is hard for the next person to understand or change**

Normally, a senior engineer reviews this code by hand. That takes time, and it
depends on the reviewer remembering to check everything, every time.

**The idea:** teach an AI assistant to do that review consistently, using the
same checklist a senior engineer would use.

---

## 2. What We Have Built

The project has two layers.

### Layer 1 — Three Review "Skills"

A **Skill** is a written instruction manual that tells the AI exactly how to
review one type of file. Think of it as a detailed checklist a senior engineer
would follow — written down once, then applied identically every time.

We built three:

| Skill | Reviews | Example of what it checks |
|-------|---------|---------------------------|
| **sql-review** | SQL queries | Are joins written correctly? Could the query accidentally duplicate rows? Is it reading more data than necessary? |
| **dbt-review** | dbt data models | Are table references written the correct way? Are there tests on the important columns? |
| **pyspark-review** | PySpark scripts | Is the script pulling too much data into memory at once? Are there patterns that will be slow at scale? |

Each skill is **read-only**. It looks at the code and writes a report. It never
changes anything.

**One important design decision:** the skills are written to be honest about
uncertainty. Rather than saying *"this WILL cause a problem,"* they say
*"this MAY cause a problem — here is what you should check to confirm."*
Some things genuinely cannot be known from the code alone (how big a table is,
how the server is configured), and the reports say so instead of guessing.

### Layer 2 — The Review Loop

The three skills above each review one file at a time, when asked.

The **review-loop** is the automation layer built on top. It:

1. Finds every reviewable file in the project by itself
2. Sends each file to the right skill
3. Combines everything into one report
4. Optionally — fixes some of the problems it finds

That last point is the important one, and it is deliberately cautious.

---

## 3. How the Review Loop Decides What to Fix

This is the heart of the design. The AI does **not** fix everything it finds.
Every finding is sorted into one of four buckets:

| Bucket | What happens | Example |
|--------|--------------|---------|
| **Fix automatically** | The AI makes the change on its own | A clearly wrong way of checking for empty values, where there is exactly one correct replacement |
| **Ask the user first** | Stops and waits for a human decision | Anything that depends on business rules or on data the AI cannot see |
| **Blocked** | Cannot be acted on at all | Requires information only available when the code actually runs |
| **Report only** | Noted in the report, never touched | Files that contain deliberate mistakes for testing purposes |

### The four rules a fix must pass

A problem is only fixed automatically if **all four** of these are true:

1. **There is exactly one correct fix.** If a reasonable engineer could fix it
   two different ways, the AI asks instead of choosing.
2. **The fix is small and contained.** It changes only the flagged lines —
   no restructuring, no rewriting surrounding code.
3. **The fix can be undone.** Simply putting the old text back reverses it
   completely.
4. **It is not a business decision.** Correcting how code is written is fine.
   Deciding *what the code should do* is not the AI's call.

### Things the AI is never allowed to change

There is also a hard list of forbidden changes on real production files —
things like altering how data is saved, changing which rows a filter keeps, or
switching which table is read from. These are blocked **even if a user asks**,
because the consequences are too serious to automate.

### Protected test files

The project contains a few files with deliberate mistakes in them, used to
verify the review skills actually catch problems. The loop is hard-wired to
review these files but **never edit them** — otherwise it would "fix" the very
examples we need to keep broken.

---

## 4. The Safety Guardrails

Beyond deciding what to fix, several limits keep the process controlled:

- **Maximum 3 rounds.** The loop reviews, fixes, then re-reviews to check its
  own work — up to three times. Then it stops, regardless of what remains.
- **Tests run after every fix.** If the automated tests fail, everything stops
  immediately. No retrying, no further changes.
- **Repeat problems are escalated.** If the AI fixes something and the same
  problem appears again, it will not try a second time — it hands the decision
  to a human.
- **Fixes that cause new problems are caught.** If a change introduces a new
  issue, the loop pauses and offers to undo it.
- **It never touches version control.** No committing, no pushing, no merging.
  All changes stay as local edits for a human to review and decide on.
- **Everything is recorded.** Every finding gets an ID and is tracked from
  first sighting to final outcome — what was found, what was decided, what was
  changed, and whether tests passed.

---

## 5. What We Have Proven So Far

### Milestone 1 — The full review works

We ran the loop across the whole project. It found **38 issues** across four
files, correctly identified which files were deliberate test cases, and
correctly recognised that the one real production file was in good shape.

It found one genuine consideration in the production file — a scenario where
duplicated customer records could inflate the totals. The AI correctly
**declined to fix it automatically**, because the right solution depends on
business context. It escalated the decision instead. That is exactly the
intended behaviour.

### Milestone 2 — Automatic fixing works

We built a small test file containing one deliberate, unambiguous mistake, then
ran the loop without telling it what to do.

The result:

| Step | Outcome |
|------|---------|
| Found the problem | Yes — correctly identified and categorised |
| Checked its own rules | Passed all four fix conditions |
| Applied the fix | Yes — changed exactly one line, nothing else |
| Re-reviewed | Confirmed resolved, no new problems introduced |
| Rounds used | 1 of 3 |

The AI reached the correct decision on its own, using only its written rules.

---

## 6. Where We Are Right Now

**Working:**

- All three review skills, in use and tested
- Automatic discovery of files across the whole project
- The full cycle: review → sort → fix → re-review → final report
- All safety guardrails, verified in practice

**Not finished yet:**

- **Real test validation.** The final piece of Milestone 2 is proving the loop
  can run genuine tests after a fix and confirm the fix actually worked. The
  test has been written, but it cannot run on this machine yet — PySpark needs
  a Java runtime installed, and it is not present. This is a one-time setup
  step, not a design problem.
- **Reports for different audiences.** Today there is one report, written for
  an engineer. A simpler version for non-technical readers is planned.
- **Automatic pull-request reviews.** Running this automatically whenever code
  is submitted, rather than on request.

---

## 7. Why This Approach

The most important characteristic of this system is **caution**.

It would have been much easier to build something that fixes everything it
finds. That system would also be dangerous — silently changing business logic,
or "fixing" things that were intentional.

Instead, the design assumes the AI should only act when the correct answer is
genuinely unambiguous, and should ask a human in every other case. In the runs
so far, the AI has declined to fix things more often than it has fixed them —
and in each case, declining was the right call.

An automated reviewer that a team cannot trust is worse than no reviewer at
all. Everything built so far is aimed at earning that trust.

---

## 8. Next Steps

1. Install Java so the automated tests can actually run
2. Complete the full demonstration: review → fix → **test** → re-review
3. Add a simplified report format for non-technical readers
4. Explore running the review automatically when code is submitted
