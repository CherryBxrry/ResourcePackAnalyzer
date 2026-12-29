"""Resource-pack filesystem discovery."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

IGNORED_DIRECTORIES = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".idea",
        ".vscode",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
    }
)


def discover_json_files(root: Path) -> Iterator[Path]:
    """
    Recursively discover JSON files in a resource pack.

    Subpacks are included.

    Results are produced in deterministic alphabetical order.
    """

    root = Path(root).expanduser().resolve()

    if not root.is_dir():
        raise NotADirectoryError(root)

    for current, directories, filenames in os.walk(
        root,
        topdown=True,
        followlinks=False,
    ):
        directories[:] = sorted(
            directory
            for directory in directories
            if directory.casefold() not in IGNORED_DIRECTORIES
        )

        for filename in sorted(filenames, key=str.casefold):
            if Path(filename).suffix.casefold() != ".json":
                continue

            yield Path(current) / filename


def get_relative_path(
    root: Path,
    path: Path,
) -> str:
    """
    Return a resource-pack-relative path.

    Both paths are resolved first to normalise Windows path aliases.
    Forward slashes are used regardless of the host operating system.
    """

    root = Path(root).expanduser().resolve()
    path = Path(path).expanduser().resolve()

    return path.relative_to(root).as_posix()


def get_subpack(relative_path: str) -> str | None:
    """
    Identify the subpack associated with a resource path.

    Example:
        subpacks/SP1/models/entity/example.json

    Returns:
        SP1
    """

    parts = Path(relative_path).parts

    for position, part in enumerate(parts[:-1]):
        if part.casefold() == "subpacks":
            return parts[position + 1]

    return None
