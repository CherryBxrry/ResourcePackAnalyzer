from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from ..models import MolangUse


@dataclass(frozen=True, slots=True)
class MolangScriptExpression:
    """A logical Molang expression reconstructed from script entries."""

    expression: str
    start_index: int
    end_index: int
    is_complete: bool


SCRIPT_PURPOSES = {
    "entity_initialize",
    "entity_pre_animation",
}


def _scan_braces(source: str) -> tuple[int, int]:
    """
    Count braces while ignoring braces inside strings and comments.

    Returns:
        A tuple containing:
            - The final brace-depth change.
            - The lowest brace depth reached while scanning.

    The second value helps detect malformed closing braces.
    """

    depth = 0
    minimum_depth = 0

    quote: str | None = None
    escaped = False

    line_comment = False
    block_comment = False

    position = 0

    while position < len(source):
        character = source[position]
        next_character = (
            source[position + 1]
            if position + 1 < len(source)
            else ""
        )

        # ---------------------------------------------------------
        # Comments
        # ---------------------------------------------------------

        if line_comment:
            if character in "\r\n":
                line_comment = False

            position += 1
            continue

        if block_comment:
            if character == "*" and next_character == "/":
                block_comment = False
                position += 2
                continue

            position += 1
            continue

        # ---------------------------------------------------------
        # String literals
        # ---------------------------------------------------------

        if quote is not None:
            if escaped:
                escaped = False

            elif character == "\\":
                escaped = True

            elif character == quote:
                quote = None

            position += 1
            continue

        if character in {"'", '"'}:
            quote = character
            position += 1
            continue

        # ---------------------------------------------------------
        # Comment starts
        # ---------------------------------------------------------

        if character == "/" and next_character == "/":
            line_comment = True
            position += 2
            continue

        if character == "/" and next_character == "*":
            block_comment = True
            position += 2
            continue

        # ---------------------------------------------------------
        # Brace tracking
        # ---------------------------------------------------------

        if character == "{":
            depth += 1

        elif character == "}":
            depth -= 1
            minimum_depth = min(minimum_depth, depth)

        position += 1

    return depth, minimum_depth


def iter_molang_script_expressions(
    expressions: Iterable[str],
) -> Iterator[MolangScriptExpression]:
    """
    Reconstruct logical expressions from a sequence of script entries.

    Ordinary entries remain independent expressions.

    Entries that open a brace scope are accumulated until the
    corresponding closing brace is encountered.
    """

    pending: list[str] = []

    pending_start: int | None = None
    brace_depth = 0
    minimum_depth = 0

    for position, expression in enumerate(expressions):
        if not isinstance(expression, str):
            continue

        expression_depth, expression_minimum = _scan_braces(
            expression,
        )

        # ---------------------------------------------------------
        # No block is currently being accumulated.
        # ---------------------------------------------------------

        if not pending:
            if expression_depth > 0:
                pending = [expression]
                pending_start = position
                brace_depth = expression_depth
                minimum_depth = expression_minimum

                continue

            # A standalone expression, including a malformed
            # unmatched closing brace, remains independently
            # identifiable.
            yield MolangScriptExpression(
                expression=expression.strip(),
                start_index=position,
                end_index=position,
                is_complete=(
                        expression_depth == 0
                        and expression_minimum >= 0
                ),
            )

            continue

        # ---------------------------------------------------------
        # A block is already open.
        # ---------------------------------------------------------

        pending.append(expression)

        minimum_depth = min(
            minimum_depth,
            brace_depth + expression_minimum,
        )

        brace_depth += expression_depth

        # The block has closed, or an invalid closing brace
        # has taken the depth below zero.
        if brace_depth <= 0:
            assert pending_start is not None

            yield MolangScriptExpression(
                expression="\n".join(pending).strip(),
                start_index=pending_start,
                end_index=position,
                is_complete=(
                        brace_depth == 0
                        and minimum_depth >= 0
                ),
            )

            pending = []
            pending_start = None
            brace_depth = 0
            minimum_depth = 0

    # -------------------------------------------------------------
    # An unfinished block remains at the end of the script.
    # Do not silently discard it.
    # -------------------------------------------------------------

    if pending:
        assert pending_start is not None

        yield MolangScriptExpression(
            expression="\n".join(pending).strip(),
            start_index=pending_start,
            end_index=pending_start + len(pending) - 1,
            is_complete=False,
        )


def coalesce_molang_uses(
    uses: Iterable[MolangUse],
) -> list[MolangUse]:
    """
    Combine multi-entry entity script blocks for validation.

    The original ResourcePackIndex.molang_uses collection is not
    modified. A new list is returned for the validation pipeline.

    Only entity initialize and pre_animation entries are coalesced.
    Other Molang uses retain their existing behaviour.
    """

    uses = list(uses)
    result: list[MolangUse] = []

    position = 0

    while position < len(uses):
        current = uses[position]

        # Do not change controller conditions, animation expressions,
        # render-controller expressions, or other Molang uses.
        if current.purpose not in SCRIPT_PURPOSES:
            result.append(current)
            position += 1
            continue

        # ---------------------------------------------------------
        # Collect consecutive entries from the same source and
        # script purpose.
        # ---------------------------------------------------------

        group: list[MolangUse] = []

        source = current.source
        purpose = current.purpose

        while position < len(uses):
            candidate = uses[position]

            if candidate.source is not source:
                break

            if candidate.purpose != purpose:
                break

            group.append(candidate)
            position += 1

        # ---------------------------------------------------------
        # Reconstruct complete script expressions.
        # ---------------------------------------------------------

        expressions = (
            use.expression
            for use in group
        )

        for script_expression in iter_molang_script_expressions(
                expressions,
        ):
            first_use = group[script_expression.start_index]
            last_use = group[script_expression.end_index]

            # Retain the original context for an ordinary,
            # single-entry expression.
            if (
                    script_expression.start_index
                    == script_expression.end_index
            ):
                result.append(first_use)
                continue

            # For a reconstructed block, record the original range.
            start_context = first_use.context or str(
                script_expression.start_index,
            )
            end_context = last_use.context or str(
                script_expression.end_index,
            )

            # Retain every original JSON location contributing to
            # this reconstructed script expression.
            combined_uses = group[
                script_expression.start_index:
                script_expression.end_index + 1
            ]

            json_paths = tuple(
                json_path
                    for use in combined_uses
                    for json_path in use.json_paths
            )

            result.append(
                MolangUse(
                    source=source,
                    purpose=purpose,
                    expression=script_expression.expression,
                    context=f"{start_context}-{end_context}",
                    json_paths=json_paths,
                ),
            )

    return result
