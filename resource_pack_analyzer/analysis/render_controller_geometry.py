from __future__ import annotations

from dataclasses import dataclass

from ..models import (
    ResourceDefinition,
    ResourcePackIndex,
)
from ..parsers.molang import (
    ArrayAccess,
    BlockExpression,
    ConditionalExpression,
    Expression,
    Identifier,
    Literal,
    MemberAccess,
    MolangSyntaxError,
    ReturnStatement,
    Statement,
    UnaryExpression,
    parse_molang,
)


# ---------------------------------------------------------------------------
# Public analysis models
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class GeometryBranchCondition:
    """A condition that must be true or false for a geometry branch."""

    expression: Expression
    expected: bool


@dataclass(frozen=True, slots=True)
class GeometryArraySelection:
    """An entry selected from a render controller's geometry array."""

    identifier: str
    index_expression: Expression
    selected_index: int | None


@dataclass(frozen=True, slots=True)
class RenderControllerGeometryResolution:
    """Resolve one possible geometry selection for one owner."""

    owner: ResourceDefinition | None
    controller: ResourceDefinition

    geometry_alias: str | None
    target_identifier: str | None
    target_definition: ResourceDefinition | None

    status: str
    activation_condition: str | None = None

    conditions: tuple[GeometryBranchCondition, ...] = ()
    array_selections: tuple[GeometryArraySelection, ...] = ()


@dataclass(frozen=True, slots=True)
class RenderControllerGeometryIssue:
    """A problem encountered while analysing a render controller."""

    controller: ResourceDefinition
    expression: str
    message: str
    position: int | None = None


@dataclass(frozen=True, slots=True)
class RenderControllerGeometryAnalysis:
    """All geometry resolutions and issues found in an index."""

    resolutions: tuple[RenderControllerGeometryResolution, ...]
    issues: tuple[RenderControllerGeometryIssue, ...]


# ---------------------------------------------------------------------------
# Internal models
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class _GeometryCandidate:
    geometry_alias: str | None
    conditions: tuple[GeometryBranchCondition, ...]
    array_selections: tuple[GeometryArraySelection, ...]
    status: str | None = None


_MAX_ARRAY_EXPANSION_DEPTH = 32
_MAX_CONTROL_FLOW_DEPTH = 32
_MAX_CONTROL_FLOW_PATHS = 4096


# ---------------------------------------------------------------------------
# Expression helpers
# ---------------------------------------------------------------------------

def _member_path(expression: Expression) -> tuple[str, ...] | None:
    """
    Convert a member-access expression into its identifier path.

    Examples:
        Geometry.default -> ("Geometry", "default")
        array.models      -> ("array", "models")
        q.variant         -> ("q", "variant")
    """

    if isinstance(expression, Identifier):
        return (expression.name,)

    if isinstance(expression, MemberAccess):
        base_path = _member_path(expression.base)

        if base_path is None:
            return None

        return (*base_path, expression.property)

    return None


def _constant_array_index(
    expression: Expression,
) -> tuple[bool, int | None]:
    """
    Identify a statically known integer array index.

    The boolean indicates whether the expression is a constant.
    A constant that is not an integer returns (True, None).

    Expressions that cannot be safely determined return (False, None).
    """

    if isinstance(expression, Literal):
        value = expression.value

        if isinstance(value, bool):
            return True, None

        if isinstance(value, int):
            return True, value

        if isinstance(value, float):
            if value.is_integer():
                return True, int(value)

            return True, None

        return True, None

    if (
            isinstance(expression, UnaryExpression)
            and expression.operator in {"+", "-"}
    ):
        is_constant, value = _constant_array_index(
            expression.operand,
        )

        if not is_constant or value is None:
            return is_constant, None

        if expression.operator == "-":
            return True, -value

        return True, value

    return False, None


# ---------------------------------------------------------------------------
# Issue handling
# ---------------------------------------------------------------------------

def _add_issue(
    issues: list[RenderControllerGeometryIssue],
    controller: ResourceDefinition,
    expression: str,
    message: str,
    position: int | None = None,
) -> None:
    issues.append(
        RenderControllerGeometryIssue(
            controller=controller,
            expression=expression,
            message=message,
            position=position,
        ),
    )


# ---------------------------------------------------------------------------
# Geometry-array expansion
# ---------------------------------------------------------------------------

def _collect_geometry_candidates_from_statements(
    statements: tuple[Statement, ...],
    controller: ResourceDefinition,
    source_expression: str,
    candidates: list[_GeometryCandidate],
    issues: list[RenderControllerGeometryIssue],
    conditions: tuple[GeometryBranchCondition, ...] = (),
    array_selections: tuple[GeometryArraySelection, ...] = (),
    active_arrays: frozenset[str] = frozenset(),
    depth: int = 0,
) -> list[tuple[GeometryBranchCondition, ...]]:
    """
    Analyse statements in execution order.

    Returns the condition paths that can continue beyond this
    sequence without encountering a return.

    Return statements produce geometry candidates and terminate
    their respective execution paths.
    """

    if depth > _MAX_CONTROL_FLOW_DEPTH:
        _add_issue(
            issues,
            controller,
            source_expression,
            "Molang control-flow analysis exceeded the maximum "
            "scope depth.",
        )

        return []

    # Each entry represents one possible path that has not returned.
    active_paths = [conditions]

    for statement in statements:

        # ---------------------------------------------------------
        # Return statements
        # ---------------------------------------------------------

        if isinstance(statement, ReturnStatement):

            for path_conditions in active_paths:
                _collect_geometry_candidates(
                    expression=statement.value,
                    controller=controller,
                    source_expression=source_expression,
                    candidates=candidates,
                    issues=issues,
                    conditions=path_conditions,
                    array_selections=array_selections,
                    active_arrays=active_arrays,
                    depth=depth + 1,
                )

            # Every active path terminates at this return.
            return []

        # ---------------------------------------------------------
        # Unconditional nested blocks
        # ---------------------------------------------------------

        if isinstance(statement, BlockExpression):
            next_paths = []

            for path_conditions in active_paths:
                next_paths.extend(
                    _collect_geometry_candidates_from_statements(
                        statements=statement.statements,
                        controller=controller,
                        source_expression=source_expression,
                        candidates=candidates,
                        issues=issues,
                        conditions=path_conditions,
                        array_selections=array_selections,
                        active_arrays=active_arrays,
                        depth=depth + 1,
                    ),
                )

            active_paths = list(dict.fromkeys(next_paths))

            continue

        # ---------------------------------------------------------
        # Conditional blocks
        # ---------------------------------------------------------

        if (
                isinstance(statement, ConditionalExpression)
                and (
                isinstance(
                    statement.if_true,
                    BlockExpression,
                )
                or isinstance(
            statement.if_false,
            BlockExpression,
        )
        )
        ):
            next_paths = []

            for path_conditions in active_paths:

                branches = (
                    (True, statement.if_true),
                    (False, statement.if_false),
                )

                for expected, branch in branches:

                    branch_conditions = (
                        *path_conditions,
                        GeometryBranchCondition(
                            expression=statement.condition,
                            expected=expected,
                        ),
                    )

                    if isinstance(branch, BlockExpression):
                        # Analyse the block recursively.
                        #
                        # A return inside it produces a geometry
                        # candidate and removes that execution path.
                        #
                        # Paths that do not return remain active.
                        next_paths.extend(
                            _collect_geometry_candidates_from_statements(
                                statements=branch.statements,
                                controller=controller,
                                source_expression=source_expression,
                                candidates=candidates,
                                issues=issues,
                                conditions=branch_conditions,
                                array_selections=array_selections,
                                active_arrays=active_arrays,
                                depth=depth + 1,
                            ),
                        )

                    else:
                        # This branch does not contain a block.
                        # It remains a possible path for subsequent
                        # statements.
                        next_paths.append(
                            branch_conditions,
                        )

            # Remove exact duplicate paths while preserving order.
            active_paths = list(
                dict.fromkeys(next_paths),
            )

            if len(active_paths) > _MAX_CONTROL_FLOW_PATHS:
                _add_issue(
                    issues,
                    controller,
                    source_expression,
                    "Molang control-flow analysis exceeded the "
                    "maximum number of active paths.",
                )

                return []

            continue

        # ---------------------------------------------------------
        # Ordinary expressions
        # ---------------------------------------------------------

        # Assignments and ordinary expressions do not themselves
        # return a geometry value from the containing scope.
        #
        # They are intentionally not treated as geometry selections.
        # Continue analysing subsequent statements.

    return active_paths


def _get_geometry_array(
    controller: ResourceDefinition,
    array_identifier: str,
) -> tuple[list[object] | None, str | None]:
    """
    Retrieve a geometry array from a render-controller definition.

    Bedrock stores geometry arrays under:

        arrays.geometries
    """

    arrays = controller.data.get("arrays")

    if not isinstance(arrays, dict):
        return None, "missing_array"

    geometries = arrays.get("geometries")

    if not isinstance(geometries, dict):
        return None, "missing_array"

    values = geometries.get(array_identifier)

    if values is None:
        return None, "missing_array"

    if not isinstance(values, list):
        return None, "invalid_array_definition"

    return values, None


def _collect_geometry_candidates(
    expression: Expression,
    controller: ResourceDefinition,
    source_expression: str,
    candidates: list[_GeometryCandidate],
    issues: list[RenderControllerGeometryIssue],
    conditions: tuple[GeometryBranchCondition, ...] = (),
    array_selections: tuple[GeometryArraySelection, ...] = (),
    active_arrays: frozenset[str] = frozenset(),
    depth: int = 0,
) -> None:
    """
    Extract possible Geometry.<alias> selections from an expression.

    Conditional branches retain their conditions.

    Dynamic geometry-array indices are expanded conservatively: every
    valid array entry is considered a possible selection.
    """

    if depth > _MAX_ARRAY_EXPANSION_DEPTH:
        candidates.append(
            _GeometryCandidate(
                geometry_alias=None,
                conditions=conditions,
                array_selections=array_selections,
                status="maximum_expansion_depth",
            ),
        )

        _add_issue(
            issues,
            controller,
            source_expression,
            "Geometry-array expansion exceeded the maximum depth.",
        )
        return

    # ---------------------------------------------------------
    # Block expressions
    # ---------------------------------------------------------

    if isinstance(expression, BlockExpression):
        _collect_geometry_candidates_from_statements(
            statements=expression.statements,
            controller=controller,
            source_expression=source_expression,
            candidates=candidates,
            issues=issues,
            conditions=conditions,
            array_selections=array_selections,
            active_arrays=active_arrays,
            depth=depth + 1,
        )

        return

    # ---------------------------------------------------------
    # Conditional expressions
    # ---------------------------------------------------------

    if isinstance(expression, ConditionalExpression):
        true_conditions = (
            *conditions,
            GeometryBranchCondition(
                expression=expression.condition,
                expected=True,
            ),
        )

        false_conditions = (
            *conditions,
            GeometryBranchCondition(
                expression=expression.condition,
                expected=False,
            ),
        )

        _collect_geometry_candidates(
            expression=expression.if_true,
            controller=controller,
            source_expression=source_expression,
            candidates=candidates,
            issues=issues,
            conditions=true_conditions,
            array_selections=array_selections,
            active_arrays=active_arrays,
            depth=depth + 1,
        )

        _collect_geometry_candidates(
            expression=expression.if_false,
            controller=controller,
            source_expression=source_expression,
            candidates=candidates,
            issues=issues,
            conditions=false_conditions,
            array_selections=array_selections,
            active_arrays=active_arrays,
            depth=depth + 1,
        )

        return

    # ---------------------------------------------------------
    # Direct Geometry.<alias> references
    # ---------------------------------------------------------

    member_path = _member_path(expression)

    if (
            member_path is not None
            and len(member_path) == 2
            and member_path[0].casefold() == "geometry"
    ):
        candidates.append(
            _GeometryCandidate(
                geometry_alias=member_path[1],
                conditions=conditions,
                array_selections=array_selections,
            ),
        )
        return

    # ---------------------------------------------------------
    # Geometry-array references
    # ---------------------------------------------------------

    if isinstance(expression, ArrayAccess):
        array_path = _member_path(expression.array)

        if (
                array_path is None
                or len(array_path) != 2
                or array_path[0].casefold() != "array"
        ):
            candidates.append(
                _GeometryCandidate(
                    geometry_alias=None,
                    conditions=conditions,
                    array_selections=array_selections,
                    status="unsupported_array_expression",
                ),
            )

            _add_issue(
                issues,
                controller,
                source_expression,
                "Unsupported geometry-array reference.",
            )
            return

        array_identifier = ".".join(array_path)

        is_constant, constant_index = _constant_array_index(
            expression.index,
        )

        # Keep track of array selections, including selections that
        # could not be expanded because their declaration is invalid.
        array_values, array_error = _get_geometry_array(
            controller,
            array_identifier,
        )

        if array_error is not None:
            selection = GeometryArraySelection(
                identifier=array_identifier,
                index_expression=expression.index,
                selected_index=None,
            )

            candidates.append(
                _GeometryCandidate(
                    geometry_alias=None,
                    conditions=conditions,
                    array_selections=(
                        *array_selections,
                        selection,
                    ),
                    status=array_error,
                ),
            )

            _add_issue(
                issues,
                controller,
                source_expression,
                f"Could not resolve geometry array {array_identifier!r}: "
                f"{array_error}.",
            )
            return

        assert array_values is not None

        if not array_values:
            candidates.append(
                _GeometryCandidate(
                    geometry_alias=None,
                    conditions=conditions,
                    array_selections=(
                        *array_selections,
                        GeometryArraySelection(
                            identifier=array_identifier,
                            index_expression=expression.index,
                            selected_index=None,
                        ),
                    ),
                    status="empty_array",
                ),
            )

            _add_issue(
                issues,
                controller,
                source_expression,
                f"Geometry array {array_identifier!r} is empty.",
            )
            return

        # A constant index selects exactly one entry.
        if is_constant:
            if (
                    constant_index is None
                    or constant_index < 0
                    or constant_index >= len(array_values)
            ):
                candidates.append(
                    _GeometryCandidate(
                        geometry_alias=None,
                        conditions=conditions,
                        array_selections=(
                            *array_selections,
                            GeometryArraySelection(
                                identifier=array_identifier,
                                index_expression=expression.index,
                                selected_index=None,
                            ),
                        ),
                        status="invalid_array_index",
                    ),
                )

                _add_issue(
                    issues,
                    controller,
                    source_expression,
                    f"Invalid index for geometry array "
                    f"{array_identifier!r}.",
                )
                return

            selected_indices = (constant_index,)

        else:
            # A dynamic index may select any entry.
            selected_indices = range(len(array_values))

        # Prevent recursive array definitions from expanding forever.
        if array_identifier in active_arrays:
            candidates.append(
                _GeometryCandidate(
                    geometry_alias=None,
                    conditions=conditions,
                    array_selections=array_selections,
                    status="cyclic_array_reference",
                ),
            )

            _add_issue(
                issues,
                controller,
                source_expression,
                f"Cyclic geometry-array reference involving "
                f"{array_identifier!r}.",
            )
            return

        next_active_arrays = active_arrays | {array_identifier}

        for selected_index in selected_indices:
            item = array_values[selected_index]

            selection = GeometryArraySelection(
                identifier=array_identifier,
                index_expression=expression.index,
                selected_index=selected_index,
            )

            next_selections = (
                *array_selections,
                selection,
            )

            if not isinstance(item, str):
                candidates.append(
                    _GeometryCandidate(
                        geometry_alias=None,
                        conditions=conditions,
                        array_selections=next_selections,
                        status="invalid_array_item",
                    ),
                )

                _add_issue(
                    issues,
                    controller,
                    source_expression,
                    f"Entry {selected_index} in geometry array "
                    f"{array_identifier!r} is not a string.",
                )
                continue

            try:
                item_program = parse_molang(item)

            except MolangSyntaxError as exc:
                candidates.append(
                    _GeometryCandidate(
                        geometry_alias=None,
                        conditions=conditions,
                        array_selections=next_selections,
                        status="invalid_array_item",
                    ),
                )

                _add_issue(
                    issues,
                    controller,
                    item,
                    str(exc),
                    position=exc.position,
                )
                continue

            previous_count = len(candidates)

            if len(item_program.statements) == 1:
                item_statement = item_program.statements[0]

                if isinstance(item_statement, ReturnStatement):
                    _collect_geometry_candidates_from_statements(
                        statements=item_program.statements,
                        controller=controller,
                        source_expression=item,
                        candidates=candidates,
                        issues=issues,
                        conditions=conditions,
                        array_selections=next_selections,
                        active_arrays=next_active_arrays,
                        depth=depth + 1,
                    )

                else:
                    _collect_geometry_candidates(
                        expression=item_statement,
                        controller=controller,
                        source_expression=item,
                        candidates=candidates,
                        issues=issues,
                        conditions=conditions,
                        array_selections=next_selections,
                        active_arrays=next_active_arrays,
                        depth=depth + 1,
                    )

            else:
                _collect_geometry_candidates_from_statements(
                    statements=item_program.statements,
                    controller=controller,
                    source_expression=item,
                    candidates=candidates,
                    issues=issues,
                    conditions=conditions,
                    array_selections=next_selections,
                    active_arrays=next_active_arrays,
                    depth=depth + 1,
                )

            if len(candidates) == previous_count:
                candidates.append(
                    _GeometryCandidate(
                        geometry_alias=None,
                        conditions=conditions,
                        array_selections=next_selections,
                        status="no_geometry_reference",
                    ),
                )

                _add_issue(
                    issues,
                    controller,
                    item,
                    "Geometry-array entry contains no Geometry.<alias> "
                    "reference.",
                )

        return


# ---------------------------------------------------------------------------
# Subpack-aware resource resolution
# ---------------------------------------------------------------------------

def _visible_controller_definitions(
    index: ResourcePackIndex,
    controller: ResourceDefinition,
    owner: ResourceDefinition,
) -> list[ResourceDefinition]:
    """
    Find the controller definitions visible to an entity or attachable.

    An owner in a subpack uses its own subpack's controller definition
    when one exists. Otherwise, it falls back to the base-pack definition.

    A base-pack owner only uses base-pack definitions.
    """

    definitions = index.find(
        "render_controller",
        controller.identifier,
    )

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


def _get_controller_owners(
    index: ResourcePackIndex,
    controller: ResourceDefinition,
) -> list[tuple[ResourceDefinition, str | None]]:
    """
    Find each entity or attachable using this controller definition.

    Preserve the activation condition for each binding.

    The same owner may reference a controller more than once with
    different conditions, so deduplication must consider both owner
    and condition.
    """

    owners: list[
        tuple[ResourceDefinition, str | None]
    ] = []

    seen_owners: set[tuple[int, str | None]] = set()

    for reference in index.references:
        if (
                reference.relationship != "render_controller_binding"
                or reference.target_identifier != controller.identifier
                or reference.status not in {"resolved", "duplicate_target"}
        ):
            continue

        owner = reference.source

        visible_definitions = _visible_controller_definitions(
            index,
            controller,
            owner,
        )

        if not any(
                definition is controller
                        for definition in visible_definitions
        ):
            continue

        owner_key = (
            id(owner),
            reference.condition,
        )

        if owner_key in seen_owners:
            continue

        seen_owners.add(owner_key)

        owners.append(
            (
                owner,
                reference.condition,
            ),
        )

    return owners


def _get_geometry_definitions_for_owner(
    index: ResourcePackIndex,
    owner: ResourceDefinition,
    target_identifier: str,
) -> list[ResourceDefinition]:
    """
    Find geometry definitions visible to an owner.

    A subpack-specific definition takes precedence over the base-pack
    definition. Owners outside a subpack only use base-pack definitions.
    """

    definitions = index.find(
        "geometry",
        target_identifier,
    )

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


# ---------------------------------------------------------------------------
# Owner-specific resolution
# ---------------------------------------------------------------------------


def _resolve_candidate(
    index: ResourcePackIndex,
    controller: ResourceDefinition,
    owner: ResourceDefinition | None,
    activation_condition: str | None,
    candidate: _GeometryCandidate,
) -> RenderControllerGeometryResolution:
    """Resolve one candidate in one owner's geometry-mapping context."""

    if candidate.status is not None:
        return RenderControllerGeometryResolution(
            owner=owner,
            controller=controller,
            geometry_alias=candidate.geometry_alias,
            target_identifier=None,
            target_definition=None,
            status=candidate.status,
            activation_condition=activation_condition,
            conditions=candidate.conditions,
            array_selections=candidate.array_selections,
        )

    if owner is None:
        return RenderControllerGeometryResolution(
            owner=None,
            controller=controller,
            geometry_alias=candidate.geometry_alias,
            target_identifier=None,
            target_definition=None,
            status="unbound_controller",
            activation_condition=None,
            conditions=candidate.conditions,
            array_selections=candidate.array_selections,
        )

    if candidate.geometry_alias is None:
        return RenderControllerGeometryResolution(
            owner=owner,
            controller=controller,
            geometry_alias=None,
            target_identifier=None,
            target_definition=None,
            status="no_geometry_reference",
            activation_condition=activation_condition,
            conditions=candidate.conditions,
            array_selections=candidate.array_selections,
        )

    # Resolve the Geometry.<alias> key against this owner only.
    alias_bindings = [
        reference
        for reference in index.references
        if (
                reference.relationship == "geometry_binding"
                and reference.source is owner
                and reference.context == candidate.geometry_alias
        )
    ]

    if not alias_bindings:
        return RenderControllerGeometryResolution(
            owner=owner,
            controller=controller,
            geometry_alias=candidate.geometry_alias,
            target_identifier=None,
            target_definition=None,
            status="missing_alias",
            activation_condition=activation_condition,
            conditions=candidate.conditions,
            array_selections=candidate.array_selections,
        )

    if len(alias_bindings) > 1:
        return RenderControllerGeometryResolution(
            owner=owner,
            controller=controller,
            geometry_alias=candidate.geometry_alias,
            target_identifier=None,
            target_definition=None,
            status="ambiguous_alias",
            activation_condition=activation_condition,
            conditions=candidate.conditions,
            array_selections=candidate.array_selections,
        )

    binding = alias_bindings[0]
    target_identifier = binding.target_identifier

    geometry_definitions = _get_geometry_definitions_for_owner(
        index,
        owner,
        target_identifier,
    )

    if not geometry_definitions:
        status = "missing_target"
        target_definition = None

    elif len(geometry_definitions) > 1:
        status = "duplicate_target"
        target_definition = None

    else:
        status = "resolved"
        target_definition = geometry_definitions[0]

    return RenderControllerGeometryResolution(
        owner=owner,
        controller=controller,
        geometry_alias=candidate.geometry_alias,
        target_identifier=target_identifier,
        target_definition=target_definition,
        status=status,
        activation_condition=activation_condition,
        conditions=candidate.conditions,
        array_selections=candidate.array_selections,
    )


# ---------------------------------------------------------------------------
# Public analysis function
# ---------------------------------------------------------------------------

def analyze_render_controller_geometry(
    index: ResourcePackIndex,
) -> RenderControllerGeometryAnalysis:
    """
    Analyse the possible geometry selections of every render controller.

    The resource-pack index is never modified.
    """

    resolutions: list[RenderControllerGeometryResolution] = []
    issues: list[RenderControllerGeometryIssue] = []

    for controller in index.definitions_of("render_controller"):
        if "geometry" not in controller.data:
            continue

        geometry_expression = controller.data["geometry"]

        if (
                not isinstance(geometry_expression, str)
                or not geometry_expression.strip()
        ):
            _add_issue(
                issues,
                controller,
                repr(geometry_expression),
                "Render-controller geometry must be a non-empty string.",
            )
            continue

        try:
            program = parse_molang(geometry_expression)

        except MolangSyntaxError as exc:
            _add_issue(
                issues,
                controller,
                geometry_expression,
                str(exc),
                position=exc.position,
            )
            continue

        candidates: list[_GeometryCandidate] = []

        if len(program.statements) == 1:
            statement = program.statements[0]

            if isinstance(statement, ReturnStatement):
                _collect_geometry_candidates_from_statements(
                    statements=program.statements,
                    controller=controller,
                    source_expression=geometry_expression,
                    candidates=candidates,
                    issues=issues,
                )

            else:
                _collect_geometry_candidates(
                    expression=statement,
                    controller=controller,
                    source_expression=geometry_expression,
                    candidates=candidates,
                    issues=issues,
                )

        else:
            _collect_geometry_candidates_from_statements(
                statements=program.statements,
                controller=controller,
                source_expression=geometry_expression,
                candidates=candidates,
                issues=issues,
            )

        if not candidates:
            _add_issue(
                issues,
                controller,
                geometry_expression,
                "No Geometry.<alias> reference or supported geometry "
                "array was found.",
            )
            continue

        owners = _get_controller_owners(
            index,
            controller,
        )

        if not owners:
            for candidate in candidates:
                resolutions.append(
                    _resolve_candidate(
                        index,
                        controller,
                        None,
                        None,
                        candidate,
                    ),
                )

            continue

        for owner, activation_condition in owners:
            for candidate in candidates:
                resolutions.append(
                    _resolve_candidate(
                        index,
                        controller,
                        owner,
                        activation_condition,
                        candidate,
                    ),
                )

    return RenderControllerGeometryAnalysis(
        resolutions=tuple(resolutions),
        issues=tuple(issues),
    )
