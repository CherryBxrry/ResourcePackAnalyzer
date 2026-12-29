"""Resource definition extraction."""

from __future__ import annotations

from typing import Any

from ..models import (
    JsonDocument,
    ResourceDefinition,
    ResourcePackIndex,
)


def add_definition(
    index: ResourcePackIndex,
    document: JsonDocument,
    kind: str,
    identifier: Any,
    data: Any,
    json_path: tuple[str | int, ...],
) -> ResourceDefinition | None:
    """
    Validate and register a resource definition.

    Invalid definitions are recorded as indexing issues.

    Returns the new definition when successful.
    """

    if not isinstance(identifier, str) or not identifier.strip():
        index.add_issue(
            document.relative_path,
            f"Invalid identifier for resource kind {kind!r}.",
        )
        return None

    if not isinstance(data, dict):
        index.add_issue(
            document.relative_path,
            f"Definition {identifier!r} is not a JSON object.",
        )
        return None

    definition = ResourceDefinition(
        kind=kind,
        identifier=identifier,
        document=document,
        json_path=json_path,
        data=data,
    )

    index.add_definition(definition)

    return definition


def _index_geometry(
    index: ResourcePackIndex,
    document: JsonDocument,
) -> None:
    """Index modern and legacy geometry definitions."""

    root_data = document.data

    # ---------------------------------------------------------
    # Modern geometry format
    # ---------------------------------------------------------

    geometry = root_data.get("minecraft:geometry")

    if geometry is not None:
        if not isinstance(geometry, list):
            index.add_issue(
                document.relative_path,
                "'minecraft:geometry' must be an array.",
            )

        else:
            for position, definition in enumerate(geometry):
                if not isinstance(definition, dict):
                    index.add_issue(
                        document.relative_path,
                        f"Geometry entry {position} is not an object.",
                    )
                    continue

                description = definition.get("description")

                if not isinstance(description, dict):
                    index.add_issue(
                        document.relative_path,
                        (
                            f"Geometry entry {position} "
                            "has no valid description."
                        ),
                    )
                    continue

                add_definition(
                    index=index,
                    document=document,
                    kind="geometry",
                    identifier=description.get("identifier"),
                    data=definition,
                    json_path=(
                        "minecraft:geometry",
                        position,
                    ),
                )

    # ---------------------------------------------------------
    # Legacy geometry format
    # ---------------------------------------------------------

    for identifier, definition in root_data.items():
        if not isinstance(identifier, str):
            continue

        if not identifier.startswith("geometry."):
            continue

        add_definition(
            index=index,
            document=document,
            kind="geometry",
            identifier=identifier,
            data=definition,
            json_path=(identifier,),
        )


def _index_client_definitions(
    index: ResourcePackIndex,
    document: JsonDocument,
) -> None:
    """Index client entities and attachables."""

    resource_types = (
        ("minecraft:client_entity", "entity"),
        ("minecraft:attachable", "attachable"),
    )

    for wrapper, kind in resource_types:
        resource = document.data.get(wrapper)

        if resource is None:
            continue

        if not isinstance(resource, dict):
            index.add_issue(
                document.relative_path,
                f"{wrapper!r} must be an object.",
            )
            continue

        description = resource.get("description")

        if not isinstance(description, dict):
            index.add_issue(
                document.relative_path,
                f"{wrapper!r} has no valid description.",
            )
            continue

        add_definition(
            index=index,
            document=document,
            kind=kind,
            identifier=description.get("identifier"),
            data=description,
            json_path=(
                wrapper,
                "description",
            ),
        )


def _index_named_resources(
    index: ResourcePackIndex,
    document: JsonDocument,
) -> None:
    """Index resources stored in named top-level dictionaries."""

    resource_types = (
        ("animations", "animation"),
        ("animation_controllers", "animation_controller"),
        ("render_controllers", "render_controller"),
    )

    for container_name, kind in resource_types:
        resources = document.data.get(container_name)

        if resources is None:
            continue

        if not isinstance(resources, dict):
            index.add_issue(
                document.relative_path,
                f"{container_name!r} must be an object.",
            )
            continue

        for identifier, definition in resources.items():
            add_definition(
                index=index,
                document=document,
                kind=kind,
                identifier=identifier,
                data=definition,
                json_path=(
                    container_name,
                    identifier,
                ),
            )


def index_document(
    index: ResourcePackIndex,
    document: JsonDocument,
) -> None:
    """
    Extract all supported definitions from one parsed document.

    Documents with a non-object root are valid JSON, but currently
    do not contain supported resource definitions.
    """

    if not isinstance(document.data, dict):
        return

    _index_geometry(
        index,
        document,
    )

    _index_client_definitions(
        index,
        document,
    )

    _index_named_resources(
        index,
        document,
    )
