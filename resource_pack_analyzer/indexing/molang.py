"""Molang expression extraction from resource definitions."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ..models import (
    JsonPath,
    MolangUse,
    ResourceDefinition,
    ResourcePackIndex,
)

ENTITY_SCRIPT_NAMES = (
    "initialize",
    "pre_animation",
)

ANIMATION_MOLANG_FIELDS = (
    "anim_time_update",
    "blend_weight",
    "loop_delay",
    "start_delay",
)

ANIMATION_CHANNELS = (
    "rotation",
    "position",
    "scale",
)


def format_json_context(path: JsonPath) -> str:
    """Format a structured JSON path for human-readable output."""

    context = ""

    for segment in path:
        if isinstance(segment, int):
            context += f"[{segment}]"

        elif context:
            context += f".{segment}"

        else:
            context = segment

    return context


def iter_string_paths(
    value: Any,
    path: JsonPath = (),
) -> Iterator[tuple[str, JsonPath]]:
    """Yield strings and their exact paths inside a JSON value."""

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


def iter_named_string_fields(
    value: Any,
    field_name: str,
    path: JsonPath = (),
) -> Iterator[tuple[str, JsonPath]]:
    """
    Find strings stored under a specifically named field.

    Used for animation fields such as pre_effect_script.
    """

    if isinstance(value, list):
        for position, item in enumerate(value):
            yield from iter_named_string_fields(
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
                yield item, current_path

            continue

        yield from iter_named_string_fields(
            item,
            field_name,
            current_path,
        )


def iter_animation_channel_expressions(
    value: Any,
    path: JsonPath,
) -> Iterator[tuple[str, JsonPath]]:
    """
    Extract expressions from animation channels.

    Handles direct expressions, arrays, time-keyed values and
    pre/post keyframe values.

    Channel metadata such as lerp_mode is excluded.
    """

    if isinstance(value, str):
        yield value, path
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
            if key == "lerp_mode":
                continue

            yield from iter_animation_channel_expressions(
                item,
                path + (key,),
            )


def iter_animation_conditions(
    value: Any,
    path: JsonPath = (),
) -> Iterator[tuple[str, str, JsonPath]]:
    """
    Extract animation aliases, conditions and their source paths.

    This is intentionally similar to reference extraction, but keeps
    this module independent of the reference-building implementation.
    """

    if isinstance(value, str):
        yield value, "", path
        return

    if isinstance(value, list):
        for position, item in enumerate(value):
            yield from iter_animation_conditions(
                item,
                path + (position,),
            )

        return

    if not isinstance(value, dict):
        return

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

    for alias, condition in value.items():
        if alias in {"animation", "condition"}:
            continue

        if isinstance(condition, str):
            yield (
                alias,
                condition,
                path + (alias,),
            )


def extract_entity_molang(
    index: ResourcePackIndex,
    entity: ResourceDefinition,
) -> None:
    """Extract Molang from entity and attachable descriptions."""

    scripts = entity.data.get("scripts")

    if not isinstance(scripts, dict):
        return

    for script_name in ENTITY_SCRIPT_NAMES:
        script_path = (
            "scripts",
            script_name,
        )

        expressions = iter_string_paths(
            scripts.get(script_name, []),
            script_path,
        )

        for expression, relative_path in expressions:
            full_path = entity.json_path + relative_path

            index.molang_uses.append(
                MolangUse(
                    source=entity,
                    purpose=f"entity_{script_name}",
                    expression=expression,
                    context=format_json_context(relative_path),
                    json_paths=(full_path,),
                ),
            )

    # ---------------------------------------------------------
    # Animation conditions
    # ---------------------------------------------------------

    for alias, condition, relative_path in (
            iter_animation_conditions(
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


def extract_controller_molang(
    index: ResourcePackIndex,
    controller: ResourceDefinition,
) -> None:
    """Extract Molang from animation and render controllers."""

    if controller.kind == "render_controller":
        expression = controller.data.get("geometry")

        if isinstance(expression, str):
            index.molang_uses.append(
                MolangUse(
                    source=controller,
                    purpose="render_controller_geometry",
                    expression=expression,
                    context="geometry",
                    json_paths=(
                        controller.json_path + ("geometry",),
                    ),
                ),
            )

        return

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

                    relative_path = (
                        "states",
                        state_name,
                        "transitions",
                        position,
                        target_state,
                    )

                    index.molang_uses.append(
                        MolangUse(
                            source=controller,
                            purpose="animation_controller_transition",
                            expression=condition,
                            context=f"{state_name} -> {target_state}",
                            json_paths=(
                                controller.json_path + relative_path,
                            ),
                        ),
                    )

        # -----------------------------------------------------
        # State animation conditions
        # -----------------------------------------------------

        animations = state_data.get("animations", [])

        for alias, condition, relative_path in (
                iter_animation_conditions(
                    animations,
                    (
                            "states",
                            state_name,
                            "animations",
                    ),
                )
        ):
            if not condition:
                continue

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


def extract_animation_molang(
    index: ResourcePackIndex,
    animation: ResourceDefinition,
) -> None:
    """Extract Molang from an animation definition."""

    # ---------------------------------------------------------
    # Animation-level properties
    # ---------------------------------------------------------

    for field_name in ANIMATION_MOLANG_FIELDS:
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
    # Bone channels
    # ---------------------------------------------------------

    bones = animation.data.get("bones")

    if isinstance(bones, dict):
        for bone_name, bone_data in bones.items():
            if not isinstance(bone_data, dict):
                continue

            for channel_name in ANIMATION_CHANNELS:
                channel_data = bone_data.get(channel_name)

                if channel_data is None:
                    continue

                relative_path = (
                    "bones",
                    bone_name,
                    channel_name,
                )

                for expression, expression_path in (
                        iter_animation_channel_expressions(
                            channel_data,
                            relative_path,
                        )
                ):
                    index.molang_uses.append(
                        MolangUse(
                            source=animation,
                            purpose=f"animation_bone_{channel_name}",
                            expression=expression,
                            context=format_json_context(expression_path),
                            json_paths=(
                                animation.json_path + expression_path,
                            ),
                        ),
                    )

    # ---------------------------------------------------------
    # Particle effect scripts
    # ---------------------------------------------------------

    particle_effects = animation.data.get("particle_effects")

    for expression, relative_path in iter_named_string_fields(
            particle_effects,
            "pre_effect_script",
            ("particle_effects",),
    ):
        index.molang_uses.append(
            MolangUse(
                source=animation,
                purpose="animation_particle_pre_effect_script",
                expression=expression,
                context=format_json_context(relative_path),
                json_paths=(
                    animation.json_path + relative_path,
                ),
            ),
        )


def build_molang_index(
    index: ResourcePackIndex,
) -> None:
    """Extract all supported Molang expressions from one index."""

    entities = (
        *index.definitions_of("entity"),
        *index.definitions_of("attachable"),
    )

    for entity in entities:
        extract_entity_molang(
            index,
            entity,
        )

    controllers = (
        *index.definitions_of("animation_controller"),
        *index.definitions_of("render_controller"),
    )

    for controller in controllers:
        extract_controller_molang(
            index,
            controller,
        )

    for animation in index.definitions_of("animation"):
        extract_animation_molang(
            index,
            animation,
        )
