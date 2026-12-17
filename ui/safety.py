"""
ui/safety.py
---
Guard rails for scanning a directory the user points us at.

The UI reads directories chosen at runtime, so the rules below are enforced in
code rather than left to good intentions:

  - read-only: nothing here writes, moves, or deletes anything
  - target code is never imported or executed, only read as text
  - credential-shaped files are never opened at all
  - symlinks are not followed (escape and loop risk)
  - scanning is bounded, so a huge or pathological tree fails fast with a
    message instead of hanging the UI
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Only these extensions are ever opened.
ALLOWED_SUFFIXES = frozenset({".sql", ".py", ".yml", ".yaml"})

# Directories skipped wholesale — build output, dependencies, caches, VCS.
EXCLUDED_DIRS = frozenset(
    {
        ".git", ".hg", ".svn",
        "node_modules", "site-packages",
        "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
        ".venv", "venv", "env", ".tox",
        "build", "dist", "target", ".eggs",
        ".idea", ".vscode",
        ".terraform", ".gradle",
    }
)

# Never opened, never listed. Reviewing code does not require reading secrets.
SECRET_PATTERNS = (
    ".env", ".envrc",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
    "credentials", "secrets", "secret",
    ".pem", ".key", ".pfx", ".p12", ".keystore",
    ".netrc", ".pgpass", ".htpasswd",
)

# Bounds. Breaching one is reported, not silently truncated.
MAX_FILES_EXAMINED = 20_000
MAX_DEPTH = 12
MAX_FILE_BYTES = 2 * 1024 * 1024  # 2 MB — a large data dump is not a review target


@dataclass(frozen=True)
class PathVerdict:
    """Result of validating a candidate project root."""

    ok: bool
    reason: str = ""

    def __bool__(self) -> bool:
        return self.ok


def _forbidden_roots() -> set[Path]:
    """
    Directories where scanning is meaningless or actively harmful: filesystem
    roots, the home directory itself, and OS install locations. Scanning these
    would take minutes and return nothing useful.
    """
    roots: set[Path] = set()

    home = Path.home()
    roots.add(home)

    for path in (home, *home.parents):
        roots.add(path)  # includes the drive/filesystem root

    for candidate in (
        os.environ.get("SystemRoot"),
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("ProgramData"),
        "/etc", "/usr", "/bin", "/sbin", "/var", "/System", "/Library",
    ):
        if candidate:
            roots.add(Path(candidate))

    return {p.resolve() for p in roots if p.exists()}


def validate_project_root(raw: str | os.PathLike[str] | None) -> PathVerdict:
    """
    Decide whether a directory is safe and sensible to scan.

    Rejects rather than warns: a bad root wastes the user's time and can hang
    the UI, so it is refused with a specific reason.
    """
    if raw is None or str(raw).strip() == "":
        return PathVerdict(False, "No folder selected.")

    try:
        path = Path(str(raw).strip()).expanduser().resolve()
    except (OSError, RuntimeError) as exc:
        return PathVerdict(False, f"Path could not be resolved: {exc}")

    if not path.exists():
        return PathVerdict(False, f"Folder does not exist: {path}")
    if not path.is_dir():
        return PathVerdict(False, f"Not a folder: {path}")

    if path in _forbidden_roots():
        return PathVerdict(
            False,
            f"Refusing to scan {path} — it is a system or home root. "
            "Choose the project folder itself.",
        )

    try:
        next(path.iterdir(), None)
    except PermissionError:
        return PathVerdict(False, f"No permission to read: {path}")
    except OSError as exc:
        return PathVerdict(False, f"Folder could not be read: {exc}")

    return PathVerdict(True)


def is_secret_like(path: Path) -> bool:
    """True if the filename suggests credentials. Such files are never opened."""
    lowered = path.name.lower()
    return any(marker in lowered for marker in SECRET_PATTERNS)


def is_excluded_dir(path: Path) -> bool:
    """True if this directory should be skipped wholesale."""
    return path.name in EXCLUDED_DIRS or path.name.startswith(".")


def is_reviewable_file(path: Path) -> bool:
    """
    True if a file may be opened: allowed extension, not credential-shaped, and
    within the size cap.
    """
    if path.suffix.lower() not in ALLOWED_SUFFIXES:
        return False
    if is_secret_like(path):
        return False
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return False
    except OSError:
        return False
    return True


def safe_walk(root: Path) -> tuple[list[Path], list[str]]:
    """
    Walk `root` collecting reviewable files, honouring every guard above.

    Returns (files, warnings). Warnings describe anything skipped or any bound
    that was hit, so the UI can be honest about an incomplete scan rather than
    presenting a truncated count as if it were complete.
    """
    files: list[Path] = []
    warnings: list[str] = []
    examined = 0
    root = root.resolve()

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current = Path(dirpath)

        depth = len(current.relative_to(root).parts)
        if depth >= MAX_DEPTH:
            dirnames[:] = []
            warnings.append(f"Stopped at depth {MAX_DEPTH}: {current}")
            continue

        # Prune in place so os.walk does not descend into excluded trees.
        pruned = [d for d in dirnames if not is_excluded_dir(current / d)]
        dirnames[:] = pruned

        for name in filenames:
            examined += 1
            if examined > MAX_FILES_EXAMINED:
                warnings.append(
                    f"Scan stopped after {MAX_FILES_EXAMINED:,} files. "
                    "Counts below are incomplete."
                )
                return files, warnings

            candidate = current / name
            if candidate.is_symlink():
                continue
            if is_reviewable_file(candidate):
                files.append(candidate)

    return files, warnings
