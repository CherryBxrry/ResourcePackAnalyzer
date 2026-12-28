from collections.abc import Iterator, Callable
from typing import Any

from .models import (
    MolangUse,
    ResourceDefinition,
    ResourcePackIndex,
    ResourceReference,
    StateTransition, AnimationAliasResolution,
)


def add_reference(
    index: ResourcePackIndex,
    source: ResourceDefinition,
    target_identifier: str,
    relationship: str,
    target_kind: str | None = None,
    context: str | None = None,
    status: str = "unresolved",
    condition: str | None = None,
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
            condition=condition,
        ),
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
    Extract animation aliases and their optional Molang conditions.

    Supported examples:
        "walk"
        {"walk": "q.is_moving"}
        [{"walk": "q.is_moving"}]
        {"animation": "walk", "condition": "q.is_on_ground"}
    """

    if isinstance(value, str):
        yield value, ""
        return

    if isinstance(value, list):
        for item in value:
            yield from iter_condition_entries(item)
        return

    if not isinstance(value, dict):
        return

    # Explicit animation/condition form.
    animation = value.get("animation")

    if isinstance(animation, str):
        condition = value.get("condition")

        yield (
            animation,
            condition if isinstance(condition, str) else "",
        )
        return

    # Alias -> condition form.
    for alias, condition in value.items():
        if alias in {"animation", "condition"}:
            continue

        if isinstance(condition, str):
            yield alias, condition


def iter_conditional_resource_ids(
    value: Any,
) -> Iterator[tuple[str, str | None]]:
    """
    Extract resource identifiers and their optional Molang conditions.

    Supported examples:

        "controller.render.default"

        [
            "controller.render.default",
            {
                "controller.render.sheared": "q.is_sheared",
            },
        ]

    Unconditional references receive a None condition.
    """

    if isinstance(value, str):
        yield value, None
        return

    if isinstance(value, list):
        for item in value:
            yield from iter_conditional_resource_ids(item)

        return

    if isinstance(value, dict):
        for identifier, condition in value.items():
            if identifier in {"condition", "animation"}:
                continue

            yield (
                identifier,
                condition if isinstance(condition, str) else None,
            )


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

    for identifier, condition in iter_conditional_resource_ids(
            render_controllers,
    ):
        add_reference(
            index=index,
            source=entity,
            target_identifier=identifier,
            relationship="render_controller_binding",
            target_kind="render_controller",
            condition=condition,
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
                iter_strings(scripts.get(script_name, [])),
        ):
            index.molang_uses.append(
                MolangUse(
                    source=entity,
                    purpose=f"entity_{script_name}",
                    expression=expression,
                    context=str(position),
                ),
            )

    # Entity animate entries can contain alias -> Molang condition.
    for alias, condition in iter_condition_entries(
            scripts.get("animate", []),
    ):
        if condition:
            index.molang_uses.append(
                MolangUse(
                    source=entity,
                    purpose="entity_animate_condition",
                    expression=condition,
                    context=alias,
                ),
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
                        ),
                    )

                    index.molang_uses.append(
                        MolangUse(
                            source=controller,
                            purpose="animation_controller_transition",
                            expression=condition,
                            context=f"{state_name} -> {target_state}",
                        ),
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
                condition=condition or None,
            )

            if condition:
                index.molang_uses.append(
                    MolangUse(
                        source=controller,
                        purpose="state_animation_condition",
                        expression=condition,
                        context=f"{state_name}: {alias}",
                    ),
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
            ),
        )


def resolve_references(index: ResourcePackIndex) -> None:
    """
    Resolve direct references and entity-owned animation aliases.

    Controller-state aliases are not globally resolvable. Their meaning
    depends on the animation mapping of an entity using that controller.
    """

    index.animation_alias_resolutions.clear()

    # ---------------------------------------------------------
    # Pass 1: resolve direct references and entity animation maps.
    # ---------------------------------------------------------

    for reference in index.references:
        if reference.relationship == "state_animation_alias":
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

    # ---------------------------------------------------------
    # Pass 2: resolve each state alias for each owning entity.
    # ---------------------------------------------------------

    state_alias_references = [
        reference
        for reference in index.references
        if reference.relationship == "state_animation_alias"
    ]

    # Controller identifier -> entities/attachables that use it.
    #
    # An owner can expose the same controller under multiple aliases.
    # Store each owner only once per controller identifier.
    controller_owners_by_identifier: dict[
        str,
        list[ResourceDefinition],
    ] = {}

    seen_owners_by_controller: dict[
        str,
        set[int],
    ] = {}

    # (owner identity, animation alias) -> matching animation bindings.
    #
    # Store every matching reference because multiple definitions of
    # the same alias must remain detectable as ambiguous.
    animation_bindings_by_owner_alias: dict[
        tuple[int, str | None],
        list[ResourceReference],
    ] = {}

    # Build both indexes in a single pass over the references.
    for reference in index.references:

        if reference.relationship != "animation_binding":
            continue

        owner = reference.source
        owner_key = id(owner)

        # Index all animation bindings, not just controller bindings.
        alias_key = (
            owner_key,
            reference.context,
        )

        animation_bindings_by_owner_alias.setdefault(
            alias_key,
            [],
        ).append(reference)

        # Only resolved animation-controller bindings can identify
        # owners of controller-state aliases.
        if (
                reference.target_kind != "animation_controller"
                or reference.status not in {"resolved", "duplicate_target"}
        ):
            continue

        controller_identifier = reference.target_identifier

        seen_owners = seen_owners_by_controller.setdefault(
            controller_identifier,
            set(),
        )

        # Preserve the previous owner-deduplication behaviour.
        if owner_key in seen_owners:
            continue

        seen_owners.add(owner_key)

        controller_owners_by_identifier.setdefault(
            controller_identifier,
            [],
        ).append(owner)

    # Resolve every controller-state alias in each owner's context.
    for alias_reference in state_alias_references:

        controller = alias_reference.source

        # O(1) lookup instead of scanning every controller binding.
        owners = controller_owners_by_identifier.get(
            controller.identifier,
            [],
        )

        for owner in owners:

            # O(1) lookup instead of scanning every reference.
            alias_bindings = animation_bindings_by_owner_alias.get(
                (
                    id(owner),
                    alias_reference.target_identifier,
                ),
                [],
            )

            # The controller uses an alias that this owner does not define.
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
                    ),
                )
                continue

            # The owner defines the same alias more than once.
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
                ),
            )


def build_references(
    index: ResourcePackIndex,
    progress_callback: Callable[
                           [str, int, int | None],
                           None,
                       ] | None = None,
) -> None:
    """Build all currently supported resource relationships."""

    def report(
        stage: str,
        current: int,
        total: int,
    ) -> None:
        if progress_callback is not None:
            progress_callback(stage, current, total)

    entities = (
        index.definitions_of("entity")
        + index.definitions_of("attachable")
    )

    controllers = (
        index.definitions_of("animation_controller")
        + index.definitions_of("render_controller")
    )

    # ---------------------------------------------------------
    # Entity and attachable references
    # ---------------------------------------------------------

    total = len(entities)

    report("Indexing entity references", 0, total)

    for position, entity in enumerate(entities, start=1):
        index_entity_references(index, entity)

        report(
            "Indexing entity references",
            position,
            total,
        )

    # ---------------------------------------------------------
    # Controller references
    # ---------------------------------------------------------

    total = len(controllers)

    report("Indexing controllers", 0, total)

    for position, controller in enumerate(controllers, start=1):
        if controller.kind == "animation_controller":
            index_animation_controller(index, controller)

        elif controller.kind == "render_controller":
            index_render_controller_expressions(index, controller)

        report(
            "Indexing controllers",
            position,
            total,
        )

    # ---------------------------------------------------------
    # Reference resolution
    # ---------------------------------------------------------

    report("Resolving references", 0, 1)

    resolve_references(index)

    report("Resolving references", 1, 1)
