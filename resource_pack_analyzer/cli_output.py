"""Terminal output formatting for ResourcePackAnalyzer."""

from __future__ import annotations

from collections import Counter

from .inspection import InspectionResult
from .models import ResourcePackIndex
from .parsers import format_expression

DIVIDER = "-" * 65


def print_indexing_issues(
    title: str,
    index: ResourcePackIndex,
    *,
    limit: int = 20,
) -> None:
    """Print parsing and indexing issues."""

    print(f"\n{title}")
    print(DIVIDER)

    if not index.issues:
        print("No indexing issues found.")
        return

    for issue in index.issues[:limit]:
        print(
            f"[{issue.severity.upper()}] {issue.path}",
        )
        print(f"    {issue.message}")

    remaining = len(index.issues) - limit

    if remaining > 0:
        print(
            f"... and {remaining} additional issues.",
        )


def print_molang_validation(
    title: str,
    analysis,
    *,
    limit: int = 10,
) -> None:
    """Print Molang validation results."""

    print(f"\n{title}")
    print(DIVIDER)

    print(
        f"Total occurrences:          {analysis.total_occurrences:,}",
    )

    print(
        f"Unique expressions:         {analysis.unique_expressions:,}",
    )

    print(
        "Parsed unique expressions:  "
        f"{analysis.parsed_unique_expressions:,}",
    )

    print(
        "Parser rejections:           "
        f"{analysis.parser_rejected_unique_expressions:,}",
    )

    print(
        "Parser recursion limits:    "
        f"{analysis.parser_limit_unique_expressions:,}",
    )

    print(
        f"Failed occurrences:         {analysis.failed_occurrences:,}",
    )

    if not analysis.failures:
        print("No parser rejections or recursion limits.")
        return

    print("\nUNPARSED EXPRESSIONS")
    print(DIVIDER)

    for failure in analysis.failures[:limit]:
        print(f"\n[{failure.status}]")
        print(f"Expression:  {failure.expression}")
        print(f"Message:     {failure.message}")
        print(f"Occurrences: {failure.occurrence_count:,}")

        if failure.position is not None:
            print(f"Position:    {failure.position}")

        print(
            f"Purposes:    {dict(failure.purpose_counts)}",
        )

        locations = [
            (use.source.document.relative_path, use.json_paths)
            for use in failure.occurrences
        ]

        for source_file, paths in locations[:5]:
            for path in paths:
                print(
                    f"    Source: {source_file} :: {path}",
                )

    remaining = len(analysis.failures) - limit

    if remaining > 0:
        print(
            f"... and {remaining} additional expressions.",
        )


def print_geometry_analysis(
    result: InspectionResult,
    *,
    show_details: bool = False,
) -> None:
    """Print render-controller geometry analysis."""

    index = result.index
    analysis = result.geometry_analysis

    controllers = [
        controller
        for controller in index.definitions_of("render_controller")
        if "geometry" in controller.data
    ]

    print("\nRENDER-CONTROLLER GEOMETRY")
    print(DIVIDER)

    print(
        f"Controllers with geometry: {len(controllers):,}",
    )

    print(
        f"Possible geometry selections: {len(analysis.resolutions):,}",
    )

    print(
        f"Analysis issues: {len(analysis.issues):,}",
    )

    if not controllers:
        print("No render controllers define a geometry expression.")

    if analysis.resolutions:
        statuses = Counter(
            resolution.status
                for resolution in analysis.resolutions
        )

        print("\nResolution statuses:")

        for status, count in sorted(statuses.items()):
            print(f"{status:28} {count:8,}")

    if show_details and analysis.resolutions:
        print("\nGEOMETRY RESOLUTION DETAILS")
        print(DIVIDER)

        for position, resolution in enumerate(
                analysis.resolutions,
                start=1,
        ):
            owner = (
                resolution.owner.identifier
                if resolution.owner is not None
                else "<unbound>"
            )

            print(f"\n[{position}]")

            print(f"Owner:      {owner}")
            print(
                f"Controller: {resolution.controller.identifier}",
            )
            print(
                f"Alias:      {resolution.geometry_alias or '<none>'}",
            )
            print(
                f"Target:     {resolution.target_identifier or '<none>'}",
            )
            print(f"Status:     {resolution.status}")

            print(
                "Controller file: "
                f"{resolution.controller.document.relative_path}",
            )

            if resolution.target_source is not None:
                print(
                    f"Target source: {resolution.target_source}",
                )

            if resolution.activation_condition is None:
                print("Activation condition: unconditional")
            else:
                print(
                    "Activation condition: "
                    f"{resolution.activation_condition}",
                )

            if resolution.conditions:
                print("Branch conditions:")

                for condition in resolution.conditions:
                    qualifier = (
                        "when"
                        if condition.expected
                        else "unless"
                    )

                    print(
                        f"    {qualifier} "
                        f"{format_expression(condition.expression)}",
                    )

            if resolution.array_selections:
                print("Geometry array selections:")

                for selection in resolution.array_selections:
                    if selection.selected_index is None:
                        selected = "unresolved entry"
                    else:
                        selected = (
                            f"possible entry {selection.selected_index}"
                        )

                    print(
                        f"    {selection.identifier}"
                        f"[{format_expression(selection.index_expression)}]"
                        f" -> {selected}",
                    )

            if resolution.target_definition is not None:
                print(
                    "Definition file: "
                    f"{resolution.target_definition.document.relative_path}",
                )

    if analysis.issues:
        print("\nGEOMETRY ANALYSIS ISSUES")
        print(DIVIDER)

        for issue in analysis.issues[:20]:
            print(
                f"[{issue.controller.identifier}] "
                f"{issue.controller.document.relative_path}",
            )

            print(
                f"    Expression: {issue.expression}",
            )

            print(
                f"    {issue.message}",
            )

            if issue.position is not None:
                print(
                    f"    Position: {issue.position}",
                )

        remaining = len(analysis.issues) - 20

        if remaining > 0:
            print(
                f"... and {remaining} additional issues.",
            )


def print_inspection(
    result: InspectionResult,
    *,
    geometry_details: bool = False,
) -> None:
    """Print a complete inspection summary."""

    index = result.index
    vanilla_index = result.vanilla.index

    print("=" * 65)
    print("RESOURCE PACK INSPECTION")
    print("=" * 65)

    print(f"\nProject: {index.root}")

    # ---------------------------------------------------------
    # Vanilla pack
    # ---------------------------------------------------------

    print("\nVANILLA RESOURCE PACK")
    print(DIVIDER)

    print(
        f"Directory:              {result.vanilla.root}",
    )

    print(
        "Minimum engine:         "
        f"{'.'.join(map(str, result.vanilla.engine_version))}",
    )

    print(
        f"JSON files discovered:  {vanilla_index.discovered_files:,}",
    )

    print(
        f"Successfully parsed:    {len(vanilla_index.documents):,}",
    )

    print(
        f"Failed to parse:        {vanilla_index.parse_failures:,}",
    )

    print(
        f"Indexing issues:        {len(vanilla_index.issues):,}",
    )

    # ---------------------------------------------------------
    # Target documents
    # ---------------------------------------------------------

    print("\nDOCUMENTS")
    print(DIVIDER)

    print(
        f"JSON files discovered:  {index.discovered_files:,}",
    )

    print(
        f"Successfully parsed:    {len(index.documents):,}",
    )

    print(
        f"Failed to parse:        {index.parse_failures:,}",
    )

    print(
        f"Indexing issues:        {len(index.issues):,}",
    )

    # ---------------------------------------------------------
    # Definitions
    # ---------------------------------------------------------

    print("\nRESOURCE DEFINITIONS")
    print(DIVIDER)

    if not index.definitions:
        print("No resource definitions found.")

    for kind in sorted(index.definitions):
        duplicate_count = len(
            index.duplicate_identifiers(kind),
        )

        print(
            f"{kind:28} "
            f"{index.count(kind):8,} "
            f"({duplicate_count:,} duplicate identifiers)",
        )

    # ---------------------------------------------------------
    # Subpacks
    # ---------------------------------------------------------

    subpacks = sorted(
        {
            document.subpack
            for document in index.documents
            if document.subpack is not None
        },
    )

    print("\nSUBPACKS")
    print(DIVIDER)

    if not subpacks:
        print("No subpacks found.")

    else:
        for subpack in subpacks:
            print(subpack)

    # ---------------------------------------------------------
    # References
    # ---------------------------------------------------------

    print("\nREFERENCES")
    print(DIVIDER)

    reference_statuses = Counter(
        reference.status
            for reference in index.references
    )

    print(
        f"Total references: {len(index.references):,}",
    )

    for status, count in sorted(reference_statuses.items()):
        print(f"{status:28} {count:8,}")

    # ---------------------------------------------------------
    # Animation controllers
    # ---------------------------------------------------------

    print("\nANIMATION CONTROLLERS")
    print(DIVIDER)

    print(
        "Controller definitions: "
        f"{index.count('animation_controller'):,}",
    )

    print(
        f"State transitions:      {len(index.transitions):,}",
    )

    controller_molang_count = sum(
        use.purpose.startswith(
            (
                "animation_controller",
                "state_animation",
            ),
        )
            for use in index.molang_uses
    )

    print(
        f"Molang expressions:     {controller_molang_count:,}",
    )

    # ---------------------------------------------------------
    # Molang validation
    # ---------------------------------------------------------

    print_molang_validation(
        "TARGET MOLANG VALIDATION",
        result.molang_validation,
    )

    print_molang_validation(
        "VANILLA MOLANG VALIDATION",
        result.vanilla_molang_validation,
    )

    # ---------------------------------------------------------
    # Animation aliases
    # ---------------------------------------------------------

    print("\nANIMATION ALIAS RESOLUTION")
    print(DIVIDER)

    print(
        "Entity-specific resolutions: "
        f"{len(index.animation_alias_resolutions):,}",
    )

    alias_statuses = Counter(
        resolution.status
            for resolution in index.animation_alias_resolutions
    )

    for status, count in sorted(alias_statuses.items()):
        print(f"{status:28} {count:8,}")

    # ---------------------------------------------------------
    # Geometry
    # ---------------------------------------------------------

    print_geometry_analysis(
        result,
        show_details=geometry_details,
    )

    # ---------------------------------------------------------
    # Duplicate identifiers
    # ---------------------------------------------------------

    print("\nDUPLICATE IDENTIFIERS")
    print(DIVIDER)

    duplicates_found = False

    for kind in sorted(index.definitions):
        for identifier, count in sorted(
                index.duplicate_identifiers(kind).items(),
        ):
            duplicates_found = True

            print(
                f"{kind}: {identifier} ({count} definitions)",
            )

            for definition in index.find(kind, identifier):
                print(
                    f"    {definition.document.relative_path}",
                )

    if not duplicates_found:
        print("No duplicate identifiers found.")

    # ---------------------------------------------------------
    # Issues
    # ---------------------------------------------------------

    print_indexing_issues(
        "VANILLA RESOURCE PACK INDEXING ISSUES",
        vanilla_index,
    )

    print_indexing_issues(
        "RESOURCE PACK INDEXING ISSUES",
        index,
    )

    # ---------------------------------------------------------
    # Finish
    # ---------------------------------------------------------

    print("\n" + "=" * 65)
    print("INSPECTION COMPLETE")
    print("=" * 65)
