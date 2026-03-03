from __future__ import annotations

import os
from pathlib import Path

IGNORED_DIRS = {
    ".git",
    ".idea",
    ".vscode",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "target",
    "build",
    "dist",
    "out",
}

REPO_MARKERS = {
    ".git",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "settings.gradle",
    "settings.gradle.kts",
    "pyproject.toml",
    "requirements.txt",
    "setup.py",
    "setup.cfg",
}

CONNECT_HINT_SUFFIXES = {".json", ".properties", ".yaml", ".yml"}


def _has_connector_marker(path: Path) -> bool:
    try:
        for child in path.iterdir():
            if not child.is_file():
                continue
            if child.suffix.lower() not in CONNECT_HINT_SUFFIXES:
                continue
            if "connector" in child.name.lower() or "connect" in child.name.lower():
                return True
            try:
                text = child.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if "connector.class" in text or "tasks.max" in text:
                return True
    except OSError:
        return False
    return False


def _is_repo_root(path: Path) -> bool:
    try:
        names = {child.name for child in path.iterdir()}
    except OSError:
        return False
    if names.intersection(REPO_MARKERS):
        return True
    return _has_connector_marker(path)


def discover_repositories(scan_root: Path, recursive: bool = True) -> list[Path]:
    scan_root = scan_root.resolve()
    if not scan_root.exists():
        raise FileNotFoundError(f"Scan root does not exist: {scan_root}")

    discovered: list[Path] = []

    for current_root, dirnames, _filenames in os.walk(scan_root):
        current_path = Path(current_root)
        dirnames[:] = [name for name in dirnames if name not in IGNORED_DIRS]

        if _is_repo_root(current_path):
            discovered.append(current_path)
            if recursive:
                dirnames[:] = []
            continue

        if not recursive and current_path != scan_root:
            dirnames[:] = []

    if not discovered and _is_repo_root(scan_root):
        discovered.append(scan_root)

    return sorted(set(discovered))
