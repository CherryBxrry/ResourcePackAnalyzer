import os
from pathlib import Path
from collections.abc import Iterator

IGNORED_DIRECTORIES = {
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


def discover_json_files(root: Path) -> Iterator[Path]:
    """
    Recursively discover JSON files in a resource pack.

    Subpacks are included.

    Returns files in deterministic alphabetical order.
    """

    if not root.is_dir():
        raise NotADirectoryError(root)

    for current, directories, filenames in os.walk(
            root,
            topdown=True,
            followlinks=False,
    ):
        # Prevent scanning development environments and repositories.
        directories[:] = sorted(
            directory
                for directory in directories
                if directory.casefold() not in IGNORED_DIRECTORIES
        )

        for filename in sorted(filenames):
            if Path(filename).suffix.casefold() != ".json":
                continue

            yield Path(current) / filename


def get_relative_path(root: Path, path: Path) -> str:
    """Return a normalised relative path using forward slashes."""

    return path.relative_to(root).as_posix()


def get_subpack(relative_path: str) -> str | None:
    """
    Identify the subpack associated with a file.

    Example:
        subpacks/SP1/models/entity/example.json

    Returns:
        SP1
    """

    parts = Path(relative_path).parts

    for index, part in enumerate(parts[:-1]):
        if part.casefold() == "subpacks":
            return parts[index + 1]

    return None
