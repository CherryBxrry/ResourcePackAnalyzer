"""Command-line interface."""

from __future__ import annotations

import argparse
import logging

from collections import Counter
from pathlib import Path

from .cli_output import print_inspection
from .inspection import inspect_resource_pack
from .logging_config import (
    close_logging,
    configure_logging,
)
from .progress import ProgressDisplay
from .reporting import write_json_report

DEFAULT_REPORT_PATH = (
    Path("reports")
    / "resource_pack_analysis.json"
)

DEFAULT_LOG_PATH = (
    Path("logs")
    / "resource_pack_analyzer.log"
)


def create_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""

    parser = argparse.ArgumentParser(
        prog="resource_pack_analyzer",
        description=(
            "Analyse Minecraft Bedrock resource packs."
        ),
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect a resource pack.",
    )

    inspect_parser.add_argument(
        "directory",
        type=Path,
        help="Path to the extracted target resource pack.",
    )

    inspect_parser.add_argument(
        "--vanilla-directory",
        type=Path,
        required=True,
        help="Path to the extracted vanilla resource pack.",
    )

    inspect_parser.add_argument(
        "--report-file",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help=(
            "JSON report destination. "
            "Defaults to reports/resource_pack_analysis.json."
        ),
    )

    inspect_parser.add_argument(
        "--log-file",
        type=Path,
        default=DEFAULT_LOG_PATH,
        help=(
            "Diagnostic log destination. "
            "Defaults to logs/resource_pack_analyzer.log."
        ),
    )

    inspect_parser.add_argument(
        "--geometry-details",
        action="store_true",
        help=(
            "Print individual render-controller geometry selections."
        ),
    )

    return parser


def log_inspection_results(
    logger: logging.Logger,
    result,
) -> None:
    """Record inspection issues and summary statistics."""

    index = result.index
    vanilla_index = result.vanilla.index

    # ---------------------------------------------------------
    # Indexing issues
    # ---------------------------------------------------------

    for label, source_index in (
            ("resource pack", index),
            ("vanilla reference", vanilla_index),
    ):
        for issue in source_index.issues:
            level = (
                logging.ERROR
                if issue.severity.casefold() == "error"
                else logging.WARNING
            )

            logger.log(
                level,
                "[%s] %s: %s",
                label,
                issue.path,
                issue.message,
            )

    # ---------------------------------------------------------
    # Molang validation
    # ---------------------------------------------------------

    for label, analysis in (
            ("resource pack", result.molang_validation),
            ("vanilla reference", result.vanilla_molang_validation),
    ):
        logger.info(
            (
                "Molang validation (%s): "
                "occurrences=%d, "
                "unique=%d, "
                "parsed=%d, "
                "rejected=%d, "
                "limits=%d, "
                "failed=%d"
            ),
            label,
            analysis.total_occurrences,
            analysis.unique_expressions,
            analysis.parsed_unique_expressions,
            analysis.parser_rejected_unique_expressions,
            analysis.parser_limit_unique_expressions,
            analysis.failed_occurrences,
        )

        for failure in analysis.failures[:20]:
            logger.warning(
                (
                    "Molang failure (%s): "
                    "status=%s, "
                    "expression=%r, "
                    "occurrences=%d, "
                    "message=%s"
                ),
                label,
                failure.status,
                failure.expression,
                failure.occurrence_count,
                failure.message,
            )

        if len(analysis.failures) > 20:
            logger.warning(
                "%d additional Molang failures omitted.",
                len(analysis.failures) - 20,
            )

    # ---------------------------------------------------------
    # Geometry analysis
    # ---------------------------------------------------------

    geometry = result.geometry_analysis

    statuses = Counter(
        resolution.status
            for resolution in geometry.resolutions
    )

    logger.info(
        (
            "Geometry analysis: "
            "selections=%d, "
            "issues=%d, "
            "statuses=%s"
        ),
        len(geometry.resolutions),
        len(geometry.issues),
        dict(sorted(statuses.items())),
    )

    for issue in geometry.issues:
        logger.warning(
            (
                "Geometry issue: "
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
    # Overall summary
    # ---------------------------------------------------------

    logger.info(
        (
            "Inspection summary: "
            "target_files=%d, "
            "target_parsed=%d, "
            "target_definitions=%d, "
            "target_references=%d, "
            "target_transitions=%d, "
            "target_molang=%d, "
            "target_issues=%d, "
            "vanilla_files=%d, "
            "vanilla_parsed=%d, "
            "vanilla_issues=%d"
        ),
        index.discovered_files,
        len(index.documents),
        sum(index.count(kind) for kind in index.definitions),
        len(index.references),
        len(index.transitions),
        len(index.molang_uses),
        len(index.issues),
        vanilla_index.discovered_files,
        len(vanilla_index.documents),
        len(vanilla_index.issues),
    )


def run_inspection(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
) -> int:
    """Execute an inspection command."""

    try:
        logger = configure_logging(
            args.log_file,
        )

    except OSError as exc:
        parser.error(
            f"Could not configure logging: {exc}",
        )

    try:
        return _run_configured_inspection(
            args,
            parser,
            logger,
        )

    finally:
        close_logging(logger)


def _run_configured_inspection(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    logger: logging.Logger,
) -> int:
    """Execute an inspection using an already configured logger."""

    logger.info(
        "Starting inspection: %s",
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

        logger.exception(
            "Inspection failed.",
        )

        parser.error(str(exc))

    except Exception:
        progress.fail("Unexpected inspection error")

        logger.exception(
            "Unexpected inspection failure.",
        )

        raise

    progress.finish()

    log_inspection_results(
        logger,
        result,
    )

    try:
        report_path = write_json_report(
            result,
            args.report_file,
        )

    except OSError:
        logger.exception(
            "Could not write the report: %s",
            args.report_file,
        )

        parser.error(
            f"Could not write JSON report: {args.report_file}",
        )

    logger.info(
        "JSON report written: %s",
        report_path,
    )

    print_inspection(
        result,
        geometry_details=args.geometry_details,
    )

    print(
        f"\nJSON report written to: {report_path}",
    )

    return 0


def main() -> int:
    """Application entry point."""

    parser = create_parser()

    args = parser.parse_args()

    if args.command == "inspect":
        return run_inspection(
            args,
            parser,
        )

    parser.error(
        f"Unsupported command: {args.command}",
    )

    return 2
