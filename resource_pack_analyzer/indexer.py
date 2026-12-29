"""Resource-pack indexing coordinator."""

from __future__ import annotations

import json
import logging
import time

from collections.abc import Callable
from pathlib import Path

from .discovery import (
    discover_json_files,
    get_relative_path,
    get_subpack,
)
from .indexing import (
    build_molang_index,
    build_references,
    index_document,
)
from .models import (
    JsonDocument,
    ResourcePackIndex,
)
from .parsers import loads_jsonc
from .resolution import resolve_references

logger = logging.getLogger(__name__)

ProgressCallback = Callable[
    [str, int, int | None],
    None,
]


def parse_document(
    index: ResourcePackIndex,
    path: Path,
) -> JsonDocument | None:
    """Read and parse one resource-pack document."""

    relative_path = get_relative_path(
        index.root,
        path,
    )

    try:
        with path.open(
                "r",
                encoding="utf-8-sig",
        ) as file:
            data = loads_jsonc(file.read())

    except (
            OSError,
            UnicodeDecodeError,
            json.JSONDecodeError,
    ) as exc:
        index.parse_failures += 1

        index.add_issue(
            relative_path,
            str(exc),
        )

        logger.warning(
            "Could not parse %s: %s",
            relative_path,
            exc,
        )

        return None

    document = JsonDocument(
        path=path,
        relative_path=relative_path,
        data=data,
        subpack=get_subpack(relative_path),
    )

    index.add_document(document)

    return document


def _report(
    callback: ProgressCallback | None,
    stage: str,
    current: int = 0,
    total: int | None = None,
) -> None:
    """Send a progress update when a callback is configured."""

    if callback is not None:
        callback(
            stage,
            current,
            total,
        )


def build_index(
    root: Path,
    progress_callback: ProgressCallback | None = None,
    *,
    fallback_index: ResourcePackIndex | None = None,
) -> ResourcePackIndex:
    """
    Build an index for one resource pack.

    Processing stages:

        1. Discover files.
        2. Parse documents.
        3. Extract resource definitions.
        4. Extract references.
        5. Extract Molang expressions.
        6. Resolve references.

    The supplied fallback index is read-only. It is never modified.
    """

    started_at = time.monotonic()

    root = Path(root).expanduser().resolve()

    if not root.is_dir():
        raise NotADirectoryError(root)

    logger.info(
        "Starting index build: %s",
        root,
    )

    index = ResourcePackIndex(
        root=root,
    )

    # ---------------------------------------------------------
    # 1. File discovery
    # ---------------------------------------------------------

    _report(
        progress_callback,
        "Discovering JSON files",
    )

    paths = list(
        discover_json_files(root),
    )

    index.discovered_files = len(paths)

    logger.info(
        "Discovered %d JSON files.",
        len(paths),
    )

    _report(
        progress_callback,
        "Discovery complete",
        len(paths),
        len(paths),
    )

    # ---------------------------------------------------------
    # 2. Parsing and definition indexing
    # ---------------------------------------------------------

    total = len(paths)

    _report(
        progress_callback,
        "Parsing and indexing documents",
        0,
        total,
    )

    for position, path in enumerate(paths, start=1):
        document = parse_document(
            index,
            path,
        )

        if document is not None:
            index_document(
                index,
                document,
            )

        _report(
            progress_callback,
            "Parsing and indexing documents",
            position,
            total,
        )

    # ---------------------------------------------------------
    # 3. Relationship extraction
    # ---------------------------------------------------------

    _report(
        progress_callback,
        "Extracting resource references",
    )

    build_references(index)

    _report(
        progress_callback,
        "Resource reference extraction complete",
        1,
        1,
    )

    # ---------------------------------------------------------
    # 4. Molang extraction
    # ---------------------------------------------------------

    _report(
        progress_callback,
        "Extracting Molang expressions",
    )

    build_molang_index(index)

    _report(
        progress_callback,
        "Molang extraction complete",
        1,
        1,
    )

    # ---------------------------------------------------------
    # 5. Reference resolution
    # ---------------------------------------------------------

    _report(
        progress_callback,
        "Resolving resource references",
    )

    resolve_references(
        index,
        fallback_index,
    )

    _report(
        progress_callback,
        "Reference resolution complete",
        1,
        1,
    )

    # ---------------------------------------------------------
    # Summary
    # ---------------------------------------------------------

    total_definitions = sum(
        index.count(kind)
            for kind in index.definitions
    )

    duration = time.monotonic() - started_at

    logger.info(
        (
            "Index build complete: "
            "discovered=%d, "
            "parsed=%d, "
            "parse_failures=%d, "
            "definitions=%d, "
            "references=%d, "
            "transitions=%d, "
            "molang_uses=%d, "
            "issues=%d, "
            "duration=%.2fs"
        ),
        index.discovered_files,
        len(index.documents),
        index.parse_failures,
        total_definitions,
        len(index.references),
        len(index.transitions),
        len(index.molang_uses),
        len(index.issues),
        duration,
    )

    return index
