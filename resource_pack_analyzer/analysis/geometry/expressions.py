"""Geometry selection extraction from Molang ASTs."""

from __future__ import annotations

from ...models import ResourceDefinition
from ...parsers import (
    ArrayAccess,
    BlockExpression,
    ConditionalExpression,
    Expression,
    Identifier,
    Literal,
    MemberAccess,
    MolangSyntaxError,
    Program,
    ReturnStatement,
    Statement,
    UnaryExpression,
    parse_molang,
)
from .models import (
    GeometryArraySelection,
    GeometryBranchCondition,
    GeometryCandidate,
    GeometryIssue,
)

MAX_ARRAY_DEPTH = 32
MAX_CONTROL_FLOW_DEPTH = 32
MAX_CONTROL_FLOW_PATHS = 4096


def member_path(
    expression: Expression,
) -> tuple[str, ...] | None:
    """Convert an identifier/member-access expression into a path."""

    if isinstance(expression, Identifier):
        return (expression.name,)

    if isinstance(expression, MemberAccess):
        base = member_path(expression.base)

        if base is None:
            return None

        return (*base, expression.property)

    return None


def constant_array_index(
    expression: Expression,
) -> tuple[bool, int | None]:
    """
    Determine whether an array index is a constant integer.

    Returns:
        (True, value) when the value is a known integer.

        (True, None) when the value is constant but invalid.

        (False, None) when the expression is dynamic.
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
        is_constant, value = constant_array_index(
            expression.operand,
        )

        if not is_constant or value is None:
            return is_constant, None

        if expression.operator == "-":
            return True, -value

        return True, value

    return False, None


def add_issue(
    issues: list[GeometryIssue],
    controller: ResourceDefinition,
    expression: str,
    message: str,
    position: int | None = None,
) -> None:
    """Record a geometry-analysis issue."""

    issues.append(
        GeometryIssue(
            controller=controller,
            expression=expression,
            message=message,
            position=position,
        ),
    )


def get_geometry_array(
    controller: ResourceDefinition,
    identifier: str,
) -> tuple[list[object] | None, str | None]:
    """Retrieve a declared render-controller geometry array."""

    arrays = controller.data.get("arrays")

    if not isinstance(arrays, dict):
        return None, "missing_array"

    geometries = arrays.get("geometries")

    if not isinstance(geometries, dict):
        return None, "missing_array"

    values = geometries.get(identifier)

    if values is None:
        return None, "missing_array"

    if not isinstance(values, list):
        return None, "invalid_array_definition"

    return values, None


def collect_geometry_candidates(
    expression: Expression,
    controller: ResourceDefinition,
    source_expression: str,
    candidates: list[GeometryCandidate],
    issues: list[GeometryIssue],
    *,
    conditions: tuple[GeometryBranchCondition, ...] = (),
    array_selections: tuple[GeometryArraySelection, ...] = (),
    active_arrays: frozenset[str] = frozenset(),
    depth: int = 0,
) -> None:
    """Extract possible Geometry aliases from an expression."""

    if depth > MAX_ARRAY_DEPTH:
        candidates.append(
            GeometryCandidate(
                geometry_alias=None,
                conditions=conditions,
                array_selections=array_selections,
                status="maximum_expansion_depth",
            ),
        )

        add_issue(
            issues,
            controller,
            source_expression,
            "Geometry-array expansion exceeded the maximum depth.",
        )
        return

    # ---------------------------------------------------------
    # Blocks
    # ---------------------------------------------------------

    if isinstance(expression, BlockExpression):
        collect_geometry_candidates_from_statements(
            expression.statements,
            controller,
            source_expression,
            candidates,
            issues,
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
        collect_geometry_candidates(
            expression.if_true,
            controller,
            source_expression,
            candidates,
            issues,
            conditions=(
                *conditions,
                GeometryBranchCondition(
                    expression=expression.condition,
                    expected=True,
                ),
            ),
            array_selections=array_selections,
            active_arrays=active_arrays,
            depth=depth + 1,
        )

        collect_geometry_candidates(
            expression.if_false,
            controller,
            source_expression,
            candidates,
            issues,
            conditions=(
                *conditions,
                GeometryBranchCondition(
                    expression=expression.condition,
                    expected=False,
                ),
            ),
            array_selections=array_selections,
            active_arrays=active_arrays,
            depth=depth + 1,
        )

        return

    # ---------------------------------------------------------
    # Direct Geometry.<alias>
    # ---------------------------------------------------------

    path = member_path(expression)

    if (
            path is not None
            and len(path) == 2
            and path[0].casefold() == "geometry"
    ):
        candidates.append(
            GeometryCandidate(
                geometry_alias=path[1],
                conditions=conditions,
                array_selections=array_selections,
            ),
        )
        return

    # ---------------------------------------------------------
    # Geometry-array access
    # ---------------------------------------------------------

    if not isinstance(expression, ArrayAccess):
        return

    array_path = member_path(expression.array)

    if (
            array_path is None
            or len(array_path) != 2
            or array_path[0].casefold() != "array"
    ):
        candidates.append(
            GeometryCandidate(
                geometry_alias=None,
                conditions=conditions,
                array_selections=array_selections,
                status="unsupported_array_expression",
            ),
        )

        add_issue(
            issues,
            controller,
            source_expression,
            "Unsupported geometry-array reference.",
        )
        return

    array_identifier = ".".join(array_path)

    selection = GeometryArraySelection(
        identifier=array_identifier,
        index_expression=expression.index,
        selected_index=None,
    )

    array_values, array_error = get_geometry_array(
        controller,
        array_identifier,
    )

    if array_error is not None:
        candidates.append(
            GeometryCandidate(
                geometry_alias=None,
                conditions=conditions,
                array_selections=(
                    *array_selections,
                    selection,
                ),
                status=array_error,
            ),
        )

        add_issue(
            issues,
            controller,
            source_expression,
            (
                f"Could not resolve geometry array "
                f"{array_identifier!r}: {array_error}."
            ),
        )
        return

    assert array_values is not None

    if not array_values:
        candidates.append(
            GeometryCandidate(
                geometry_alias=None,
                conditions=conditions,
                array_selections=(
                    *array_selections,
                    selection,
                ),
                status="empty_array",
            ),
        )

        add_issue(
            issues,
            controller,
            source_expression,
            f"Geometry array {array_identifier!r} is empty.",
        )
        return

    # ---------------------------------------------------------
    # Static or dynamic index selection
    # ---------------------------------------------------------

    is_constant, constant_index = constant_array_index(
        expression.index,
    )

    if is_constant:
        if (
                constant_index is None
                or constant_index < 0
                or constant_index >= len(array_values)
        ):
            candidates.append(
                GeometryCandidate(
                    geometry_alias=None,
                    conditions=conditions,
                    array_selections=(
                        *array_selections,
                        selection,
                    ),
                    status="invalid_array_index",
                ),
            )

            add_issue(
                issues,
                controller,
                source_expression,
                f"Invalid index for geometry array {array_identifier!r}.",
            )
            return

        selected_indices = (constant_index,)

    else:
        # A dynamic index may select any valid item.
        selected_indices = range(len(array_values))

    # ---------------------------------------------------------
    # Prevent recursive array definitions
    # ---------------------------------------------------------

    if array_identifier in active_arrays:
        candidates.append(
            GeometryCandidate(
                geometry_alias=None,
                conditions=conditions,
                array_selections=array_selections,
                status="cyclic_array_reference",
            ),
        )

        add_issue(
            issues,
            controller,
            source_expression,
            f"Cyclic geometry-array reference: {array_identifier!r}.",
        )
        return

    next_active_arrays = active_arrays | {array_identifier}

    for selected_index in selected_indices:
        item = array_values[selected_index]

        selected = GeometryArraySelection(
            identifier=array_identifier,
            index_expression=expression.index,
            selected_index=selected_index,
        )

        selections = (
            *array_selections,
            selected,
        )

        if not isinstance(item, str):
            candidates.append(
                GeometryCandidate(
                    geometry_alias=None,
                    conditions=conditions,
                    array_selections=selections,
                    status="invalid_array_item",
                ),
            )

            add_issue(
                issues,
                controller,
                source_expression,
                (
                    f"Entry {selected_index} in array "
                    f"{array_identifier!r} is not a string."
                ),
            )
            continue

        try:
            program = parse_molang(item)

        except MolangSyntaxError as exc:
            candidates.append(
                GeometryCandidate(
                    geometry_alias=None,
                    conditions=conditions,
                    array_selections=selections,
                    status="invalid_array_item",
                ),
            )

            add_issue(
                issues,
                controller,
                item,
                exc.message,
                exc.position,
            )
            continue

        previous_count = len(candidates)

        process_geometry_program(
            program,
            controller,
            item,
            candidates,
            issues,
            conditions=conditions,
            array_selections=selections,
            active_arrays=next_active_arrays,
        )

        if len(candidates) == previous_count:
            candidates.append(
                GeometryCandidate(
                    geometry_alias=None,
                    conditions=conditions,
                    array_selections=selections,
                    status="no_geometry_reference",
                ),
            )

            add_issue(
                issues,
                controller,
                item,
                "Geometry-array entry contains no Geometry.<alias> reference.",
            )


def collect_geometry_candidates_from_statements(
    statements: tuple[Statement, ...],
    controller: ResourceDefinition,
    source_expression: str,
    candidates: list[GeometryCandidate],
    issues: list[GeometryIssue],
    *,
    conditions: tuple[GeometryBranchCondition, ...] = (),
    array_selections: tuple[GeometryArraySelection, ...] = (),
    active_arrays: frozenset[str] = frozenset(),
    depth: int = 0,
) -> list[tuple[GeometryBranchCondition, ...]]:
    """
    Process statements in execution order.

    Return statements produce geometry candidates and terminate
    their execution paths.

    Paths that do not return remain active for subsequent statements.
    """

    if depth > MAX_CONTROL_FLOW_DEPTH:
        add_issue(
            issues,
            controller,
            source_expression,
            "Molang control-flow analysis exceeded maximum scope depth.",
        )
        return []

    active_paths = [conditions]

    for statement in statements:
        # -----------------------------------------------------
        # Return statement
        # -----------------------------------------------------

        if isinstance(statement, ReturnStatement):
            for path_conditions in active_paths:
                collect_geometry_candidates(
                    statement.value,
                    controller,
                    source_expression,
                    candidates,
                    issues,
                    conditions=path_conditions,
                    array_selections=array_selections,
                    active_arrays=active_arrays,
                    depth=depth + 1,
                )

            return []

        # -----------------------------------------------------
        # Unconditional block
        # -----------------------------------------------------

        if isinstance(statement, BlockExpression):
            next_paths = []

            for path_conditions in active_paths:
                next_paths.extend(
                    collect_geometry_candidates_from_statements(
                        statement.statements,
                        controller,
                        source_expression,
                        candidates,
                        issues,
                        conditions=path_conditions,
                        array_selections=array_selections,
                        active_arrays=active_arrays,
                        depth=depth + 1,
                    ),
                )

            active_paths = list(dict.fromkeys(next_paths))
            continue

        # -----------------------------------------------------
        # Conditional blocks
        # -----------------------------------------------------

        if isinstance(statement, ConditionalExpression) and (
                isinstance(statement.if_true, BlockExpression)
                or isinstance(statement.if_false, BlockExpression)
        ):
            next_paths = []

            for path_conditions in active_paths:
                for expected, branch in (
                        (True, statement.if_true),
                        (False, statement.if_false),
                ):
                    branch_conditions = (
                        *path_conditions,
                        GeometryBranchCondition(
                            expression=statement.condition,
                            expected=expected,
                        ),
                    )

                    if isinstance(branch, BlockExpression):
                        next_paths.extend(
                            collect_geometry_candidates_from_statements(
                                branch.statements,
                                controller,
                                source_expression,
                                candidates,
                                issues,
                                conditions=branch_conditions,
                                array_selections=array_selections,
                                active_arrays=active_arrays,
                                depth=depth + 1,
                            ),
                        )

                    else:
                        next_paths.append(branch_conditions)

            active_paths = list(dict.fromkeys(next_paths))

            if len(active_paths) > MAX_CONTROL_FLOW_PATHS:
                add_issue(
                    issues,
                    controller,
                    source_expression,
                    (
                        "Molang control-flow analysis exceeded "
                        "the maximum number of active paths."
                    ),
                )
                return []

            continue

        # -----------------------------------------------------
        # Ordinary expression
        # -----------------------------------------------------

        for path_conditions in active_paths:
            collect_geometry_candidates(
                statement,
                controller,
                source_expression,
                candidates,
                issues,
                conditions=path_conditions,
                array_selections=array_selections,
                active_arrays=active_arrays,
                depth=depth + 1,
            )

    return active_paths


def process_geometry_program(
    program: Program,
    controller: ResourceDefinition,
    source_expression: str,
    candidates: list[GeometryCandidate],
    issues: list[GeometryIssue],
    *,
    conditions: tuple[GeometryBranchCondition, ...] = (),
    array_selections: tuple[GeometryArraySelection, ...] = (),
    active_arrays: frozenset[str] = frozenset(),
) -> None:
    """Process a complete parsed geometry expression."""

    if len(program.statements) == 1:
        statement = program.statements[0]

        if isinstance(statement, ReturnStatement):
            collect_geometry_candidates_from_statements(
                program.statements,
                controller,
                source_expression,
                candidates,
                issues,
                conditions=conditions,
                array_selections=array_selections,
                active_arrays=active_arrays,
            )

        else:
            collect_geometry_candidates(
                statement,
                controller,
                source_expression,
                candidates,
                issues,
                conditions=conditions,
                array_selections=array_selections,
                active_arrays=active_arrays,
            )

        return

    collect_geometry_candidates_from_statements(
        program.statements,
        controller,
        source_expression,
        candidates,
        issues,
        conditions=conditions,
        array_selections=array_selections,
        active_arrays=active_arrays,
    )
