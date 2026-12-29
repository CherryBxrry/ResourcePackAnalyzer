from collections.abc import Iterator, Callable
from typing import Any

from .resolution import find_visible_definitions
from .models import (
    AnimationAliasResolution,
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


def iter_string_paths(
    value: Any,
    path: tuple[str | int, ...] = (),
) -> Iterator[tuple[str, tuple[str | int, ...]]]:
    """
    Recursively extract strings and their JSON paths.

    The returned paths are relative to the supplied value's parent.
    """

    if isinstance(value, str):
        yield value, path

    elif isinstance(value, dict):
        for key, item in value.items():
            yield from iter_string_paths(
                item,
                path + (key,),
            )

    elif isinstance(value, list):
        for position, item in enumerate(value):
            yield from iter_string_paths(
                item,
                path + (position,),
            )


def iter_condition_entries_with_paths(
    value: Any,
    path: tuple[str | int, ...] = (),
) -> Iterator[tuple[str, str, tuple[str | int, ...]]]:
    """
    Extract animation aliases, Molang conditions and their JSON paths.

    Supported examples:

        "walk"

        {
            "walk": "query.is_moving"
        }

        [
            {
                "walk": "query.is_moving"
            }
        ]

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
            yield from iter_condition_entries_with_paths(
                item,
                path + (position,),
            )

        return

    if not isinstance(value, dict):
        return

    # Explicit animation/condition form.
    animation = value.get("animation")

    if isinstance(animation, str):
        condition = value.get("condition")

        if isinstance(condition, str):
            yield (
                animation,
                condition,
                path + ("condition",),
            )

        return

    # Alias -> condition form.
    for alias, condition in value.items():
        if isinstance(condition, str):
            yield (
                alias,
                condition,
                path + (alias,),
            )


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
        script_path = (
            "scripts",
            script_name,
        )

        for expression, relative_path in iter_string_paths(
                scripts.get(script_name, []),
                script_path,
        ):
            index.molang_uses.append(
                MolangUse(
                    source=entity,
                    purpose=f"entity_{script_name}",
                    expression=expression,
                    context=format_json_context(relative_path),
                    json_paths=(
                        entity.json_path + relative_path,
                    ),
                ),
            )

    # Entity animate entries can contain alias -> Molang condition.
    for alias, condition, relative_path in (
            iter_condition_entries_with_paths(
                scripts.get("animate", []),
                ("scripts", "animate"),
            )
    ):
        if not condition:
            continue

        index.molang_uses.append(
            MolangUse(
                source=entity,
                purpose="entity_animate_condition",
                expression=condition,
                context=alias,
                json_paths=(
                    entity.json_path + relative_path,
                ),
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
            for transition_position, transition in enumerate(transitions):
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
                            json_paths=(
                                controller.json_path
                                + (
                                    "states",
                                    state_name,
                                    "transitions",
                                    transition_position,
                                    target_state,
                                ),
                            ),
                        ),
                    )

        # -----------------------------------------------------
        # State animation references
        # -----------------------------------------------------

        animations = state_data.get("animations", [])

        for alias, condition, relative_path in (
                iter_condition_entries_with_paths(
                    animations,
                    (
                            "states",
                            state_name,
                            "animations",
                    ),
                )
        ):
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
                        json_paths=(
                            controller.json_path + relative_path,
                        ),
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
                context="geometry",
                json_paths=(
                    controller.json_path + ("geometry",),
                ),
            ),
        )


# ---------------------------------------------------------------------------
# Animation Molang expressions
# ---------------------------------------------------------------------------

_ANIMATION_MOLANG_FIELDS = (
    "anim_time_update",
    "blend_weight",
    "loop_delay",
    "start_delay",
)

_ANIMATION_CHANNELS = (
    "rotation",
    "position",
    "scale",
)


def format_json_context(
    path: tuple[str | int, ...],
) -> str:
    """Format a JSON path into a readable diagnostic context."""

    context = ""

    for segment in path:
        if isinstance(segment, int):
            context += f"[{segment}]"

        elif context:
            context += f".{segment}"

        else:
            context = segment

    return context


def iter_animation_channel_expressions(
    value: Any,
    path: tuple[str | int, ...],
) -> Iterator[
    tuple[
        str,
        str,
        tuple[str | int, ...],
    ]
]:
    """
    Extract Molang expressions from an animation channel.

    Handles:
        Direct expressions
        Arrays of expressions
        Time-keyed animation channels
        Pre/post keyframe values

    Channel metadata such as lerp_mode is deliberately excluded.
    """

    if isinstance(value, str):
        yield (
            value,
            format_json_context(path),
            path,
        )
        return

    if isinstance(value, list):
        for position, item in enumerate(value):
            yield from iter_animation_channel_expressions(
                item,
                path + (position,),
            )

        return

    if isinstance(value, dict):
        for key, item in value.items():

            # This is channel metadata, not a Molang expression.
            if key == "lerp_mode":
                continue

            yield from iter_animation_channel_expressions(
                item,
                path + (key,),
            )


def iter_named_molang_fields(
    value: Any,
    field_name: str,
    path: tuple[str | int, ...],
) -> Iterator[
    tuple[
        str,
        str,
        tuple[str | int, ...],
    ]
]:
    """
    Find a specifically named Molang field inside nested structures.

    Used for fields such as particle_effects[*].pre_effect_script.

    Other string properties are deliberately ignored.
    """

    if isinstance(value, list):
        for position, item in enumerate(value):
            yield from iter_named_molang_fields(
                item,
                field_name,
                path + (position,),
            )

        return

    if not isinstance(value, dict):
        return

    for key, item in value.items():
        current_path = path + (key,)

        if key == field_name:
            if isinstance(item, str):
                yield (
                    item,
                    format_json_context(current_path),
                    current_path,
                )

            continue

        yield from iter_named_molang_fields(
            item,
            field_name,
            current_path,
        )


def index_animation_expressions(
    index: ResourcePackIndex,
    animation: ResourceDefinition,
) -> None:
    """Index Molang expressions contained in an animation definition."""

    # ---------------------------------------------------------
    # Animation-level Molang properties
    # ---------------------------------------------------------

    for field_name in _ANIMATION_MOLANG_FIELDS:
        expression = animation.data.get(field_name)

        if not isinstance(expression, str):
            continue

        index.molang_uses.append(
            MolangUse(
                source=animation,
                purpose=f"animation_{field_name}",
                expression=expression,
                context=field_name,
                json_paths=(
                    animation.json_path + (field_name,),
                ),
            ),
        )

    # ---------------------------------------------------------
    # Bone animation channels
    # ---------------------------------------------------------

    bones = animation.data.get("bones")

    if isinstance(bones, dict):
        for bone_name, bone_data in bones.items():

            if not isinstance(bone_data, dict):
                continue

            for channel_name in _ANIMATION_CHANNELS:
                channel_data = bone_data.get(channel_name)

                if channel_data is None:
                    continue

                channel_path = (
                    "bones",
                    bone_name,
                    channel_name,
                )

                for expression, context, relative_path in (
                        iter_animation_channel_expressions(
                            channel_data,
                            channel_path,
                        )
                ):
                    index.molang_uses.append(
                        MolangUse(
                            source=animation,
                            purpose=f"animation_bone_{channel_name}",
                            expression=expression,
                            context=context,
                            json_paths=(
                                animation.json_path + relative_path,
                            ),
                        ),
                    )

    # ---------------------------------------------------------
    # Particle effect pre-effect scripts
    # ---------------------------------------------------------

    particle_effects = animation.data.get("particle_effects")

    for expression, context, relative_path in iter_named_molang_fields(
            particle_effects,
            "pre_effect_script",
            ("particle_effects",),
    ):
        index.molang_uses.append(
            MolangUse(
                source=animation,
                purpose="animation_particle_pre_effect_script",
                expression=expression,
                context=context,
                json_paths=(
                    animation.json_path + relative_path,
                ),
            ),
        )


def resolve_references(
    index: ResourcePackIndex,
    fallback_index: ResourcePackIndex | None = None,
) -> None:
    """
    Resolve direct references and entity-owned animation aliases.

    Add-on definitions take precedence over vanilla definitions.
    """

    index.animation_alias_resolutions.clear()

    # ---------------------------------------------------------
    # Pass 1: resolve direct references.
    # ---------------------------------------------------------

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
                    "resolved" if len(animations) == 1
                    else "duplicate_target"
                )

            elif controllers:
                reference.target_kind = "animation_controller"
                reference.resolution_source = controller_source
                reference.status = (
                    "resolved" if len(controllers) == 1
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

    # ---------------------------------------------------------
    # Pass 2: resolve animation-controller state aliases.
    # ---------------------------------------------------------

    state_alias_references = [
        reference
        for reference in index.references
        if reference.relationship == "state_animation_alias"
    ]

    animation_bindings_by_owner_alias: dict[
        tuple[int, str | None],
        list[ResourceReference],
    ] = {}

    controller_bindings = []

    for reference in index.references:
        if reference.relationship != "animation_binding":
            continue

        owner_key = id(reference.source)

        alias_key = (
            owner_key,
            reference.context,
        )

        animation_bindings_by_owner_alias.setdefault(
            alias_key,
            [],
        ).append(reference)

        if (
                reference.target_kind == "animation_controller"
                and reference.status in {"resolved", "duplicate_target"}
        ):
            controller_bindings.append(reference)

    for alias_reference in state_alias_references:
        controller = alias_reference.source

        for controller_binding in controller_bindings:
            if (
                    controller_binding.target_identifier
                    != controller.identifier
            ):
                continue

            owner = controller_binding.source

            visible_controllers, _ = find_visible_definitions(
                index,
                fallback_index,
                "animation_controller",
                controller.identifier,
                owner,
            )

            # Only resolve aliases from the controller definition that
            # this particular owner can actually see.
            if not any(
                    definition is controller
                            for definition in visible_controllers
            ):
                continue

            alias_bindings = animation_bindings_by_owner_alias.get(
                (
                    id(owner),
                    alias_reference.target_identifier,
                ),
                [],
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
    fallback_index: ResourcePackIndex | None = None,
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

    # Vanilla animation controllers can be referenced by add-on entities.
    # Index their state aliases so those aliases can be resolved in the
    # owning entity's context.
    if fallback_index is not None:
        controllers.extend(
            fallback_index.definitions_of("animation_controller"),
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
    # Animation expressions
    # ---------------------------------------------------------

    animations = index.definitions_of("animation")

    total = len(animations)

    report("Indexing animations", 0, total)

    for position, animation in enumerate(animations, start=1):
        index_animation_expressions(
            index,
            animation,
        )

        report(
            "Indexing animations",
            position,
            total,
        )

    # ---------------------------------------------------------
    # Reference resolution
    # ---------------------------------------------------------

    report("Resolving references", 0, 1)

    resolve_references(
        index,
        fallback_index=fallback_index,
    )

    report("Resolving references", 1, 1)
