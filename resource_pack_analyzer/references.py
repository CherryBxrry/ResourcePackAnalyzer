
from collections.abc import Iterator
from typing import Any

from .models import (
    MolangUse,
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
    target_kind: str | None = None,
    context: str | None = None,
    status: str = "unresolved",
) -> None:
    """Register a relationship between two resources."""

    if not target_identifier:
        return

    index.references.append(
        ResourceReference(
            source=source,
            target_identifier=target_identifier,
            relationship=relationship,
            target_kind=target_kind,
            context=context,
            status=status,
        )
    )


def iter_resource_ids(value: Any) -> Iterator[str]:
    """Extract resource identifiers from common Bedrock structures."""

    if isinstance(value, str):
        yield value

    elif isinstance(value, dict):
        # Controller references are often represented as dictionary keys.
        if isinstance(value.get("animation"), str):
            yield value["animation"]
        else:
            for key in value:
                yield key

    elif isinstance(value, list):
        for item in value:
            yield from iter_resource_ids(item)


def iter_strings(value: Any) -> Iterator[str]:
    """Recursively extract strings from nested lists and dictionaries."""

    if isinstance(value, str):
        yield value

    elif isinstance(value, dict):
        for item in value.values():
            yield from iter_strings(item)

    elif isinstance(value, list):
        for item in value:
            yield from iter_strings(item)


def iter_condition_entries(value: Any) -> Iterator[tuple[str, str]]:
    """
    Extract alias/condition pairs from animation-controller structures.

    Supports:
        {"walk": "q.is_moving"}
        [{"walk": "q.is_moving"}]
        "walk"
    """

    if isinstance(value, dict):
        if isinstance(value.get("animation"), str):
            yield value["animation"], ""

        else:
            for alias, condition in value.items():
                yield alias, condition if isinstance(condition, str) else ""

    elif isinstance(value, list):
        for item in value:
            yield from iter_condition_entries(item)

    elif isinstance(value, str):
        yield value, ""


def index_entity_references(
    index: ResourcePackIndex,
    entity: ResourceDefinition,
) -> None:
    """Extract references from an entity or attachable description."""

    description = entity.data

    # ---------------------------------------------------------
    # Geometry bindings
    # ---------------------------------------------------------

    geometries = description.get("geometry", {})

    if isinstance(geometries, dict):
        for role, identifier in geometries.items():
            if not isinstance(identifier, str):
                continue

            add_reference(
                index=index,
                source=entity,
                target_identifier=identifier,
                relationship="geometry_binding",
                target_kind="geometry",
                context=role,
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
                index=index,
                source=entity,
                target_identifier=identifier,
                relationship="animation_binding",
                target_kind=None,
                context=alias,
            )

    # ---------------------------------------------------------
    # Render-controller bindings
    # ---------------------------------------------------------

    render_controllers = description.get("render_controllers", [])

    for identifier in iter_resource_ids(render_controllers):
        add_reference(
            index=index,
            source=entity,
            target_identifier=identifier,
            relationship="render_controller_binding",
            target_kind="render_controller",
        )

    # ---------------------------------------------------------
    # Entity Molang scripts
    # ---------------------------------------------------------

    scripts = description.get("scripts", {})

    if not isinstance(scripts, dict):
        return

    # Initialization and pre-animation expressions.
    for script_name in ("initialize", "pre_animation"):
        for position, expression in enumerate(
            iter_strings(scripts.get(script_name, []))
        ):
            index.molang_uses.append(
                MolangUse(
                    source=entity,
                    purpose=f"entity_{script_name}",
                    expression=expression,
                    context=str(position),
                )
            )

    # Entity animate entries can contain alias -> Molang condition.
    for alias, condition in iter_condition_entries(
        scripts.get("animate", [])
    ):
        if condition:
            index.molang_uses.append(
                MolangUse(
                    source=entity,
                    purpose="entity_animate_condition",
                    expression=condition,
                    context=alias,
                )
            )


def index_animation_controller(
    index: ResourcePackIndex,
    controller: ResourceDefinition,
) -> None:
    """Extract states, transitions and animation aliases."""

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
            for transition in transitions:
                if not isinstance(transition, dict):
                    continue

                for target_state, condition in transition.items():
                    if not isinstance(condition, str):
                        continue

                    index.transitions.append(
                        StateTransition(
                            controller=controller,
                            source_state=state_name,
                            target_state=target_state,
                            condition=condition,
                        )
                    )

                    index.molang_uses.append(
                        MolangUse(
                            source=controller,
                            purpose="animation_controller_transition",
                            expression=condition,
                            context=f"{state_name} -> {target_state}",
                        )
                    )

        # -----------------------------------------------------
        # State animation references
        # -----------------------------------------------------

        animations = state_data.get("animations", [])

        for alias, condition in iter_condition_entries(animations):
            add_reference(
                index=index,
                source=controller,
                target_identifier=alias,
                relationship="state_animation_alias",
                target_kind="animation_alias",
                context=state_name,
                status="contextual",
            )

            if condition:
                index.molang_uses.append(
                    MolangUse(
                        source=controller,
                        purpose="state_animation_condition",
                        expression=condition,
                        context=f"{state_name}: {alias}",
                    )
                )


def index_render_controller_expressions(
    index: ResourcePackIndex,
    controller: ResourceDefinition,
) -> None:
    """Collect Molang expressions used to select geometry."""

    geometry_expression = controller.data.get("geometry")

    if isinstance(geometry_expression, str):
        index.molang_uses.append(
            MolangUse(
                source=controller,
                purpose="render_controller_geometry",
                expression=geometry_expression,
            )
        )


def resolve_references(index: ResourcePackIndex) -> None:
    """
    Resolve direct references against the completed resource index.

    Animation aliases are intentionally left contextual because
    their resolution requires an owning entity's animation mapping.
    """

    for reference in index.references:
        if reference.target_kind == "animation_alias":
            reference.status = "contextual"
            continue

        if reference.relationship == "animation_binding":
            animations = index.find(
                "animation",
                reference.target_identifier,
            )

            controllers = index.find(
                "animation_controller",
                reference.target_identifier,
            )

            if animations and controllers:
                reference.status = "ambiguous"

            elif animations:
                reference.target_kind = "animation"
                reference.status = (
                    "resolved" if len(animations) == 1
                    else "duplicate_target"
                )

            elif controllers:
                reference.target_kind = "animation_controller"
                reference.status = (
                    "resolved" if len(controllers) == 1
                    else "duplicate_target"
                )

            else:
                reference.status = "missing"

            continue

        if reference.target_kind is None:
            continue

        matches = index.find(
            reference.target_kind,
            reference.target_identifier,
        )

        if not matches:
            reference.status = "missing"

        elif len(matches) > 1:
            reference.status = "duplicate_target"

        else:
            reference.status = "resolved"


def build_references(index: ResourcePackIndex) -> None:
    """Build all currently supported resource relationships."""

    entities = (
        index.definitions_of("entity")
        + index.definitions_of("attachable")
    )

    for entity in entities:
        index_entity_references(index, entity)

    for controller in index.definitions_of("animation_controller"):
        index_animation_controller(index, controller)

    for controller in index.definitions_of("render_controller"):
        index_render_controller_expressions(index, controller)

    resolve_references(index)
