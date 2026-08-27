"""
reviewer.py
---
Orchestration layer for the AI SQL Reviewer.

Discovers reviewable files, routes each one to the matching review skill
definition under .claude/skills/, and runs the review through the Claude API.

Design notes:
  - This is deliberately NOT an agentic tool loop. File discovery is fully
    deterministic (the same glob patterns the review-loop skill specifies), so
    Python reads both the skill definition and the target file and sends them
    in a single request. There is nothing for a model-driven loop to explore,
    and a loop would add cost, latency, and non-determinism for no benefit.
  - Discovery and fixture rules are kept identical to the review-loop skill on
    purpose. If they drift, the Python path and the Claude Code path would
    disagree about what to review, which is worse than either being wrong
    alone. Change both together.
  - Read-only. This module never writes to a reviewed file. Fix mode stays in
    Claude Code, where a human can answer the approval gates the fix loop
    depends on.

Credentials:
  Resolved by the SDK from the environment (ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN,
  or an `ant auth login` profile). No key is ever read from, or written to, a
  file in this repository.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
SKILLS_DIR = REPO_ROOT / ".claude" / "skills"
REPORTS_DIR = REPO_ROOT / "reports"

MODEL = "claude-opus-5"
MAX_TOKENS = 64_000
DEFAULT_EFFORT = "high"

# Server-side refusal fallback. A safety classifier declining a review request is
# unlikely but not impossible, and without a fallback the request simply stops.
FALLBACK_BETA = "server-side-fallback-2026-06-01"
FALLBACK_MODEL = "claude-opus-4-8"

# Files that intentionally contain defects. Findings in them are correct and
# expected; reports must label them so they are never read as real defects.
# Mirrors the review-loop skill's fixture list exactly.
NAMED_FIXTURES = frozenset(
    {
        "sample_Query.sql",
        "models/staging/stg_orders.sql",
        "tests/pyspark/sample_bad_job.py",
    }
)

# Never reviewed, even when a glob matches. Mirrors the skill's skip list.
SKIP_NAMES = frozenset(
    {"conftest.py", "app.py", "config.py", "prompts.py", "reviewer.py", "__init__.py"}
)


@dataclass(frozen=True)
class Target:
    """One file to review, with everything needed to review it."""

    path: Path
    skill: str
    is_fixture: bool
    companion: Path | None = None

    @property
    def rel(self) -> str:
        """Repo-relative path with forward slashes, for stable output."""
        return self.path.relative_to(REPO_ROOT).as_posix()

    @property
    def label(self) -> str:
        """One-line description for progress output."""
        suffix = "  [fixture]" if self.is_fixture else ""
        return f"{self.rel} -> {self.skill}{suffix}"


CREDENTIALS_HELP = (
    "No Anthropic credentials found.\n\n"
    "Set one of the following, then retry:\n"
    "  PowerShell:  $env:ANTHROPIC_API_KEY = 'sk-ant-...'\n"
    "  bash:        export ANTHROPIC_API_KEY='sk-ant-...'\n"
    "  or run:      ant auth login\n\n"
    "To inspect what would be sent without needing credentials:\n"
    "  python app.py review --dry-run"
)


def credentials_available() -> bool:
    """
    True if the SDK will be able to resolve a credential.

    Mirrors the SDK's resolution order: explicit env vars, Workload Identity
    Federation, then an `ant auth login` profile on disk. Checked up front
    because the SDK raises a bare TypeError at request time when nothing
    resolves — not an AuthenticationError — so it escapes normal API error
    handling and surfaces as a traceback.
    """
    for name in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_IDENTITY_TOKEN",
        "ANTHROPIC_IDENTITY_TOKEN_FILE",
    ):
        if os.environ.get(name):
            return True

    profile_dir = Path.home() / ".config" / "anthropic"
    return profile_dir.is_dir() and any(profile_dir.iterdir())


@dataclass
class ReviewResult:
    """Outcome of reviewing one target."""

    target: Target
    report: str
    stop_reason: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


# -- Discovery -----------------------------------------------------------------


def _is_fixture(rel: str) -> bool:
    """Fixture if named explicitly, or matching tests/pyspark/sample_*.py."""
    if rel in NAMED_FIXTURES:
        return True
    return rel.startswith("tests/pyspark/sample_") and rel.endswith(".py")


def _find_companion_yaml(sql_path: Path) -> Path | None:
    """Locate a schema.yml describing a dbt model, in its directory or parent."""
    for directory in (sql_path.parent, sql_path.parent.parent):
        for name in ("schema.yml", "schema.yaml"):
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


def discover(scope: str = "all") -> list[Target]:
    """
    Find every reviewable file, in the review-loop skill's fixed processing
    order: SQL (root) -> dbt models -> PySpark jobs -> PySpark fixtures.

    The order is fixed so that two runs over an unchanged repository produce
    comparable reports.
    """
    targets: list[Target] = []

    def add(path: Path, skill: str, companion: Path | None = None) -> None:
        if path.name in SKIP_NAMES:
            return
        rel = path.relative_to(REPO_ROOT).as_posix()
        targets.append(Target(path, skill, _is_fixture(rel), companion))

    if scope in ("all", "sql"):
        # Root-level only — subdirectories belong to dbt.
        for path in sorted(REPO_ROOT.glob("*.sql")):
            add(path, "sql-review")

    if scope in ("all", "dbt"):
        for path in sorted((REPO_ROOT / "models").rglob("*.sql")):
            add(path, "dbt-review", _find_companion_yaml(path))

    if scope in ("all", "pyspark"):
        for path in sorted((REPO_ROOT / "jobs").glob("*.py")):
            add(path, "pyspark-review")
        for path in sorted((REPO_ROOT / "tests" / "pyspark").glob("sample_*.py")):
            add(path, "pyspark-review")

    return targets


def load_skill(skill: str) -> str:
    """Read a skill definition. Raises if absent — a missing skill is fatal."""
    path = SKILLS_DIR / skill / "SKILL.md"
    if not path.is_file():
        raise FileNotFoundError(f"Skill definition not found: {path}")
    return path.read_text(encoding="utf-8")


# -- Request construction ------------------------------------------------------


def build_user_message(target: Target) -> str:
    """
    Assemble the review request for one file.

    The fixture notice is included when applicable so the model labels those
    findings correctly, matching the review-loop skill's behaviour.
    """
    parts = [f"Review this file: `{target.rel}`"]

    if target.is_fixture:
        parts.append(
            "> FIXTURE — this file contains intentional defects by design.\n"
            "> Findings below are expected and do not represent production "
            "code quality.\n"
            "> Report them accurately; do not suppress them."
        )

    parts.append(f"--- BEGIN {target.rel} ---\n{target.path.read_text(encoding='utf-8')}\n--- END {target.rel} ---")

    if target.companion is not None:
        companion_rel = target.companion.relative_to(REPO_ROOT).as_posix()
        parts.append(
            f"Companion YAML found at `{companion_rel}`:\n"
            f"--- BEGIN {companion_rel} ---\n"
            f"{target.companion.read_text(encoding='utf-8')}\n"
            f"--- END {companion_rel} ---"
        )
    elif target.skill == "dbt-review":
        parts.append(
            "No companion `schema.yml` was found for this model. Treat the "
            "absence as a documentation gap; do not invent its contents."
        )

    parts.append(
        "Apply your full checklist and produce your standard report format. "
        "Do not modify any file."
    )
    return "\n\n".join(parts)


def build_request(target: Target, skill_text: str, effort: str) -> dict:
    """
    Build the API request payload.

    The skill definition goes in `system` with a cache breakpoint. Skill text is
    large (10–46 KB) and identical across every file of the same type, so with
    discovery ordered by type, consecutive files hit the cache instead of
    re-paying for the prefix.
    """
    return {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "system": [
            {
                "type": "text",
                "text": skill_text,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": effort},
        "messages": [{"role": "user", "content": build_user_message(target)}],
        "betas": [FALLBACK_BETA],
        "fallbacks": [{"model": FALLBACK_MODEL}],
    }


# -- Review execution ----------------------------------------------------------


def review_file(client, target: Target, skill_text: str, effort: str) -> ReviewResult:
    """
    Review one file. Streams because max_tokens is large enough that a
    non-streaming request risks an HTTP timeout.

    Any API failure is captured on the result rather than raised, so one bad
    file does not abandon the rest of the run.
    """
    import anthropic

    request = build_request(target, skill_text, effort)

    try:
        with client.beta.messages.stream(**request) as stream:
            message = stream.get_final_message()
    except anthropic.NotFoundError as exc:
        return ReviewResult(target, "", error=f"Model or endpoint not found: {exc}")
    except anthropic.AuthenticationError:
        return ReviewResult(
            target,
            "",
            error="Authentication failed. Set ANTHROPIC_API_KEY or run `ant auth login`.",
        )
    except anthropic.RateLimitError as exc:
        retry_after = exc.response.headers.get("retry-after", "unknown")
        return ReviewResult(target, "", error=f"Rate limited. Retry after {retry_after}s.")
    except anthropic.APIStatusError as exc:
        return ReviewResult(target, "", error=f"API error {exc.status_code}: {exc.message}")
    except anthropic.APIConnectionError as exc:
        return ReviewResult(target, "", error=f"Connection error: {exc}")
    except TypeError as exc:
        # The SDK raises a bare TypeError when no credential resolves. The
        # preflight in review() should catch this first; this is a backstop for
        # callers using review_file() directly.
        return ReviewResult(target, "", error=f"Client configuration error: {exc}")

    if message.stop_reason == "refusal":
        details = getattr(message, "stop_details", None)
        category = getattr(details, "category", None) if details else None
        return ReviewResult(
            target,
            "",
            stop_reason="refusal",
            error=f"Request was declined by a safety classifier (category: {category}).",
        )

    text = "\n".join(block.text for block in message.content if block.type == "text")
    usage = message.usage

    return ReviewResult(
        target=target,
        report=text,
        stop_reason=message.stop_reason,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
    )


def review(scope: str = "all", effort: str = DEFAULT_EFFORT) -> list[ReviewResult]:
    """
    Review every file in scope. Skills are loaded once each, not per file.

    Raises RuntimeError if no credential is available, before any file is read
    or any request attempted — five identical auth failures are less useful than
    one clear message.
    """
    import anthropic

    if not credentials_available():
        raise RuntimeError(CREDENTIALS_HELP)

    client = anthropic.Anthropic()
    targets = discover(scope)
    skill_cache: dict[str, str] = {}
    results: list[ReviewResult] = []

    for index, target in enumerate(targets, start=1):
        if target.skill not in skill_cache:
            skill_cache[target.skill] = load_skill(target.skill)

        print(f"[{index}/{len(targets)}] {target.label}", flush=True)
        result = review_file(client, target, skill_cache[target.skill], effort)

        if result.ok:
            cached = f", {result.cache_read_tokens} cached" if result.cache_read_tokens else ""
            print(
                f"    done — {result.input_tokens} in, "
                f"{result.output_tokens} out{cached}",
                flush=True,
            )
        else:
            print(f"    FAILED — {result.error}", flush=True)

        results.append(result)

    return results


# -- Tests ---------------------------------------------------------------------


def java_available() -> bool:
    """
    PySpark needs a JVM. Checked up front because the failure mode otherwise is
    JAVA_GATEWAY_EXITED at fixture setup, which does not explain itself.
    """
    if os.environ.get("JAVA_HOME"):
        return True
    try:
        subprocess.run(
            ["java", "-version"], capture_output=True, check=True, timeout=30
        )
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def run_tests(paths: tuple[str, ...] = ("tests",)) -> tuple[int, str]:
    """
    Run pytest over the whole suite. Returns (exit_code, combined_output).

    Covers both the PySpark job tests and this module's own tests — the
    orchestrator deciding what gets reviewed is worth testing too.
    """
    if not java_available():
        return 1, (
            "Java not found. PySpark requires a JVM (Java 17 or 21).\n"
            "Install with:\n"
            "  winget install --id EclipseAdoptium.Temurin.17.JDK --exact --source winget\n"
            "Then open a new shell so PATH and JAVA_HOME are picked up."
        )

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *paths, "-q"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    return proc.returncode, (proc.stdout + proc.stderr)


# -- Reports -------------------------------------------------------------------


def write_reports(results: list[ReviewResult]) -> Path:
    """
    Write one Markdown file per review plus an index, under a timestamped
    directory. Returns the directory.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    out_dir = REPORTS_DIR / stamp
    out_dir.mkdir(parents=True, exist_ok=True)

    index = [
        "# Review Run",
        "",
        f"**Run:** {stamp}",
        f"**Model:** {MODEL}",
        f"**Files reviewed:** {len(results)}",
        "",
        "| # | File | Skill | Fixture | Result |",
        "|---|------|-------|---------|--------|",
    ]

    for number, result in enumerate(results, start=1):
        target = result.target
        slug = target.rel.replace("/", "__").replace(".", "_")
        filename = f"{number:02d}_{slug}.md"

        if result.ok:
            body = f"# {target.rel}\n\n*Skill: {target.skill}*\n\n{result.report}\n"
            status = "ok"
        else:
            body = f"# {target.rel}\n\n*Skill: {target.skill}*\n\n**FAILED:** {result.error}\n"
            status = f"FAILED — {result.error}"

        (out_dir / filename).write_text(body, encoding="utf-8")
        index.append(
            f"| {number} | [`{target.rel}`]({filename}) | {target.skill} | "
            f"{'yes' if target.is_fixture else 'no'} | {status} |"
        )

    failures = sum(1 for r in results if not r.ok)
    total_in = sum(r.input_tokens for r in results)
    total_out = sum(r.output_tokens for r in results)
    total_cached = sum(r.cache_read_tokens for r in results)

    index += [
        "",
        f"**Failures:** {failures}",
        f"**Tokens:** {total_in} in, {total_out} out, {total_cached} read from cache",
    ]

    (out_dir / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    return out_dir
