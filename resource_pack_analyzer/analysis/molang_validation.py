"""Molang validation and failure aggregation."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from ..models import (
    MolangUse,
    ResourcePackIndex,
)
from ..parsers import (
    MolangSyntaxError,
    parse_molang,
)
from .molang_scripts import coalesce_molang_uses


@dataclass(frozen=True, slots=True)
class MolangValidationFailure:
    """A unique expression that could not be parsed."""

    expression: str
    status: str

    message: str
    position: int | None

    occurrence_count: int

    purpose_counts: tuple[tuple[str, int], ...]

    occurrences: tuple[MolangUse, ...]


@dataclass(frozen=True, slots=True)
class MolangValidationAnalysis:
    """Summary of Molang parsing across one resource-pack index."""

    total_occurrences: int

    unique_expressions: int

    parsed_unique_expressions: int

    parser_rejected_unique_expressions: int

    parser_limit_unique_expressions: int

    failed_occurrences: int

    failures: tuple[MolangValidationFailure, ...]


def analyze_molang(
    index: ResourcePackIndex,
) -> MolangValidationAnalysis:
    """
    Validate unique Molang expressions.

    Repeated expressions are parsed once and their source occurrences
    are grouped.

    This function validates syntax only. It does not evaluate Molang,
    resolve query functions, inspect runtime values or establish
    Minecraft engine compatibility.
    """

    uses = coalesce_molang_uses(
        index.molang_uses,
    )

    # ---------------------------------------------------------
    # Group uses by exact expression
    # ---------------------------------------------------------

    occurrences_by_expression: dict[
        str,
        list[MolangUse],
    ] = {}

    for use in uses:
        occurrences_by_expression.setdefault(
            use.expression,
            [],
        ).append(use)

    # ---------------------------------------------------------
    # Validate unique expressions
    # ---------------------------------------------------------

    failures: list[MolangValidationFailure] = []

    parsed_unique = 0
    parser_rejected_unique = 0
    parser_limit_unique = 0

    failed_occurrences = 0

    for expression, occurrences in occurrences_by_expression.items():
        try:
            parse_molang(expression)

        except MolangSyntaxError as exc:
            status = "parser_rejected"
            message = exc.message
            error_position = exc.position

            parser_rejected_unique += 1
            failed_occurrences += len(occurrences)

        except RecursionError:
            status = "parser_limit"

            message = (
                "Python recursion limit reached while parsing."
            )

            error_position = None

            parser_limit_unique += 1
            failed_occurrences += len(occurrences)

        else:
            parsed_unique += 1
            continue

        purpose_counts = Counter(
            use.purpose
                for use in occurrences
        )

        failures.append(
            MolangValidationFailure(
                expression=expression,
                status=status,
                message=message,
                position=error_position,
                occurrence_count=len(occurrences),
                purpose_counts=tuple(
                    sorted(purpose_counts.items()),
                ),
                occurrences=tuple(occurrences),
            ),
        )

    # ---------------------------------------------------------
    # Return immutable analysis result
    # ---------------------------------------------------------

    return MolangValidationAnalysis(
        total_occurrences=len(uses),
        unique_expressions=len(occurrences_by_expression),
        parsed_unique_expressions=parsed_unique,
        parser_rejected_unique_expressions=parser_rejected_unique,
        parser_limit_unique_expressions=parser_limit_unique,
        failed_occurrences=failed_occurrences,
        failures=tuple(failures),
    )
