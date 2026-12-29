"""Render-controller geometry analysis and resolution."""

from __future__ import annotations

from collections import defaultdict

from ...models import (
    ResourceDefinition,
    ResourcePackIndex,
)
from ...parsers import (
    MolangSyntaxError,
    parse_molang,
)
from ...resolution import find_visible_definitions
from .expressions import (
    add_issue,
    process_geometry_program,
)
from .models import (
    GeometryAnalysis,
    GeometryCandidate,
    GeometryIssue,
    GeometryResolution,
)


def _build_reference_indexes(index: ResourcePackIndex):
    """Build lookup dictionaries for geometry analysis."""

    render_bindings_by_identifier = defaultdict(list)

    geometry_bindings_by_owner_alias = defaultdict(list)

    for reference in index.references:
        if reference.relationship == "render_controller_binding":
            render_bindings_by_identifier[
                reference.target_identifier
            ].append(reference)

        elif reference.relationship == "geometry_binding":
            key = (
                id(reference.source),
                reference.context,
            )

            geometry_bindings_by_owner_alias[key].append(reference)

    return (
        render_bindings_by_identifier,
        geometry_bindings_by_owner_alias,
    )


def _get_controller_owners(
    index: ResourcePackIndex,
    fallback_index: ResourcePackIndex | None,
    controller: ResourceDefinition,
    bindings_by_identifier,
):
    """Find owners that can see and use a controller."""

    owners = []

    seen = set()

    references = bindings_by_identifier.get(
        controller.identifier,
        (),
    )

    for reference in references:
        owner = reference.source

        visible, _ = find_visible_definitions(
            index,
            fallback_index,
            "render_controller",
            controller.identifier,
            owner,
        )

        if not any(
                definition is controller
                        for definition in visible
        ):
            continue

        key = (
            id(owner),
            reference.condition,
        )

        if key in seen:
            continue

        seen.add(key)

        owners.append(
            (
                owner,
                reference.condition,
            ),
        )

    return owners


def _resolve_candidate(
    index: ResourcePackIndex,
    fallback_index: ResourcePackIndex | None,
    controller: ResourceDefinition,
    owner: ResourceDefinition | None,
    activation_condition: str | None,
    candidate: GeometryCandidate,
    bindings_by_owner_alias,
) -> GeometryResolution:
    """Resolve a geometry candidate in one owner's context."""

    base = {
        "owner": owner,
        "controller": controller,
        "geometry_alias": candidate.geometry_alias,
        "conditions": candidate.conditions,
        "array_selections": candidate.array_selections,
        "activation_condition": activation_condition,
    }

    if candidate.status is not None:
        return GeometryResolution(
            **base,
            target_identifier=None,
            target_definition=None,
            status=candidate.status,
        )

    if owner is None:
        return GeometryResolution(
            **base,
            target_identifier=None,
            target_definition=None,
            status="unbound_controller",
        )

    alias = candidate.geometry_alias

    if alias is None:
        return GeometryResolution(
            **base,
            target_identifier=None,
            target_definition=None,
            status="no_geometry_reference",
        )

    # ---------------------------------------------------------
    # Find the entity's alias binding
    # ---------------------------------------------------------

    binding_key = (
        id(owner),
        alias,
    )

    alias_bindings = bindings_by_owner_alias.get(
        binding_key,
        (),
    )

    if not alias_bindings:
        return GeometryResolution(
            **base,
            target_identifier=None,
            target_definition=None,
            status="missing_alias",
        )

    if len(alias_bindings) > 1:
        return GeometryResolution(
            **base,
            target_identifier=None,
            target_definition=None,
            status="ambiguous_alias",
        )

    binding = alias_bindings[0]

    # ---------------------------------------------------------
    # Resolve the actual geometry definition
    # ---------------------------------------------------------

    definitions, source = find_visible_definitions(
        index,
        fallback_index,
        "geometry",
        binding.target_identifier,
        owner,
    )

    if not definitions:
        return GeometryResolution(
            **base,
            target_identifier=binding.target_identifier,
            target_definition=None,
            target_source=source,
            status="missing_target",
        )

    if len(definitions) > 1:
        return GeometryResolution(
            **base,
            target_identifier=binding.target_identifier,
            target_definition=None,
            target_source=source,
            status="duplicate_target",
        )

    return GeometryResolution(
        **base,
        target_identifier=binding.target_identifier,
        target_definition=definitions[0],
        target_source=source,
        status="resolved",
    )


def analyze_render_controller_geometry(
    index: ResourcePackIndex,
    fallback_index: ResourcePackIndex | None = None,
) -> GeometryAnalysis:
    """
    Analyse possible geometry selections in render controllers.

    Target controllers are analysed even when unused.

    Vanilla controllers are analysed only when an indexed target
    entity or attachable references them.
    """

    resolutions: list[GeometryResolution] = []
    issues: list[GeometryIssue] = []

    (
        render_bindings_by_identifier,
        geometry_bindings_by_owner_alias,
    ) = _build_reference_indexes(index)

    # ---------------------------------------------------------
    # Collect controller definitions
    # ---------------------------------------------------------

    controllers = list(
        index.definitions_of("render_controller"),
    )

    vanilla_controllers = (
        fallback_index.definitions_of("render_controller")
        if fallback_index is not None
        else []
    )

    controllers.extend(vanilla_controllers)

    vanilla_controller_ids = {
        id(controller)
        for controller in vanilla_controllers
    }

    # ---------------------------------------------------------
    # Analyse each controller
    # ---------------------------------------------------------

    for controller in controllers:
        if "geometry" not in controller.data:
            continue

        owners = _get_controller_owners(
            index,
            fallback_index,
            controller,
            render_bindings_by_identifier,
        )

        # Do not analyse unused vanilla controllers.
        if id(controller) in vanilla_controller_ids and not owners:
            continue

        geometry_expression = controller.data["geometry"]

        if (
                not isinstance(geometry_expression, str)
                or not geometry_expression.strip()
        ):
            add_issue(
                issues,
                controller,
                repr(geometry_expression),
                "Render-controller geometry must be a non-empty string.",
            )
            continue

        try:
            program = parse_molang(geometry_expression)

        except MolangSyntaxError as exc:
            add_issue(
                issues,
                controller,
                geometry_expression,
                exc.message,
                exc.position,
            )
            continue

        candidates: list[GeometryCandidate] = []

        process_geometry_program(
            program,
            controller,
            geometry_expression,
            candidates,
            issues,
        )

        if not candidates:
            add_issue(
                issues,
                controller,
                geometry_expression,
                (
                    "No Geometry.<alias> reference or supported "
                    "geometry array was found."
                ),
            )
            continue

        # -----------------------------------------------------
        # Unbound controllers
        # -----------------------------------------------------

        if not owners:
            for candidate in candidates:
                resolutions.append(
                    _resolve_candidate(
                        index,
                        fallback_index,
                        controller,
                        None,
                        None,
                        candidate,
                        geometry_bindings_by_owner_alias,
                    ),
                )

            continue

        # -----------------------------------------------------
        # Owner-specific resolution
        # -----------------------------------------------------

        for owner, activation_condition in owners:
            for candidate in candidates:
                resolutions.append(
                    _resolve_candidate(
                        index,
                        fallback_index,
                        controller,
                        owner,
                        activation_condition,
                        candidate,
                        geometry_bindings_by_owner_alias,
                    ),
                )

    return GeometryAnalysis(
        resolutions=tuple(resolutions),
        issues=tuple(issues),
    )
