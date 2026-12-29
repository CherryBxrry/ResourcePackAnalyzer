from collections import Counter
from dataclasses import dataclass

from ..models import (
    MolangUse,
    ResourcePackIndex,
)
from .molang_scripts import coalesce_molang_uses
from ..parsers.molang import (
    MolangSyntaxError,
    parse_molang,
)


@dataclass(frozen=True, slots=True)
class MolangValidationFailure:
    """A unique Molang expression rejected by the current parser."""

    expression: str

    # parser_rejected or parser_limit
    status: str

    message: str

    position: int | None

    # Number of source occurrences sharing this expression.
    occurrence_count: int

    # Purpose -> occurrence count.
    purpose_counts: tuple[tuple[str, int], ...]

    # Original occurrences, including their source locations.
    occurrences: tuple[MolangUse, ...] = ()


@dataclass(frozen=True, slots=True)
class MolangValidationAnalysis:
    """Results of validating unique Molang expressions in an index."""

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
    Parse each unique Molang expression exactly once.

    Repeated occurrences are grouped by their exact source string.

    A parser rejection does not necessarily mean that an expression
    is invalid Molang. It may use syntax not currently supported by
    this project's parser.

    This function does not evaluate expressions or validate query
    functions, variable names or runtime behaviour.
    """

    # ---------------------------------------------------------
    # Coalesce multi-entry script expressions
    # ---------------------------------------------------------

    molang_uses = coalesce_molang_uses(
        index.molang_uses,
    )

    # ---------------------------------------------------------
    # Group occurrences by exact expression
    # ---------------------------------------------------------

    occurrences_by_expression = {}

    for use in molang_uses:
        occurrences_by_expression.setdefault(
            use.expression,
            [],
        ).append(use)

    # ---------------------------------------------------------
    # Parse each unique expression
    # ---------------------------------------------------------

    failures = []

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
            position = exc.position

            parser_rejected_unique += 1
            failed_occurrences += len(occurrences)

        except RecursionError:
            status = "parser_limit"
            message = "Python recursion limit reached while parsing."
            position = None

            parser_limit_unique += 1
            failed_occurrences += len(occurrences)

        else:
            parsed_unique += 1
            continue

        # -----------------------------------------------------
        # Preserve the source-purpose distribution
        # -----------------------------------------------------

        purpose_counts = Counter(
            use.purpose
                for use in occurrences
        )

        failures.append(
            MolangValidationFailure(
                expression=expression,
                status=status,
                message=message,
                position=position,
                occurrence_count=len(occurrences),
                purpose_counts=tuple(
                    sorted(purpose_counts.items()),
                ),
                occurrences=tuple(occurrences),
            ),
        )

    # ---------------------------------------------------------
    # Return analysis
    # ---------------------------------------------------------

    return MolangValidationAnalysis(
        total_occurrences=len(molang_uses),
        unique_expressions=len(occurrences_by_expression),
        parsed_unique_expressions=parsed_unique,
        parser_rejected_unique_expressions=parser_rejected_unique,
        parser_limit_unique_expressions=parser_limit_unique,
        failed_occurrences=failed_occurrences,
        failures=tuple(failures),
    )
