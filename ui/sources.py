"""
ui/sources.py
---
Where a project comes from.

The design that keeps GitHub and Databricks from becoming a redesign later:
**every source materialises the project as a local directory tree.** Sources
differ only in how they produce that path. Everything downstream — detection,
scanning, review, reporting — takes a `Path` and is completely unaware of
origin.

    LocalDirectorySource   returns the chosen folder            cleanup: no-op
    GitHubSource     (later) shallow clone into a temp folder    cleanup: delete
    DatabricksSource (later) export workspace files to temp      cleanup: delete

Two consequences worth stating:

  - Authentication lives inside a source class and nowhere else, which is why
    this milestone ships with no auth code and adding it later does not ripple.
  - Remote sources will be read-only too: clone and read, never push. The
    existing safety model stays intact by construction.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from . import safety


@dataclass(frozen=True)
class MaterialisedProject:
    """A project available as a local directory, whatever its origin."""

    root: Path
    label: str
    origin: str            # "local" | "github" | "databricks"
    is_temporary: bool     # True when cleanup() must remove root


@runtime_checkable
class ProjectSource(Protocol):
    """Anything that can produce a project as a local directory."""

    id: str
    label: str
    available: bool

    def materialise(self) -> MaterialisedProject: ...
    def cleanup(self) -> None: ...


class LocalDirectorySource:
    """A folder already on this machine. Nothing is copied or moved."""

    id = "local"
    label = "Local folder"
    available = True

    def __init__(self, path: str | Path) -> None:
        verdict = safety.validate_project_root(path)
        if not verdict:
            raise ValueError(verdict.reason)
        self._root = Path(str(path)).expanduser().resolve()

    def materialise(self) -> MaterialisedProject:
        return MaterialisedProject(
            root=self._root,
            label=self._root.name or str(self._root),
            origin="local",
            is_temporary=False,
        )

    def cleanup(self) -> None:
        """Nothing to clean: the folder is the user's, and was never copied."""
        return None


@dataclass(frozen=True)
class PlannedSource:
    """
    A source that is designed but not implemented.

    Listed in the UI as disabled so the extension path is visible rather than
    implied, and so nobody wires credentials in ahead of a decision about them.
    """

    id: str
    label: str
    note: str
    available: bool = False


PLANNED_SOURCES: tuple[PlannedSource, ...] = (
    PlannedSource(
        id="github",
        label="GitHub repository",
        note="Shallow-clones a repo to a temporary folder, then scans it like any local project. "
             "Needs a decision on credentials first.",
    ),
    PlannedSource(
        id="databricks",
        label="Databricks workspace",
        note="Exports workspace or Repos files to a temporary folder, then scans them. "
             "Needs workspace credentials.",
    ),
)
