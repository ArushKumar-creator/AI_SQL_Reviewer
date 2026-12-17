"""
ui/detection.py
---
Work out which technologies a project actually uses, and route each file to the
review skill that covers it.

Detection is evidence-based and reports its evidence. "dbt detected" means a
`dbt_project.yml` was found, not that a `models/` folder exists — plenty of
projects have a folder called models and no dbt. Where the signal is weaker
than a real marker, that is stated rather than rounded up.

Nothing here opens a file that ui.safety would refuse, and nothing is imported
or executed from the target project — Python files are read as text only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import safety

# Signals that a .py file is PySpark rather than plain Python.
#
# Deliberately narrow, and narrowed further after a false positive: an earlier
# version matched the bare word `SparkSession`, which flagged this very module
# because that string appears in the pattern list below. A file that merely
# mentions Spark is not a Spark job. Every marker here is either an import or a
# call, so it cannot be satisfied by prose, a comment, or a pattern definition.
PYSPARK_MARKERS = (
    re.compile(r"^\s*from\s+pyspark[.\s]", re.MULTILINE),
    re.compile(r"^\s*import\s+pyspark\b", re.MULTILINE),
    re.compile(r"\bSparkSession\s*\.\s*builder"),
    # Databricks notebooks get `spark` injected with no import.
    re.compile(r"\bspark\s*\.\s*(read|sql|table|createDataFrame|conf)\b"),
)

# Fixture heuristics. Unlike this repository's own review-loop skill — which
# names its fixtures explicitly — an external project cannot be known, so these
# are guesses and are labelled as such everywhere they surface.
FIXTURE_HINTS = (
    "sample_", "_sample", "fixture", "practice",
    "example_", "_example", "demo_", "_demo", "playground",
    "scratch", "sandbox",
)


@dataclass
class DetectedFile:
    """One reviewable file, with its routing decision."""

    path: Path
    root: Path
    technology: str          # "sql" | "dbt" | "pyspark"
    skill: str               # sql-review | dbt-review | pyspark-review
    is_fixture_guess: bool
    is_test_harness: bool
    companion: Path | None = None

    @property
    def rel(self) -> str:
        try:
            return self.path.relative_to(self.root).as_posix()
        except ValueError:
            return self.path.as_posix()

    @property
    def size_kb(self) -> float:
        try:
            return round(self.path.stat().st_size / 1024, 1)
        except OSError:
            return 0.0


@dataclass
class ProjectProfile:
    """Everything detected about a project, ready to render."""

    root: Path
    files: list[DetectedFile] = field(default_factory=list)
    # Detected, but not review targets. Test files are the harness, not the
    # subject — the same rule the review-loop skill applies to this repository.
    harness: list[DetectedFile] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    # Technology evidence
    has_dbt_project: bool = False
    dbt_project_file: Path | None = None
    dbt_model_paths: list[str] = field(default_factory=list)
    has_dbt_like_models: bool = False
    declares_pyspark: bool = False
    pyspark_requirement_source: Path | None = None

    @property
    def name(self) -> str:
        return self.root.name or str(self.root)

    def of(self, technology: str) -> list[DetectedFile]:
        return [f for f in self.files if f.technology == technology]

    def counts(self) -> dict[str, int]:
        return {
            "sql": len(self.of("sql")),
            "dbt": len(self.of("dbt")),
            "pyspark": len(self.of("pyspark")),
            "total": len(self.files),
            "fixtures": sum(1 for f in self.files if f.is_fixture_guess),
            "harness": len(self.harness),
        }

    def technologies(self) -> list[tuple[str, str, str]]:
        """
        (label, status, evidence) per technology, for display.

        Status is one of "yes", "likely", "no" — never overstated.
        """
        counts = self.counts()
        rows: list[tuple[str, str, str]] = []

        if counts["sql"]:
            rows.append(("SQL", "yes", f"{counts['sql']} .sql file(s) outside dbt model paths"))
        else:
            rows.append(("SQL", "no", "No standalone .sql files found"))

        if self.has_dbt_project:
            where = self.dbt_project_file.name if self.dbt_project_file else "dbt_project.yml"
            paths = ", ".join(self.dbt_model_paths) or "models"
            rows.append(("dbt", "yes", f"{where} found; model paths: {paths}"))
        elif self.has_dbt_like_models:
            rows.append(
                ("dbt", "likely", "models/ folder with .sql files, but no dbt_project.yml")
            )
        else:
            rows.append(("dbt", "no", "No dbt_project.yml and no models/ folder"))

        if counts["pyspark"]:
            evidence = f"{counts['pyspark']} file(s) importing pyspark or using SparkSession"
            if self.declares_pyspark and self.pyspark_requirement_source:
                evidence += f"; declared in {self.pyspark_requirement_source.name}"
            rows.append(("PySpark", "yes", evidence))
        elif self.declares_pyspark:
            rows.append(("PySpark", "likely", "pyspark declared as a dependency, but no usage found"))
        else:
            rows.append(("PySpark", "no", "No pyspark imports or SparkSession usage"))

        return rows


def _read_text(path: Path) -> str:
    """Read a file as text, tolerating encoding problems. Never imports it."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _looks_like_pyspark(path: Path) -> bool:
    text = _read_text(path)
    return any(marker.search(text) for marker in PYSPARK_MARKERS)


def _is_fixture_guess(rel: str) -> bool:
    lowered = rel.lower()
    return any(hint in lowered for hint in FIXTURE_HINTS)


def _is_test_harness(path: Path, rel: str) -> bool:
    """
    Test files are the harness, not review subjects — the same rule the
    review-loop skill applies to this repository.
    """
    name = path.name.lower()
    if name in ("conftest.py",):
        return True
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    return rel.lower().startswith("tests/") and name.startswith("test")


def _find_dbt_project(root: Path) -> tuple[Path | None, list[str]]:
    """
    Locate dbt_project.yml and extract its model paths.

    Parsed with a light regex rather than a YAML dependency: we need one key,
    and a malformed manifest should degrade to the default rather than raise.
    """
    for candidate in (root / "dbt_project.yml", root / "dbt_project.yaml"):
        if candidate.is_file():
            text = _read_text(candidate)
            paths: list[str] = []
            match = re.search(r"^model-paths\s*:\s*\[(.*?)\]", text, re.MULTILINE)
            if match:
                paths = [p.strip().strip("\"'") for p in match.group(1).split(",") if p.strip()]
            else:
                block = re.search(
                    r"^model-paths\s*:\s*\n((?:\s*-\s*.+\n?)+)", text, re.MULTILINE
                )
                if block:
                    paths = [
                        line.strip().lstrip("-").strip().strip("\"'")
                        for line in block.group(1).splitlines()
                        if line.strip()
                    ]
            return candidate, paths or ["models"]
    return None, []


def _find_companion_yaml(sql_path: Path) -> Path | None:
    """A schema.yml describing a dbt model, in its folder or the parent."""
    for directory in (sql_path.parent, sql_path.parent.parent):
        for name in ("schema.yml", "schema.yaml", "_schema.yml"):
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


def _declares_pyspark(root: Path) -> tuple[bool, Path | None]:
    """Check dependency manifests for a pyspark declaration."""
    for name in ("requirements.txt", "pyproject.toml", "setup.py", "Pipfile", "environment.yml"):
        manifest = root / name
        if manifest.is_file() and "pyspark" in _read_text(manifest).lower():
            return True, manifest
    return False, None


def profile_project(root: Path) -> ProjectProfile:
    """
    Scan a project and classify every reviewable file.

    Routing rules, in order:
      1. .sql under a dbt model path (or models/ when dbt is likely) -> dbt-review
      2. any other .sql                                              -> sql-review
      3. .py with PySpark markers                                    -> pyspark-review
      4. .py without PySpark markers                                 -> not reviewed
         (no skill covers generic Python; claiming otherwise would produce
         confident nonsense)
    """
    root = root.resolve()
    profile = ProjectProfile(root=root)

    files, warnings = safety.safe_walk(root)
    profile.warnings = warnings

    dbt_file, model_paths = _find_dbt_project(root)
    profile.has_dbt_project = dbt_file is not None
    profile.dbt_project_file = dbt_file
    profile.dbt_model_paths = model_paths

    profile.has_dbt_like_models = (root / "models").is_dir() and any(
        f.suffix.lower() == ".sql" and "models" in f.relative_to(root).parts
        for f in files
        if _safe_relative(f, root)
    )

    profile.declares_pyspark, profile.pyspark_requirement_source = _declares_pyspark(root)

    effective_model_paths = model_paths if profile.has_dbt_project else (
        ["models"] if profile.has_dbt_like_models else []
    )

    for path in sorted(files):
        if not _safe_relative(path, root):
            continue
        rel = path.relative_to(root).as_posix()
        parts = path.relative_to(root).parts
        suffix = path.suffix.lower()

        if suffix in (".yml", ".yaml"):
            continue  # Read as companions, never reviewed alone.

        if suffix == ".sql":
            in_dbt = any(mp.strip("/") in parts for mp in effective_model_paths)
            if in_dbt:
                detected = DetectedFile(
                    path=path, root=root, technology="dbt", skill="dbt-review",
                    is_fixture_guess=_is_fixture_guess(rel),
                    is_test_harness=False,
                    companion=_find_companion_yaml(path),
                )
            else:
                detected = DetectedFile(
                    path=path, root=root, technology="sql", skill="sql-review",
                    is_fixture_guess=_is_fixture_guess(rel),
                    is_test_harness=False,
                )
            profile.files.append(detected)
            continue

        if suffix == ".py":
            if not _looks_like_pyspark(path):
                continue
            detected = DetectedFile(
                path=path, root=root, technology="pyspark", skill="pyspark-review",
                is_fixture_guess=_is_fixture_guess(rel),
                is_test_harness=_is_test_harness(path, rel),
            )
            # Harness files are reported but never reviewed. Sending conftest.py
            # or a test module to the PySpark reviewer produces findings about
            # the test scaffolding rather than the code under test.
            if detected.is_test_harness:
                profile.harness.append(detected)
            else:
                profile.files.append(detected)

    return profile


def _safe_relative(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False
