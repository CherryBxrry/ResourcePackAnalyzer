"""JSON reporting and serialization."""

from __future__ import annotations

import json
import os
import tempfile

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..inspection import InspectionResult
from ..models import (
    JsonPath,
    MolangUse,
    ResourceDefinition,
    ResourcePackIndex,
)
from ..parsers import format_expression

SCHEMA_VERSION = "2.0"


def serialize_definition(
    definition: ResourceDefinition | None,
) -> dict[str, Any] | None:
    """Serialize resource-definition metadata."""

    if definition is None:
        return None

    return {
        "kind": definition.kind,
        "identifier": definition.identifier,
        "source_file": definition.document.relative_path,
        "subpack": definition.document.subpack,
        "json_path": list(definition.json_path),
    }


def serialize_source_location(
    definition: ResourceDefinition,
    json_path: JsonPath,
) -> dict[str, Any]:
    """Serialize one exact source location."""

    return {
        "source_file": definition.document.relative_path,
        "subpack": definition.document.subpack,
        "json_path": list(json_path),
    }


def serialize_molang_source_locations(
    use: MolangUse,
) -> list[dict[str, Any]]:
    """Serialize all source locations contributing to a Molang use."""

    return [
        serialize_source_location(
            use.source,
            path,
        )
        for path in use.json_paths
    ]


def serialize_document(
    document,
) -> dict[str, Any]:
    """Serialize document metadata."""

    return {
        "source_file": document.relative_path,
        "subpack": document.subpack,
    }


def status_counts(values) -> dict[str, int]:
    """Count and sort status values."""

    counts = Counter(
        value.status
            for value in values
    )

    return dict(sorted(counts.items()))


def serialize_definitions(
    index: ResourcePackIndex,
) -> list[dict[str, Any]]:
    """Serialize every definition in an index."""

    definitions = [
        definition
        for kind in sorted(index.definitions)
        for definition in index.definitions_of(kind)
    ]

    definitions.sort(
        key=lambda definition: (
            definition.kind,
            definition.identifier,
            definition.document.relative_path,
            definition.json_path,
        ),
    )

    return [
        serialize_definition(definition)
        for definition in definitions
    ]


def serialize_references(
    index: ResourcePackIndex,
) -> list[dict[str, Any]]:
    """Serialize resource relationships."""

    return [
        {
            "source": serialize_definition(reference.source),
            "target_identifier": reference.target_identifier,
            "relationship": reference.relationship,
            "target_kind": reference.target_kind,
            "context": reference.context,
            "condition": reference.condition,
            "status": reference.status,
            "resolution_source": reference.resolution_source,
            "json_path": (
                list(reference.json_path)
                if reference.json_path is not None
                else None
            ),
        }
        for reference in index.references
    ]


def serialize_transitions(
    index: ResourcePackIndex,
) -> list[dict[str, Any]]:
    """Serialize animation-controller state transitions."""

    return [
        {
            "controller": serialize_definition(
                transition.controller,
            ),
            "source_state": transition.source_state,
            "target_state": transition.target_state,
            "condition": transition.condition,
            "json_path": (
                list(transition.json_path)
                if transition.json_path is not None
                else None
            ),
        }
        for transition in index.transitions
    ]


def serialize_animation_alias_resolutions(
    index: ResourcePackIndex,
) -> list[dict[str, Any]]:
    """Serialize owner-specific animation-alias resolutions."""

    return [
        {
            "owner": serialize_definition(resolution.owner),
            "controller": serialize_definition(resolution.controller),
            "state_name": resolution.state_name,
            "alias": resolution.alias,
            "target_identifier": resolution.target_identifier,
            "target_kind": resolution.target_kind,
            "condition": resolution.condition,
            "status": resolution.status,
            "json_path": (
                list(resolution.json_path)
                if resolution.json_path is not None
                else None
            ),
        }
        for resolution in index.animation_alias_resolutions
    ]


def serialize_molang_uses(
    index: ResourcePackIndex,
) -> list[dict[str, Any]]:
    """Serialize all discovered Molang expressions."""

    return [
        {
            "source": serialize_definition(use.source),
            "purpose": use.purpose,
            "expression": use.expression,
            "context": use.context,
            "script_complete": use.script_complete,
            "source_locations": serialize_molang_source_locations(use),
        }
        for use in index.molang_uses
    ]


def serialize_molang_validation(
    analysis,
) -> dict[str, Any]:
    """Serialize Molang validation statistics and failures."""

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
            "A parser rejection means that the current parser could "
            "not parse the expression. It does not establish that "
            "the expression is invalid Minecraft Molang."
        ),

        "failures": [
            {
                "expression": failure.expression,
                "status": failure.status,
                "message": failure.message,
                "position": failure.position,
                "occurrence_count": failure.occurrence_count,
                "purpose_counts": dict(failure.purpose_counts),

                "source_locations": [
                    {
                        **location,
                        "purpose": use.purpose,
                        "context": use.context,
                        "script_complete": use.script_complete,
                    }
                    for use in failure.occurrences
                    for location in serialize_molang_source_locations(use)
                ],
            }
            for failure in analysis.failures
        ],
    }


def serialize_duplicates(
    index: ResourcePackIndex,
) -> list[dict[str, Any]]:
    """Serialize duplicate resource identifiers."""

    duplicates = []

    for kind in sorted(index.definitions):
        for identifier, count in sorted(
                index.duplicate_identifiers(kind).items(),
        ):
            definitions = index.find(
                kind,
                identifier,
            )

            duplicates.append(
                {
                    "kind": kind,
                    "identifier": identifier,
                    "definition_count": count,
                    "definitions": [
                        serialize_definition(definition)
                        for definition in definitions
                    ],
                },
            )

    return duplicates


def serialize_issues(
    index: ResourcePackIndex,
) -> list[dict[str, Any]]:
    """Serialize indexing and parsing issues."""

    return [
        {
            "source_file": issue.path,
            "severity": issue.severity,
            "message": issue.message,
        }
        for issue in index.issues
    ]


def serialize_geometry_resolutions(
    result: InspectionResult,
) -> list[dict[str, Any]]:
    """Serialize possible geometry selections."""

    resolutions = result.geometry_analysis.resolutions

    serialized = []

    for resolution in resolutions:
        controller = resolution.controller
        owner = resolution.owner

        serialized.append(
            {
                "owner": serialize_definition(owner),

                "controller": serialize_definition(controller),

                "geometry_alias": resolution.geometry_alias,

                "target_identifier": resolution.target_identifier,

                "target_definition": serialize_definition(
                    resolution.target_definition,
                ),

                "target_source": resolution.target_source,

                "status": resolution.status,

                "activation_condition": resolution.activation_condition,

                "geometry_expression_location": serialize_source_location(
                    controller,
                    controller.json_path + ("geometry",),
                ),

                "owner_geometry_binding_location": (
                    serialize_source_location(
                        owner,
                        owner.json_path
                        + (
                            "geometry",
                            resolution.geometry_alias,
                        ),
                    )
                    if (
                            owner is not None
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

                        "array_location": serialize_source_location(
                            controller,
                            controller.json_path
                            + (
                                "arrays",
                                "geometries",
                                selection.identifier,
                            ),
                        ),

                        "selected_item_location": (
                            serialize_source_location(
                                controller,
                                controller.json_path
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


def serialize_geometry_issues(
    result: InspectionResult,
) -> list[dict[str, Any]]:
    """Serialize geometry-analysis issues."""

    return [
        {
            "controller": serialize_definition(issue.controller),
            "expression": issue.expression,
            "message": issue.message,
            "position": issue.position,

            "source_location": serialize_source_location(
                issue.controller,
                issue.controller.json_path + ("geometry",),
            ),
        }
        for issue in result.geometry_analysis.issues
    ]


def inspection_to_dict(
    result: InspectionResult,
) -> dict[str, Any]:
    """Convert an inspection result into a JSON-compatible dictionary."""

    index = result.index
    vanilla_index = result.vanilla.index

    definitions_by_kind = {
        kind: index.count(kind)
        for kind in sorted(index.definitions)
    }

    duplicates = serialize_duplicates(index)

    geometry_resolutions = serialize_geometry_resolutions(result)
    geometry_issues = serialize_geometry_issues(result)

    geometry_statuses = status_counts(
        result.geometry_analysis.resolutions,
    )

    controllers_with_geometry = [
        controller
        for controller in index.definitions_of("render_controller")
        if "geometry" in controller.data
    ]

    subpacks = sorted(
        {
            document.subpack
            for document in index.documents
            if document.subpack is not None
        },
    )

    total_definitions = sum(
        definitions_by_kind.values(),
    )

    return {
        "schema_version": SCHEMA_VERSION,

        "generated_at": datetime.now(
            timezone.utc,
        ).isoformat(),

        # -----------------------------------------------------
        # Pack metadata
        # -----------------------------------------------------

        "resource_pack": {
            "root": str(index.root),
            "discovered_json_files": index.discovered_files,
            "parsed_json_files": len(index.documents),
            "parse_failures": index.parse_failures,
            "subpacks": subpacks,

            "documents": [
                serialize_document(document)
                for document in index.documents
            ],
        },

        "vanilla_resource_pack": {
            "root": str(result.vanilla.root),
            "min_engine_version": list(
                result.vanilla.engine_version,
            ),
            "discovered_json_files": vanilla_index.discovered_files,
            "parsed_json_files": len(vanilla_index.documents),
            "parse_failures": vanilla_index.parse_failures,
            "indexing_issues": len(vanilla_index.issues),
        },

        # -----------------------------------------------------
        # Summary
        # -----------------------------------------------------

        "summary": {
            "total_definitions": total_definitions,
            "definitions_by_kind": definitions_by_kind,

            "references": {
                "total": len(index.references),
                "by_status": status_counts(index.references),
            },

            "animation_controller_transitions": (
                len(index.transitions)
            ),

            "animation_alias_resolutions": {
                "total": len(index.animation_alias_resolutions),
                "by_status": status_counts(
                    index.animation_alias_resolutions,
                ),
            },

            "molang_expressions": len(index.molang_uses),

            "duplicate_identifier_groups": len(duplicates),

            "indexing_issues": len(index.issues),

            "vanilla_indexing_issues": len(vanilla_index.issues),

            "render_controller_geometry": {
                "controllers_with_geometry": len(
                    controllers_with_geometry,
                ),
                "possible_selections": len(
                    geometry_resolutions,
                ),
                "by_status": geometry_statuses,
                "issues": len(geometry_issues),
            },
        },

        # -----------------------------------------------------
        # Indexed resources
        # -----------------------------------------------------

        "definitions": serialize_definitions(index),

        "references": serialize_references(index),

        "state_transitions": serialize_transitions(index),

        "animation_alias_resolutions": (
            serialize_animation_alias_resolutions(index)
        ),

        "molang_uses": serialize_molang_uses(index),

        "vanilla_molang_uses": serialize_molang_uses(
            vanilla_index,
        ),

        "duplicates": duplicates,

        "issues": serialize_issues(index),

        "vanilla_issues": serialize_issues(vanilla_index),

        # -----------------------------------------------------
        # Analysis results
        # -----------------------------------------------------

        "analyses": {
            "molang_validation": serialize_molang_validation(
                result.molang_validation,
            ),

            "vanilla_molang_validation": serialize_molang_validation(
                result.vanilla_molang_validation,
            ),

            "render_controller_geometry": {
                "resolutions": geometry_resolutions,
                "issues": geometry_issues,
            },
        },
    }


def write_json_report(
    result: InspectionResult,
    output_path: Path,
) -> Path:
    """
    Write a JSON report atomically.

    A temporary file is written in the destination directory.
    os.replace() then replaces the destination only after the
    complete report has been written successfully.
    """

    output_path = Path(output_path).expanduser()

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

        os.replace(
            temporary_path,
            output_path,
        )

        return output_path

    except Exception:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass

        raise
