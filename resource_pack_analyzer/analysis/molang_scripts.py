"""Reconstruction of Molang scripts split across JSON array entries."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from ..models import MolangUse

SCRIPT_PURPOSES = frozenset({
    "entity_initialize",
    "entity_pre_animation",
})


@dataclass(frozen=True, slots=True)
class MolangScriptExpression:
    """One logical expression reconstructed from script entries."""

    expression: str
    start_index: int
    end_index: int
    is_complete: bool


def scan_braces(source: str) -> tuple[int, int]:
    """
    Scan brace depth while ignoring strings and comments.

    Returns:
        final_depth:
            Net brace-depth change.

        minimum_depth:
            Lowest depth reached during the scan.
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

        # -----------------------------------------------------
        # Comments
        # -----------------------------------------------------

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

        # -----------------------------------------------------
        # Strings
        # -----------------------------------------------------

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

        # -----------------------------------------------------
        # Comment starts
        # -----------------------------------------------------

        if character == "/" and next_character == "/":
            line_comment = True
            position += 2
            continue

        if character == "/" and next_character == "*":
            block_comment = True
            position += 2
            continue

        # -----------------------------------------------------
        # Braces
        # -----------------------------------------------------

        if character == "{":
            depth += 1

        elif character == "}":
            depth -= 1
            minimum_depth = min(minimum_depth, depth)

        position += 1

    return depth, minimum_depth


def iter_script_expressions(
    expressions: Iterable[str],
) -> Iterator[MolangScriptExpression]:
    """
    Reconstruct logical expressions from script array entries.

    Ordinary expressions remain separate.

    Expressions containing an open brace scope are accumulated
    until the corresponding closing brace is reached.
    """

    pending: list[str] = []

    pending_start: int | None = None

    brace_depth = 0
    minimum_depth = 0

    for position, expression in enumerate(expressions):
        if not isinstance(expression, str):
            continue

        expression_depth, expression_minimum = scan_braces(
            expression,
        )

        # -----------------------------------------------------
        # No expression is currently being accumulated
        # -----------------------------------------------------

        if not pending:
            if expression_depth > 0:
                pending = [expression]
                pending_start = position

                brace_depth = expression_depth
                minimum_depth = expression_minimum

                continue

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

        # -----------------------------------------------------
        # Continue accumulating an open block
        # -----------------------------------------------------

        pending.append(expression)

        minimum_depth = min(
            minimum_depth,
            brace_depth + expression_minimum,
        )

        brace_depth += expression_depth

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

    # ---------------------------------------------------------
    # An unfinished block must not be discarded
    # ---------------------------------------------------------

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
    Reconstruct multi-entry entity scripts.

    The original ResourcePackIndex collection is never modified.

    Only entity initialize and pre_animation scripts are coalesced.
    Other expressions retain their original representation.
    """

    uses = list(uses)

    result: list[MolangUse] = []

    position = 0

    while position < len(uses):
        current = uses[position]

        if current.purpose not in SCRIPT_PURPOSES:
            result.append(current)
            position += 1
            continue

        # -----------------------------------------------------
        # Gather consecutive entries from the same script
        # -----------------------------------------------------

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

        # -----------------------------------------------------
        # Reconstruct expressions
        # -----------------------------------------------------

        expressions = (
            use.expression
            for use in group
        )

        for script_expression in iter_script_expressions(
                expressions,
        ):
            original_uses = group[
                script_expression.start_index:
                script_expression.end_index + 1
            ]

            first_use = original_uses[0]
            last_use = original_uses[-1]

            # A single-entry expression needs no reconstruction.
            if len(original_uses) == 1:
                result.append(
                    MolangUse(
                        source=first_use.source,
                        purpose=first_use.purpose,
                        expression=script_expression.expression,
                        context=first_use.context,
                        json_paths=first_use.json_paths,
                        script_complete=script_expression.is_complete,
                    ),
                )
                continue

            json_paths = tuple(
                path
                    for use in original_uses
                    for path in use.json_paths
            )

            start_context = (
                first_use.context
                if first_use.context is not None
                else str(script_expression.start_index)
            )

            end_context = (
                last_use.context
                if last_use.context is not None
                else str(script_expression.end_index)
            )

            result.append(
                MolangUse(
                    source=source,
                    purpose=purpose,
                    expression=script_expression.expression,
                    context=f"{start_context}-{end_context}",
                    json_paths=json_paths,
                    script_complete=script_expression.is_complete,
                ),
            )

    return result
