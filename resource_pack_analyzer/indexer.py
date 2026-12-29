import json
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .discovery import (
    discover_json_files,
    get_relative_path,
    get_subpack,
)
from .models import (
    JsonDocument,
    ParseIssue,
    ResourceDefinition,
    ResourcePackIndex,
)
from .parsers.jsonc import loads_jsonc
from .references import build_references

logger = logging.getLogger(__name__)


def add_definition(
    index: ResourcePackIndex,
    document: JsonDocument,
    kind: str,
    identifier: Any,
    data: Any,
    json_path: tuple[str | int, ...],
) -> None:
    """Validate and register an individual resource definition."""

    if not isinstance(identifier, str) or not identifier.strip():
        index.issues.append(
            ParseIssue(
                path=document.relative_path,
                message=f"Invalid identifier for resource kind {kind!r}.",
            ),
        )
        return

    if not isinstance(data, dict):
        index.issues.append(
            ParseIssue(
                path=document.relative_path,
                message=f"Definition {identifier!r} is not a JSON object.",
            ),
        )
        return

    definition = ResourceDefinition(
        kind=kind,
        identifier=identifier,
        document=document,
        json_path=json_path,
        data=data,
    )

    index.add_definition(definition)


def index_geometry(
    index: ResourcePackIndex,
    document: JsonDocument,
) -> None:
    """Index geometry definitions in both legacy and modern formats."""

    # ---------------------------------------------------------
    # Modern geometry format
    # ---------------------------------------------------------

    geometry = document.data.get("minecraft:geometry")

    if geometry is not None:
        if not isinstance(geometry, list):
            index.issues.append(
                ParseIssue(
                    path=document.relative_path,
                    message="'minecraft:geometry' must be an array.",
                ),
            )
        else:
            for position, definition in enumerate(geometry):
                if not isinstance(definition, dict):
                    index.issues.append(
                        ParseIssue(
                            path=document.relative_path,
                            message=(
                                f"Geometry entry {position} "
                                "is not an object."
                            ),
                        ),
                    )
                    continue

                description = definition.get("description")

                if not isinstance(description, dict):
                    index.issues.append(
                        ParseIssue(
                            path=document.relative_path,
                            message=(
                                f"Geometry entry {position} "
                                "has no valid description."
                            ),
                        ),
                    )
                    continue

                add_definition(
                    index=index,
                    document=document,
                    kind="geometry",
                    identifier=description.get("identifier"),
                    data=definition,
                    json_path=("minecraft:geometry", position),
                )

    # ---------------------------------------------------------
    # Legacy geometry format
    # ---------------------------------------------------------

    for identifier, definition in document.data.items():
        if not isinstance(identifier, str):
            continue

        if not identifier.startswith("geometry."):
            continue

        if not isinstance(definition, dict):
            index.issues.append(
                ParseIssue(
                    path=document.relative_path,
                    message=(
                        f"Legacy geometry {identifier!r} "
                        "must be an object."
                    ),
                ),
            )
            continue

        add_definition(
            index=index,
            document=document,
            kind="geometry",
            identifier=identifier,
            data=definition,
            json_path=(identifier,),
        )


def index_client_definitions(
    index: ResourcePackIndex,
    document: JsonDocument,
) -> None:
    """Index entities and attachables."""

    resource_types = {
        "minecraft:client_entity": "entity",
        "minecraft:attachable": "attachable",
    }

    for wrapper, kind in resource_types.items():
        resource = document.data.get(wrapper)

        if resource is None:
            continue

        if not isinstance(resource, dict):
            index.issues.append(
                ParseIssue(
                    path=document.relative_path,
                    message=f"{wrapper!r} must be an object.",
                ),
            )
            continue

        description = resource.get("description")

        if not isinstance(description, dict):
            index.issues.append(
                ParseIssue(
                    path=document.relative_path,
                    message=f"{wrapper!r} has no valid description.",
                ),
            )
            continue

        add_definition(
            index=index,
            document=document,
            kind=kind,
            identifier=description.get("identifier"),
            data=description,
            json_path=(wrapper, "description"),
        )


def index_named_resources(
    index: ResourcePackIndex,
    document: JsonDocument,
) -> None:
    """Index resources stored in named top-level dictionaries."""

    resource_types = {
        "animations": "animation",
        "animation_controllers": "animation_controller",
        "render_controllers": "render_controller",
    }

    for container_name, kind in resource_types.items():
        resources = document.data.get(container_name)

        if resources is None:
            continue

        if not isinstance(resources, dict):
            index.issues.append(
                ParseIssue(
                    path=document.relative_path,
                    message=f"{container_name!r} must be an object.",
                ),
            )
            continue

        for identifier, definition in resources.items():
            add_definition(
                index=index,
                document=document,
                kind=kind,
                identifier=identifier,
                data=definition,
                json_path=(container_name, identifier),
            )


def parse_document(
    index: ResourcePackIndex,
    path: Path,
) -> JsonDocument | None:
    """Read and parse an individual JSON document."""

    relative_path = get_relative_path(index.root, path)

    try:
        # utf-8-sig handles an optional UTF-8 BOM.
        with open(path, "r", encoding="utf-8-sig") as file:
            data = loads_jsonc(file.read())

    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        index.parse_failures += 1

        index.issues.append(
            ParseIssue(
                path=relative_path,
                message=str(exc),
            ),
        )
        return None

    document = JsonDocument(
        path=path,
        relative_path=relative_path,
        data=data,
        subpack=get_subpack(relative_path),
    )

    index.documents.append(document)

    return document


def build_index(
    root: Path,
    progress_callback: Callable[
                           [str, int, int | None],
                           None,
                       ] | None = None,
    *,
    fallback_index: ResourcePackIndex | None = None,
) -> ResourcePackIndex:
    """
    Discover, parse and index all supported resources.

    This operation is read-only. It never modifies the resource pack.

    The optional progress callback receives:
        stage: Current processing stage.
        current: Number of completed items.
        total: Total number of items, if known.
    """

    started_at = time.monotonic()

    root = root.expanduser().resolve()

    logger.info(
        "Starting index build for resource pack: %s",
        root,
    )

    if not root.is_dir():
        raise NotADirectoryError(root)

    def report(
        stage: str,
        current: int = 0,
        total: int | None = None,
    ) -> None:
        if progress_callback is not None:
            progress_callback(stage, current, total)

    index = ResourcePackIndex(root=root)

    # ---------------------------------------------------------
    # Discovery
    # ---------------------------------------------------------

    report("Discovering JSON files")

    paths = []

    for path in discover_json_files(root):
        paths.append(path)

        report(
            "Discovering JSON files",
            len(paths),
            None,
        )

    index.discovered_files = len(paths)

    logger.info(
        "Discovered %d JSON files.",
        index.discovered_files,
    )

    report(
        "Discovery complete",
        len(paths),
        len(paths),
    )

    # ---------------------------------------------------------
    # Parsing and indexing
    # ---------------------------------------------------------

    total = len(paths)

    report("Parsing and indexing", 0, total)

    for position, path in enumerate(paths, start=1):
        document = parse_document(index, path)

        if document is not None and isinstance(document.data, dict):
            index_geometry(index, document)
            index_client_definitions(index, document)
            index_named_resources(index, document)

        report(
            "Parsing and indexing",
            position,
            total,
        )

    # ---------------------------------------------------------
    # Reference construction
    # ---------------------------------------------------------

    report("Building references")

    build_references(
        index,
        fallback_index=fallback_index,
        progress_callback=progress_callback,
    )

    report("Reference construction complete", 1, 1)

    total_definitions = sum(
        index.count(kind)
            for kind in index.definitions
    )

    logger.info(
        (
            "Index build complete: "
            "discovered=%d, "
            "parsed=%d, "
            "parse_failures=%d, "
            "definitions=%d, "
            "references=%d, "
            "transitions=%d, "
            "molang_expressions=%d, "
            "issues=%d"
        ),
        index.discovered_files,
        len(index.documents),
        index.parse_failures,
        total_definitions,
        len(index.references),
        len(index.transitions),
        len(index.molang_uses),
        len(index.issues),
    )

    logger.info(
        "Index build duration: %.2f seconds.",
        time.monotonic() - started_at,
    )

    return index
