from .models import ResourceDefinition, ResourcePackIndex


def _visible_definitions(
    index: ResourcePackIndex,
    kind: str,
    identifier: str,
    owner: ResourceDefinition,
) -> list[ResourceDefinition]:
    """Return definitions visible to an owner within one pack."""

    definitions = index.find(kind, identifier)
    owner_subpack = owner.document.subpack

    if owner_subpack is None:
        return [
            definition
            for definition in definitions
            if definition.document.subpack is None
        ]

    subpack_definitions = [
        definition
        for definition in definitions
        if definition.document.subpack == owner_subpack
    ]

    if subpack_definitions:
        return subpack_definitions

    return [
        definition
        for definition in definitions
        if definition.document.subpack is None
    ]


def find_visible_definitions(
    index: ResourcePackIndex,
    fallback_index: ResourcePackIndex | None,
    kind: str,
    identifier: str,
    owner: ResourceDefinition,
) -> tuple[list[ResourceDefinition], str | None]:
    """
    Resolve an identifier using add-on-first, vanilla-second precedence.

    An existing but duplicated add-on definition is not silently replaced
    by a vanilla definition. The add-on's visible definitions take priority.
    """

    local_matches = _visible_definitions(
        index,
        kind,
        identifier,
        owner,
    )

    if local_matches:
        return local_matches, "resource_pack"

    if fallback_index is not None:
        vanilla_matches = _visible_definitions(
            fallback_index,
            kind,
            identifier,
            owner,
        )

        if vanilla_matches:
            return vanilla_matches, "vanilla"

    return [], None
