import json
import os
import tempfile

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..inspection import InspectionResult
from ..models import ResourceDefinition, ResourcePackIndex
from ..parsers import format_expression


# ---------------------------------------------------------------------------
# Shared serialization helpers
# ---------------------------------------------------------------------------

def _definition_to_dict(
    definition: ResourceDefinition | None,
) -> dict[str, Any] | None:
    """Convert a resource definition into report-safe metadata."""

    if definition is None:
        return None

    return {
        "kind": definition.kind,
        "identifier": definition.identifier,
        "source_file": definition.document.relative_path,
        "subpack": definition.document.subpack,
        "json_path": list(definition.json_path),
    }


def _source_location_to_dict(
    definition: ResourceDefinition,
    json_path: tuple[str | int, ...],
) -> dict[str, Any]:
    """Serialize a precise location inside a JSON document."""

    return {
        "source_file": definition.document.relative_path,
        "subpack": definition.document.subpack,
        "json_path": list(json_path),
    }


def _status_counts(values: list[Any] | tuple[Any, ...]) -> dict[str, int]:
    """Count and sort status values."""

    counts = Counter(
        value.status
            for value in values
    )

    return dict(sorted(counts.items()))


def _source_file(definition: ResourceDefinition) -> str:
    """Get the resource-pack-relative source file path."""

    return definition.document.relative_path


# ---------------------------------------------------------------------------
# Index serialization
# ---------------------------------------------------------------------------

def _serialize_definitions(
    result: InspectionResult,
) -> list[dict[str, Any]]:
    """Serialize every indexed resource definition."""

    index = result.index

    definitions = [
        definition
        for kind in sorted(index.definitions)
        for definition in index.definitions_of(kind)
    ]

    definitions.sort(
        key=lambda definition: (
            definition.kind,
            definition.identifier,
            _source_file(definition),
        ),
    )

    return [
        _definition_to_dict(definition)
        for definition in definitions
    ]


def _serialize_references(
    result: InspectionResult,
) -> list[dict[str, Any]]:
    """Serialize all indexed resource references."""

    return [
        {
            "source": _definition_to_dict(reference.source),
            "target_identifier": reference.target_identifier,
            "relationship": reference.relationship,
            "target_kind": reference.target_kind,
            "context": reference.context,
            "status": reference.status,
            "condition": reference.condition,
            "resolution_source": reference.resolution_source,
        }
        for reference in result.index.references
    ]


def _serialize_transitions(
    result: InspectionResult,
) -> list[dict[str, Any]]:
    """Serialize animation-controller state transitions."""

    return [
        {
            "controller": _definition_to_dict(transition.controller),
            "source_state": transition.source_state,
            "target_state": transition.target_state,
            "condition": transition.condition,
        }
        for transition in result.index.transitions
    ]


def _serialize_animation_alias_resolutions(
    result: InspectionResult,
) -> list[dict[str, Any]]:
    """Serialize entity-specific animation alias resolutions."""

    return [
        {
            "owner": _definition_to_dict(resolution.owner),
            "controller": _definition_to_dict(resolution.controller),
            "state_name": resolution.state_name,
            "alias": resolution.alias,
            "target_identifier": resolution.target_identifier,
            "target_kind": resolution.target_kind,
            "condition": resolution.condition,
            "status": resolution.status,
        }
        for resolution in result.index.animation_alias_resolutions
    ]


def _serialize_molang_source_locations(use) -> list[dict[str, Any]]:
    """Serialize all original locations contributing to a Molang use."""

    return [
        {
            **_source_location_to_dict(
                use.source,
                json_path,
            ),
            "purpose": use.purpose,
            "context": use.context,
        }
        for json_path in use.json_paths
    ]


def _serialize_molang_uses(
    index: ResourcePackIndex,
) -> list[dict[str, Any]]:
    """Serialize discovered Molang expressions."""

    return [
        {
            "source": _definition_to_dict(use.source),
            "purpose": use.purpose,
            "expression": use.expression,
            "context": use.context,
            "source_locations": _serialize_molang_source_locations(use),
        }
        for use in index.molang_uses
    ]


def _serialize_molang_validation(analysis):
    """Serialize compact Molang validation results."""

    return {
        "total_occurrences": analysis.total_occurrences,
        "unique_expressions": analysis.unique_expressions,

        "parsed_unique_expressions": (
            analysis.parsed_unique_expressions
        ),

        "parser_rejected_unique_expressions": (
            analysis.parser_rejected_unique_expressions
        ),

        "parser_limit_unique_expressions": (
            analysis.parser_limit_unique_expressions
        ),

        "failed_occurrences": analysis.failed_occurrences,

        "interpretation": (
            "A parser rejection indicates that the current parser "
            "could not parse the expression. It does not establish "
            "that the expression is invalid Minecraft Molang. "
            "Unsupported syntax and malformed syntax are not "
            "distinguished by this validation pass."
        ),

        "failures": [
            {
                "expression": failure.expression,
                "status": failure.status,

                "classification": (
                    "unsupported_or_malformed"
                    if failure.status == "parser_rejected"
                    else "parser_limit"
                ),

                "message": failure.message,
                "position": failure.position,
                "occurrence_count": failure.occurrence_count,

                "purpose_counts": dict(
                    failure.purpose_counts,
                ),

                "source_locations": [
                    location
                    for use in failure.occurrences
                    for location in _serialize_molang_source_locations(use)
                ],
            }
            for failure in analysis.failures
        ],
    }


# ---------------------------------------------------------------------------
# Duplicate and issue serialization
# ---------------------------------------------------------------------------

def _serialize_duplicates(
    result: InspectionResult,
) -> list[dict[str, Any]]:
    """Serialize duplicate resource identifiers."""

    duplicates = []

    for kind in sorted(result.index.definitions):
        identifiers = result.index.duplicate_identifiers(kind)

        for identifier, count in sorted(identifiers.items()):
            definitions = result.index.find(
                kind,
                identifier,
            )

            duplicates.append(
                {
                    "kind": kind,
                    "identifier": identifier,
                    "definition_count": count,
                    "definitions": [
                        _definition_to_dict(definition)
                        for definition in definitions
                    ],
                },
            )

    return duplicates


def _serialize_indexing_issues(index):
    """Serialize indexing and parsing issues from an index."""

    return [
        {
            "source_file": issue.path,
            "severity": issue.severity,
            "message": issue.message,
        }
        for issue in index.issues
    ]


# ---------------------------------------------------------------------------
# Render-controller geometry serialization
# ---------------------------------------------------------------------------

def _serialize_geometry_resolutions(
    result: InspectionResult,
) -> list[dict[str, Any]]:
    """Serialize every possible geometry selection."""

    resolutions = result.render_controller_geometry.resolutions

    serialized = []

    for resolution in resolutions:
        serialized.append(
            {
                "owner": _definition_to_dict(resolution.owner),
                "controller": _definition_to_dict(resolution.controller),
                "geometry_alias": resolution.geometry_alias,
                "target_identifier": resolution.target_identifier,
                "target_definition": _definition_to_dict(
                    resolution.target_definition,
                ),
                "target_source": resolution.target_source,
                "status": resolution.status,
                "activation_condition": resolution.activation_condition,

                "geometry_expression_location": _source_location_to_dict(
                    resolution.controller,
                    resolution.controller.json_path + ("geometry",),
                ),

                "owner_geometry_binding_location": (
                    _source_location_to_dict(
                        resolution.owner,
                        resolution.owner.json_path
                        + (
                            "geometry",
                            resolution.geometry_alias,
                        ),
                    )
                    if (
                            resolution.owner is not None
                            and resolution.geometry_alias is not None
                    )
                    else None
                ),

                "branch_conditions": [
                    {
                        "expression": format_expression(
                            condition.expression,
                        ),
                        "expected": condition.expected,
                    }
                    for condition in resolution.conditions
                ],

                "array_selections": [
                    {
                        "identifier": selection.identifier,

                        "index_expression": format_expression(
                            selection.index_expression,
                        ),

                        "selected_index": selection.selected_index,

                        "array_location": _source_location_to_dict(
                            resolution.controller,
                            resolution.controller.json_path
                            + (
                                "arrays",
                                "geometries",
                                selection.identifier,
                            ),
                        ),

                        "selected_item_location": (
                            _source_location_to_dict(
                                resolution.controller,
                                resolution.controller.json_path
                                + (
                                    "arrays",
                                    "geometries",
                                    selection.identifier,
                                    selection.selected_index,
                                ),
                            )
                            if selection.selected_index is not None
                            else None
                        ),
                    }
                    for selection in resolution.array_selections
                ],
            },
        )

    return serialized


def _serialize_geometry_issues(
    result: InspectionResult,
) -> list[dict[str, Any]]:
    """Serialize render-controller geometry analysis issues."""

    return [
        {
            "controller": _definition_to_dict(issue.controller),
            "expression": issue.expression,
            "message": issue.message,
            "position": issue.position,
        }
        for issue in result.render_controller_geometry.issues
    ]


# ---------------------------------------------------------------------------
# Report construction
# ---------------------------------------------------------------------------

def inspection_to_dict(
    result: InspectionResult,
) -> dict[str, Any]:
    """
    Convert an inspection result into a JSON-compatible dictionary.

    No resource-pack files are modified.
    """

    index = result.index
    vanilla_index = result.vanilla.index
    geometry = result.render_controller_geometry

    definitions_by_kind = {
        kind: index.count(kind)
        for kind in sorted(index.definitions)
    }

    total_definitions = sum(
        definitions_by_kind.values(),
    )

    subpacks = sorted(
        {
            document.subpack
            for document in index.documents
            if document.subpack is not None
        },
    )

    controllers_with_geometry = [
        definition
        for definition in index.definitions_of("render_controller")
        if "geometry" in definition.data
    ]

    duplicates = _serialize_duplicates(result)

    geometry_resolutions = _serialize_geometry_resolutions(result)
    geometry_issues = _serialize_geometry_issues(result)

    references_by_status = _status_counts(index.references)

    alias_resolutions_by_status = _status_counts(
        index.animation_alias_resolutions,
    )

    geometry_resolutions_by_status = _status_counts(
        geometry.resolutions,
    )

    return {
        "schema_version": "1.1",

        "generated_at": datetime.now(
            timezone.utc,
        ).isoformat(),

        # -----------------------------------------------------
        # Resource-pack metadata
        # -----------------------------------------------------

        "resource_pack": {
            "root": str(index.root),
            "discovered_json_files": index.discovered_files,
            "parsed_json_files": len(index.documents),
            "parse_failures": index.parse_failures,
            "subpacks": subpacks,

            "documents": [
                {
                    "source_file": document.relative_path,
                    "subpack": document.subpack,
                }
                for document in index.documents
            ],
        },

        "vanilla_resource_pack": {
            "root": str(result.vanilla.root),
            "min_engine_version": list(
                result.vanilla.engine_version,
            ),
            "discovered_json_files": (
                vanilla_index.discovered_files
            ),
            "parsed_json_files": len(
                vanilla_index.documents,
            ),
            "parse_failures": (
                vanilla_index.parse_failures
            ),
            "indexing_issues": len(
                vanilla_index.issues,
            ),
        },

        # -----------------------------------------------------
        # Summary
        # -----------------------------------------------------

        "summary": {
            "total_definitions": total_definitions,
            "definitions_by_kind": definitions_by_kind,

            "references": {
                "total": len(index.references),
                "by_status": references_by_status,
            },

            "animation_alias_resolutions": {
                "total": len(index.animation_alias_resolutions),
                "by_status": alias_resolutions_by_status,
            },

            "animation_controller_transitions": len(index.transitions),

            "molang_expressions": len(index.molang_uses),

            "duplicate_identifier_groups": len(duplicates),

            "indexing_issues": len(index.issues),
            "vanilla_indexing_issues": len(vanilla_index.issues),

            "render_controller_geometry": {
                "controllers_with_geometry": len(
                    controllers_with_geometry,
                ),
                "possible_selections": len(geometry.resolutions),
                "by_status": geometry_resolutions_by_status,
                "issues": len(geometry.issues),
            },
        },

        # -----------------------------------------------------
        # Complete indexed results
        # -----------------------------------------------------

        "definitions": _serialize_definitions(result),

        "references": _serialize_references(result),

        "state_transitions": _serialize_transitions(result),

        "animation_alias_resolutions": (
            _serialize_animation_alias_resolutions(result)
        ),

        "molang_uses": _serialize_molang_uses(index),

        "vanilla_molang_uses": _serialize_molang_uses(
            vanilla_index,
        ),

        "duplicates": duplicates,

        "issues": _serialize_indexing_issues(index),
        "vanilla_issues": _serialize_indexing_issues(vanilla_index),

        # -----------------------------------------------------
        # Analysis results
        # -----------------------------------------------------

        "analyses": {
            "molang_validation": _serialize_molang_validation(
                result.molang_validation,
            ),
            "vanilla_molang_validation": _serialize_molang_validation(
                result.vanilla_molang_validation,
            ),
            "render_controller_geometry": {
                "resolutions": geometry_resolutions,
                "issues": geometry_issues,
            },
        },
    }


# ---------------------------------------------------------------------------
# JSON file writing
# ---------------------------------------------------------------------------

def write_json_report(
    result: InspectionResult,
    output_path: Path,
) -> Path:
    """
    Write an inspection result as an atomic JSON report.

    The destination directory is created automatically.

    A temporary file is used so that an interrupted write does
    not leave a partially written report at the destination.
    """

    output_path = output_path.expanduser()

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=output_path.parent,
                prefix=f".{output_path.name}.",
                suffix=".tmp",
                delete=False,
        ) as temporary_file:

            temporary_path = Path(temporary_file.name)

            json.dump(
                inspection_to_dict(result),
                temporary_file,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )

            temporary_file.write("\n")

        # Replace the destination only after the entire JSON
        # document has been written and the temporary file closed.
        os.replace(
            temporary_path,
            output_path,
        )

        return output_path

    except Exception:
        # Remove an incomplete temporary file if writing failed.
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass

        raise
