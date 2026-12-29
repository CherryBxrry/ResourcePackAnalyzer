"""Resource-reference and subpack resolution."""

from __future__ import annotations

from collections import defaultdict

from .models import (
    AnimationAliasResolution,
    ResourceDefinition,
    ResourcePackIndex,
)


def visible_definitions(
    index: ResourcePackIndex,
    kind: str,
    identifier: str,
    owner: ResourceDefinition,
) -> list[ResourceDefinition]:
    """
    Find definitions visible to an owner within one resource pack.

    A definition in the owner's subpack takes precedence over a
    base-pack definition.

    When the owner has no subpack, only base-pack definitions are
    visible.
    """

    definitions = index.find(
        kind,
        identifier,
    )

    owner_subpack = owner.document.subpack

    if owner_subpack is None:
        return [
            definition
            for definition in definitions
            if definition.document.subpack is None
        ]

    subpack_matches = [
        definition
        for definition in definitions
        if definition.document.subpack == owner_subpack
    ]

    if subpack_matches:
        return subpack_matches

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
    Resolve a definition using local-first, fallback-second precedence.

    A duplicated local definition is not silently replaced by a
    fallback definition.
    """

    local_matches = visible_definitions(
        index,
        kind,
        identifier,
        owner,
    )

    if local_matches:
        return local_matches, "resource_pack"

    if fallback_index is not None:
        fallback_matches = visible_definitions(
            fallback_index,
            kind,
            identifier,
            owner,
        )

        if fallback_matches:
            return fallback_matches, "vanilla"

    return [], None


def _resolve_direct_references(
    index: ResourcePackIndex,
    fallback_index: ResourcePackIndex | None,
) -> None:
    """Resolve ordinary resource references."""

    for reference in index.references:
        reference.resolution_source = None

        if reference.relationship == "state_animation_alias":
            reference.status = "contextual"
            continue

        owner = reference.source

        if reference.relationship == "animation_binding":
            animations, animation_source = find_visible_definitions(
                index,
                fallback_index,
                "animation",
                reference.target_identifier,
                owner,
            )

            controllers, controller_source = find_visible_definitions(
                index,
                fallback_index,
                "animation_controller",
                reference.target_identifier,
                owner,
            )

            if animations and controllers:
                reference.status = "ambiguous"
                continue

            if animations:
                reference.target_kind = "animation"
                reference.resolution_source = animation_source

                reference.status = (
                    "resolved"
                    if len(animations) == 1
                    else "duplicate_target"
                )

            elif controllers:
                reference.target_kind = "animation_controller"
                reference.resolution_source = controller_source

                reference.status = (
                    "resolved"
                    if len(controllers) == 1
                    else "duplicate_target"
                )

            else:
                reference.status = "missing"

            continue

        if reference.target_kind is None:
            continue

        matches, source = find_visible_definitions(
            index,
            fallback_index,
            reference.target_kind,
            reference.target_identifier,
            owner,
        )

        reference.resolution_source = source

        if not matches:
            reference.status = "missing"

        elif len(matches) > 1:
            reference.status = "duplicate_target"

        else:
            reference.status = "resolved"


def _resolve_animation_aliases(
    index: ResourcePackIndex,
    fallback_index: ResourcePackIndex | None,
) -> None:
    """Resolve controller-state aliases for individual owners."""

    index.animation_alias_resolutions.clear()

    # State aliases can originate from either resource pack.
    alias_references = [
        reference
        for source_index in (index, fallback_index)
        if source_index is not None
        for reference in source_index.references
        if reference.relationship == "state_animation_alias"
    ]

    # Build owner/alias lookup once.
    animation_bindings_by_owner_alias = defaultdict(list)

    # Build controller-binding lookup once.
    controller_bindings_by_identifier = defaultdict(list)

    for reference in index.references:
        if reference.relationship != "animation_binding":
            continue

        owner_key = (
            id(reference.source),
            reference.context,
        )

        animation_bindings_by_owner_alias[owner_key].append(
            reference,
        )

        if (
                reference.target_kind == "animation_controller"
                and reference.status in {"resolved", "duplicate_target"}
        ):
            controller_bindings_by_identifier[
                reference.target_identifier
            ].append(reference)

    # ---------------------------------------------------------
    # Resolve each controller-state alias
    # ---------------------------------------------------------

    for alias_reference in alias_references:
        controller = alias_reference.source

        matching_bindings = controller_bindings_by_identifier.get(
            controller.identifier,
            (),
        )

        for controller_binding in matching_bindings:
            owner = controller_binding.source

            visible_controllers, _ = find_visible_definitions(
                index,
                fallback_index,
                "animation_controller",
                controller.identifier,
                owner,
            )

            # Only use the controller definition visible to this owner.
            if not any(
                    definition is controller
                            for definition in visible_controllers
            ):
                continue

            alias_key = (
                id(owner),
                alias_reference.target_identifier,
            )

            alias_bindings = animation_bindings_by_owner_alias.get(
                alias_key,
                (),
            )

            if not alias_bindings:
                index.animation_alias_resolutions.append(
                    AnimationAliasResolution(
                        owner=owner,
                        controller=controller,
                        state_name=alias_reference.context or "",
                        alias=alias_reference.target_identifier,
                        target_identifier=None,
                        target_kind=None,
                        condition=alias_reference.condition,
                        status="missing_alias",
                        json_path=alias_reference.json_path,
                    ),
                )
                continue

            if len(alias_bindings) > 1:
                index.animation_alias_resolutions.append(
                    AnimationAliasResolution(
                        owner=owner,
                        controller=controller,
                        state_name=alias_reference.context or "",
                        alias=alias_reference.target_identifier,
                        target_identifier=None,
                        target_kind=None,
                        condition=alias_reference.condition,
                        status="ambiguous_alias",
                        json_path=alias_reference.json_path,
                    ),
                )
                continue

            binding = alias_bindings[0]

            if binding.status == "resolved":
                status = "resolved"

            elif binding.status == "duplicate_target":
                status = "duplicate_target"

            elif binding.status == "ambiguous":
                status = "ambiguous_target_kind"

            else:
                status = "missing_target"

            index.animation_alias_resolutions.append(
                AnimationAliasResolution(
                    owner=owner,
                    controller=controller,
                    state_name=alias_reference.context or "",
                    alias=alias_reference.target_identifier,
                    target_identifier=binding.target_identifier,
                    target_kind=binding.target_kind,
                    condition=alias_reference.condition,
                    status=status,
                    json_path=alias_reference.json_path,
                ),
            )


def resolve_references(
    index: ResourcePackIndex,
    fallback_index: ResourcePackIndex | None = None,
) -> None:
    """
    Resolve relationships in an index.

    Only references owned by index are mutated.

    References from fallback_index are read-only and are used solely
    to resolve controller-state aliases.
    """

    _resolve_direct_references(
        index,
        fallback_index,
    )

    _resolve_animation_aliases(
        index,
        fallback_index,
    )
