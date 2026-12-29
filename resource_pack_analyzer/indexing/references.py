"""Resource relationship extraction."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ..models import (
    AnimationAliasResolution,
    ResourceDefinition,
    ResourcePackIndex,
    ResourceReference,
    StateTransition,
)


def add_reference(
    index: ResourcePackIndex,
    source: ResourceDefinition,
    target_identifier: str,
    relationship: str,
    *,
    target_kind: str | None = None,
    context: str | None = None,
    condition: str | None = None,
    json_path: tuple[str | int, ...] | None = None,
) -> None:
    """Register a resource relationship."""

    if not target_identifier:
        return

    index.references.append(
        ResourceReference(
            source=source,
            target_identifier=target_identifier,
            relationship=relationship,
            target_kind=target_kind,
            context=context,
            condition=condition,
            json_path=json_path,
        ),
    )


def iter_condition_entries(
    value: Any,
    path: tuple[str | int, ...] = (),
) -> Iterator[tuple[str, str, tuple[str | int, ...]]]:
    """
    Extract animation aliases, optional conditions and source paths.

    Supported forms:

        "walk"

        {"walk": "query.is_moving"}

        [{"walk": "query.is_moving"}]

        {
            "animation": "walk",
            "condition": "query.is_on_ground"
        }
    """

    if isinstance(value, str):
        yield value, "", path
        return

    if isinstance(value, list):
        for position, item in enumerate(value):
            yield from iter_condition_entries(
                item,
                path + (position,),
            )

        return

    if not isinstance(value, dict):
        return

    animation = value.get("animation")

    if isinstance(animation, str):
        condition = value.get("condition")

        yield (
            animation,
            condition if isinstance(condition, str) else "",
            path + ("condition",),
        )

        return

    for alias, condition in value.items():
        if alias in {"animation", "condition"}:
            continue

        if isinstance(condition, str):
            yield (
                alias,
                condition,
                path + (alias,),
            )

        elif condition is None:
            yield (
                alias,
                "",
                path + (alias,),
            )


def iter_conditional_resource_ids(
    value: Any,
    path: tuple[str | int, ...] = (),
) -> Iterator[tuple[str, str | None, tuple[str | int, ...]]]:
    """
    Extract resource identifiers and their optional conditions.

    Supports strings, lists and alias-to-condition dictionaries.
    """

    if isinstance(value, str):
        yield value, None, path
        return

    if isinstance(value, list):
        for position, item in enumerate(value):
            yield from iter_conditional_resource_ids(
                item,
                path + (position,),
            )

        return

    if not isinstance(value, dict):
        return

    for identifier, condition in value.items():
        if identifier in {"animation", "condition"}:
            continue

        yield (
            identifier,
            condition if isinstance(condition, str) else None,
            path + (identifier,),
        )


def extract_entity_references(
    index: ResourcePackIndex,
    entity: ResourceDefinition,
) -> None:
    """Extract geometry, animation and render-controller bindings."""

    description = entity.data
    base_path = entity.json_path

    # ---------------------------------------------------------
    # Geometry bindings
    # ---------------------------------------------------------

    geometries = description.get("geometry", {})

    if isinstance(geometries, dict):
        for alias, identifier in geometries.items():
            if not isinstance(identifier, str):
                continue

            add_reference(
                index,
                entity,
                identifier,
                "geometry_binding",
                target_kind="geometry",
                context=alias,
                json_path=base_path + ("geometry", alias),
            )

    # ---------------------------------------------------------
    # Animation bindings
    # ---------------------------------------------------------

    animations = description.get("animations", {})

    if isinstance(animations, dict):
        for alias, identifier in animations.items():
            if not isinstance(identifier, str):
                continue

            add_reference(
                index,
                entity,
                identifier,
                "animation_binding",
                context=alias,
                json_path=base_path + ("animations", alias),
            )

    # ---------------------------------------------------------
    # Render-controller bindings
    # ---------------------------------------------------------

    render_controllers = description.get(
        "render_controllers",
        [],
    )

    for identifier, condition, relative_path in (
            iter_conditional_resource_ids(
                render_controllers,
                ("render_controllers",),
            )
    ):
        add_reference(
            index,
            entity,
            identifier,
            "render_controller_binding",
            target_kind="render_controller",
            condition=condition,
            json_path=base_path + relative_path,
        )


def extract_controller_references(
    index: ResourcePackIndex,
    controller: ResourceDefinition,
) -> None:
    """
    Extract animation-controller transitions and state aliases.

    Render-controller geometry expressions are Molang expressions,
    not resource bindings, and are handled by the Molang indexer.
    """

    if controller.kind != "animation_controller":
        return

    states = controller.data.get("states")

    if not isinstance(states, dict):
        return

    for state_name, state_data in states.items():
        if not isinstance(state_data, dict):
            continue

        # -----------------------------------------------------
        # State transitions
        # -----------------------------------------------------

        transitions = state_data.get("transitions", [])

        if isinstance(transitions, list):
            for position, transition in enumerate(transitions):
                if not isinstance(transition, dict):
                    continue

                for target_state, condition in transition.items():
                    if not isinstance(condition, str):
                        continue

                    path = (
                        controller.json_path
                        + (
                            "states",
                            state_name,
                            "transitions",
                            position,
                            target_state,
                        )
                    )

                    index.transitions.append(
                        StateTransition(
                            controller=controller,
                            source_state=state_name,
                            target_state=target_state,
                            condition=condition,
                            json_path=path,
                        ),
                    )

        # -----------------------------------------------------
        # State animation aliases
        # -----------------------------------------------------

        animations = state_data.get("animations", [])

        for alias, condition, relative_path in (
                iter_condition_entries(
                    animations,
                    (
                            "states",
                            state_name,
                            "animations",
                    ),
                )
        ):
            add_reference(
                index,
                controller,
                alias,
                "state_animation_alias",
                target_kind="animation_alias",
                context=state_name,
                condition=condition or None,
                json_path=controller.json_path + relative_path,
            )


def build_references(
    index: ResourcePackIndex,
) -> None:
    """
    Extract all relationships within one resource pack.

    This function never imports definitions or references from
    another resource pack.
    """

    entities = (
        *index.definitions_of("entity"),
        *index.definitions_of("attachable"),
    )

    for entity in entities:
        extract_entity_references(
            index,
            entity,
        )

    for controller in index.definitions_of("animation_controller"):
        extract_controller_references(
            index,
            controller,
        )
