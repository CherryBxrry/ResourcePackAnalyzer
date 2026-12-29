import argparse
import logging
from collections import Counter
from pathlib import Path

from .analysis import RenderControllerGeometryAnalysis
from .inspection import (
    InspectionResult,
    inspect_resource_pack,
)
from .logging_config import configure_logging
from .models import ResourcePackIndex
from .parsers import format_expression
from .progress import ProgressDisplay
from .reporting import write_json_report


def print_render_controller_geometry(
    index: ResourcePackIndex,
    analysis: RenderControllerGeometryAnalysis,
    show_details: bool = False,
) -> None:
    """Print render-controller geometry analysis results."""

    controllers = [
        definition
        for definition in index.definitions_of("render_controller")
        if "geometry" in definition.data
    ]

    print("\nRENDER-CONTROLLER GEOMETRY")
    print("-" * 65)

    print(f"Controllers with geometry: {len(controllers)}")
    print(f"Possible geometry selections: {len(analysis.resolutions)}")
    print(f"Analysis issues: {len(analysis.issues)}")

    if not controllers:
        print("No render controllers define a geometry expression.")

    if analysis.resolutions:
        statuses = Counter(
            resolution.status
                for resolution in analysis.resolutions
        )

        print("\nResolution statuses:")

        for status, count in sorted(statuses.items()):
            print(f"{status:25} {count:7}")

    if show_details and analysis.resolutions:
        print("\nGEOMETRY RESOLUTION DETAILS")
        print("-" * 65)

        for position, resolution in enumerate(
                analysis.resolutions,
                start=1,
        ):
            owner_identifier = (
                resolution.owner.identifier
                if resolution.owner is not None
                else "<unbound>"
            )

            print(f"\n[{position}]")
            print(f"Owner:      {owner_identifier}")
            print(f"Controller: {resolution.controller.identifier}")
            print(
                f"Alias:      "
                f"{resolution.geometry_alias or '<none>'}",
            )
            print(
                f"Target:     "
                f"{resolution.target_identifier or '<none>'}",
            )
            print(f"Status:     {resolution.status}")

            if resolution.target_source is not None:
                print(f"Target source: {resolution.target_source}")

            if resolution.activation_condition is None:
                print("Activation condition: unconditional")
            else:
                print(
                    f"Activation condition: "
                    f"{resolution.activation_condition}",
                )

            if resolution.conditions:
                print("Branch conditions:")

                for condition in resolution.conditions:
                    expression = format_expression(
                        condition.expression,
                    )

                    qualifier = (
                        "when"
                        if condition.expected
                        else "unless"
                    )

                    print(f"    {qualifier} {expression}")

            if resolution.array_selections:
                print("Geometry array selections:")

                for selection in resolution.array_selections:
                    index_expression = format_expression(
                        selection.index_expression,
                    )

                    if selection.selected_index is None:
                        selected = "unresolved entry"
                    else:
                        selected = (
                            f"possible entry {selection.selected_index}"
                        )

                    print(
                        f"    {selection.identifier}"
                        f"[{index_expression}] -> {selected}",
                    )

            if resolution.target_definition is not None:
                print(
                    f"Definition file: "
                    f"{resolution.target_definition.document.relative_path}",
                )

    if analysis.issues:
        print("\nGEOMETRY ANALYSIS ISSUES")
        print("-" * 65)

        for issue in analysis.issues[:20]:
            print(
                f"[{issue.controller.identifier}] "
                f"{issue.controller.document.relative_path}",
            )
            print(f"    Expression: {issue.expression}")
            print(f"    {issue.message}")

            if issue.position is not None:
                print(f"    Position: {issue.position}")

        remaining = len(analysis.issues) - 20

        if remaining > 0:
            print(f"... and {remaining} additional issues.")


def print_inspection(
    result: InspectionResult,
    geometry_details: bool = False,
) -> None:
    """Print a summary of the inspected resource pack."""

    index = result.index

    print("=" * 65)
    print("RESOURCE PACK INSPECTION")
    print("=" * 65)

    print(f"\nProject: {index.root}")

    print("\nVANILLA RESOURCE PACK")
    print("-" * 65)

    print(f"Directory:           {result.vanilla.root}")
    print(
        "Minimum engine:      "
        f"{'.'.join(map(str, result.vanilla.engine_version))}",
    )
    print(
        "JSON files discovered: "
        f"{result.vanilla.index.discovered_files}",
    )
    print(
        "Successfully parsed:  "
        f"{len(result.vanilla.index.documents)}",
    )
    print(
        "Failed to parse:      "
        f"{result.vanilla.index.parse_failures}",
    )

    print("\nDOCUMENTS")
    print("-" * 65)

    print(f"JSON files discovered: {index.discovered_files}")
    print(f"Successfully parsed:  {len(index.documents)}")
    print(f"Failed to parse:      {index.parse_failures}")
    print(f"Indexing issues:       {len(index.issues)}")

    print("\nRESOURCE DEFINITIONS")
    print("-" * 65)

    for kind in sorted(index.definitions):
        count = index.count(kind)
        duplicates = index.duplicate_identifiers(kind)

        print(
            f"{kind:25} {count:7} "
            f"({len(duplicates)} duplicate identifiers)",
        )

    print("\nSUBPACKS")
    print("-" * 65)

    subpacks = sorted(
        {
            document.subpack
            for document in index.documents
            if document.subpack is not None
        },
    )

    if subpacks:
        for subpack in subpacks:
            print(f"- {subpack}")
    else:
        print("No subpacks found.")

    print("\nREFERENCES")
    print("-" * 65)

    reference_statuses = Counter(
        reference.status
            for reference in index.references
    )

    print(f"Total references: {len(index.references)}")

    for status, count in sorted(reference_statuses.items()):
        print(f"{status:25} {count:7}")

    print("\nANIMATION CONTROLLERS")
    print("-" * 65)

    print(
        f"Controller definitions: "
        f"{index.count('animation_controller')}",
    )

    print(
        f"State transitions:      "
        f"{len(index.transitions)}",
    )

    print(
        f"Molang expressions:     "
        f"{len(index.molang_uses)}",
    )

    print("\nANIMATION ALIAS RESOLUTION")
    print("-" * 65)

    alias_statuses = Counter(
        resolution.status
            for resolution in index.animation_alias_resolutions
    )

    print(
        f"Entity-specific resolutions: "
        f"{len(index.animation_alias_resolutions)}",
    )

    for status, count in sorted(alias_statuses.items()):
        print(f"{status:25} {count:7}")

    print_render_controller_geometry(
        index,
        result.render_controller_geometry,
        show_details=geometry_details,
    )

    print("\nDUPLICATE IDENTIFIERS")
    print("-" * 65)

    found_duplicates = False

    for kind in sorted(index.definitions):
        duplicates = index.duplicate_identifiers(kind)

        for identifier, count in sorted(duplicates.items()):
            found_duplicates = True

            print(
                f"{kind}: {identifier} "
                f"({count} definitions)",
            )

    if not found_duplicates:
        print("No duplicate identifiers found.")

    print("\nISSUES")
    print("-" * 65)

    if not index.issues:
        print("No issues found.")

    else:
        for issue in index.issues[:20]:
            print(f"[{issue.severity.upper()}] {issue.path}")
            print(f"    {issue.message}")

        remaining = len(index.issues) - 20

        if remaining > 0:
            print(f"... and {remaining} additional issues.")

    print("\n" + "=" * 65)
    print("INSPECTION COMPLETE")
    print("=" * 65)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="resource_pack_analyzer",
        description="Minecraft Bedrock resource-pack analysis engine.",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect and index a resource pack.",
    )

    inspect_parser.add_argument(
        "directory",
        type=Path,
        help="Path to the extracted resource pack.",
    )

    inspect_parser.add_argument(
        "--vanilla-directory",
        type=Path,
        required=True,
        help=(
            "Path to the extracted vanilla resource pack used "
            "as a fallback for missing add-on resources."
        ),
    )

    inspect_parser.add_argument(
        "--geometry-details",
        action="store_true",
        help=(
            "Show individual render-controller geometry selections "
            "and their conditions."
        ),
    )

    inspect_parser.add_argument(
        "--report-file",
        type=Path,
        default=(
                Path("reports")
                / "resource_pack_analysis.json"
        ),
        help=(
            "Path where the JSON analysis report will be written. "
            "Defaults to reports/resource_pack_analysis.json "
            "relative to the current working directory."
        ),
    )

    inspect_parser.add_argument(
        "--log-file",
        type=Path,
        default=Path("logs") / "resource_pack_analyzer.log",
        help=(
            "Path to the diagnostic log file. "
            "Defaults to logs/resource_pack_analyzer.log "
            "relative to the current working directory."
        ),
    )

    args = parser.parse_args()

    if args.command == "inspect":

        try:
            logger = configure_logging(args.log_file)

        except OSError as exc:
            parser.error(
                f"Could not create log file: {exc}",
            )

        logger.info(
            "Starting inspection for resource pack: %s",
            args.directory,
        )

        progress = ProgressDisplay(
            logger=logger,
        )

        try:
            result = inspect_resource_pack(
                args.directory,
                args.vanilla_directory,
                progress_callback=progress.update,
            )

        except (OSError, ValueError) as exc:
            progress.fail(str(exc))

            logger.error(
                "Inspection failed: %s",
                exc,
            )

            parser.error(str(exc))

        except Exception:
            progress.fail("Unexpected inspection error")

            logger.exception(
                "Unexpected error while inspecting resource pack: %s",
                args.directory,
            )

            raise

        progress.finish("Inspection analysis complete")

        index = result.index

        # ---------------------------------------------------------
        # Record indexing issues
        # ---------------------------------------------------------

        for issue in index.issues:

            if issue.severity.casefold() == "error":
                log_level = logging.ERROR
            else:
                log_level = logging.WARNING

            logger.log(
                log_level,
                "%s: %s",
                issue.path,
                issue.message,
            )

        logger.info(
            "Inspection report generated successfully.",
        )

        # ---------------------------------------------------------
        # Inspection summary
        # ---------------------------------------------------------

        total_definitions = sum(
            index.count(kind)
                for kind in index.definitions
        )

        logger.info(
            (
                "Inspection summary: "
                "discovered=%d, "
                "parsed=%d, "
                "parse_failures=%d, "
                "definitions=%d, "
                "references=%d, "
                "transitions=%d, "
                "animation_alias_resolutions=%d, "
                "molang_expressions=%d, "
                "issues=%d"
            ),
            index.discovered_files,
            len(index.documents),
            index.parse_failures,
            total_definitions,
            len(index.references),
            len(index.transitions),
            len(index.animation_alias_resolutions),
            len(index.molang_uses),
            len(index.issues),
        )

        # ---------------------------------------------------------
        # Log indexing issues
        # ---------------------------------------------------------

        for issue in index.issues:

            if issue.severity.casefold() == "error":
                log_level = logging.ERROR
            else:
                log_level = logging.WARNING

            logger.log(
                log_level,
                "%s: %s",
                issue.path,
                issue.message,
            )

        # ---------------------------------------------------------
        # Log geometry analysis summary
        # ---------------------------------------------------------

        geometry_analysis = result.render_controller_geometry

        geometry_statuses = Counter(
            resolution.status
                for resolution in geometry_analysis.resolutions
        )

        geometry_controllers = [
            definition
            for definition in index.definitions_of("render_controller")
            if "geometry" in definition.data
        ]

        logger.info(
            (
                "Render-controller geometry summary: "
                "controllers=%d, "
                "selections=%d, "
                "issues=%d, "
                "statuses=%s"
            ),
            len(geometry_controllers),
            len(geometry_analysis.resolutions),
            len(geometry_analysis.issues),
            dict(sorted(geometry_statuses.items())),
        )

        for issue in geometry_analysis.issues:
            logger.warning(
                (
                    "Render-controller geometry issue: "
                    "controller=%s, "
                    "source=%s, "
                    "expression=%r, "
                    "message=%s"
                ),
                issue.controller.identifier,
                issue.controller.document.relative_path,
                issue.expression,
                issue.message,
            )

        # ---------------------------------------------------------
        # Generate JSON report
        # ---------------------------------------------------------

        try:
            report_path = write_json_report(
                result,
                args.report_file,
            )

        except Exception as exc:
            logger.exception(
                "Failed to write JSON analysis report: %s",
                args.report_file,
            )

            parser.error(
                f"Could not write JSON report: {exc}",
            )

        logger.info(
            "JSON analysis report written: %s",
            report_path,
        )

        logger.info(
            "Inspection report generated successfully.",
        )

        # ---------------------------------------------------------
        # Terminal report
        # ---------------------------------------------------------

        print_inspection(
            result,
            geometry_details=args.geometry_details,
        )

        print(f"\nJSON report written to: {report_path}")


if __name__ == "__main__":
    main()
