"""Core data models used throughout ResourcePackAnalyzer."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

JsonPath = tuple[str | int, ...]


@dataclass(slots=True, frozen=True)
class ParseIssue:
    """A problem encountered while reading or indexing a document."""

    path: str
    message: str
    severity: str = "error"


@dataclass(slots=True)
class JsonDocument:
    """A successfully parsed JSON or JSONC document."""

    path: Path
    relative_path: str
    data: Any
    subpack: str | None = None


@dataclass(slots=True)
class ResourceDefinition:
    """
    A resource definition extracted from a JSON document.

    A single document may contain several definitions.

    For example, an animations file may contain hundreds of
    named animation definitions.
    """

    kind: str
    identifier: str
    document: JsonDocument
    json_path: JsonPath
    data: dict[str, Any]


@dataclass(slots=True)
class ResourceReference:
    """A relationship between two resources."""

    source: ResourceDefinition
    target_identifier: str
    relationship: str

    target_kind: str | None = None
    context: str | None = None

    status: str = "unresolved"

    condition: str | None = None

    # Resource pack or vanilla, depending on where resolution found
    # the target definition.
    resolution_source: str | None = None

    # Exact location of the referenced value in the source document.
    json_path: JsonPath | None = None


@dataclass(slots=True)
class StateTransition:
    """A transition between two animation-controller states."""

    controller: ResourceDefinition
    source_state: str
    target_state: str
    condition: str

    json_path: JsonPath | None = None


@dataclass(slots=True)
class AnimationAliasResolution:
    """Resolve a controller-state animation alias in an owner context."""

    owner: ResourceDefinition
    controller: ResourceDefinition

    state_name: str
    alias: str

    target_identifier: str | None
    target_kind: str | None

    condition: str | None = None

    status: str = "unresolved"

    # Original controller-state alias location.
    json_path: JsonPath | None = None


@dataclass(slots=True)
class MolangUse:
    """
    A Molang expression discovered in a resource definition.

    json_paths contains the original locations contributing to this
    expression. It normally contains one path, but a reconstructed
    multi-entry entity script can contain several.
    """

    source: ResourceDefinition

    purpose: str
    expression: str

    context: str | None = None

    json_paths: tuple[JsonPath, ...] = ()

    # False when an expression reconstructed from an entity script
    # contains an unclosed or malformed brace scope.
    script_complete: bool = True


@dataclass(slots=True)
class ResourcePackIndex:
    """
    All information extracted from one resource pack.

    A target pack and a vanilla pack each have their own instance.
    Vanilla definitions are never inserted into the target index.
    """

    root: Path

    discovered_files: int = 0
    parse_failures: int = 0

    documents: list[JsonDocument] = field(default_factory=list)

    # kind -> identifier -> definitions
    #
    # Lists are intentional: multiple definitions may share an
    # identifier in different files or subpacks.
    definitions: dict[
        str,
        dict[str, list[ResourceDefinition]],
    ] = field(default_factory=dict)

    references: list[ResourceReference] = field(default_factory=list)

    transitions: list[StateTransition] = field(default_factory=list)

    animation_alias_resolutions: list[
        AnimationAliasResolution
    ] = field(default_factory=list)

    molang_uses: list[MolangUse] = field(default_factory=list)

    issues: list[ParseIssue] = field(default_factory=list)

    def add_document(self, document: JsonDocument) -> None:
        """Register a successfully parsed document."""

        self.documents.append(document)

    def add_definition(self, definition: ResourceDefinition) -> None:
        """Register a resource definition."""

        by_kind = self.definitions.setdefault(
            definition.kind,
            {},
        )

        by_identifier = by_kind.setdefault(
            definition.identifier,
            [],
        )

        by_identifier.append(definition)

    def find(
        self,
        kind: str,
        identifier: str,
    ) -> list[ResourceDefinition]:
        """Find definitions matching a kind and identifier."""

        return self.definitions.get(kind, {}).get(identifier, [])

    def definitions_of(
        self,
        kind: str,
    ) -> list[ResourceDefinition]:
        """Return every definition belonging to a resource kind."""

        by_identifier = self.definitions.get(kind, {})

        return [
            definition
            for definitions in by_identifier.values()
            for definition in definitions
        ]

    def count(self, kind: str) -> int:
        """
        Count definitions without constructing a flattened list.

        This is used frequently when producing summaries.
        """

        by_identifier = self.definitions.get(kind, {})

        return sum(
            len(definitions)
                for definitions in by_identifier.values()
        )

    def duplicate_identifiers(
        self,
        kind: str,
    ) -> dict[str, int]:
        """Return identifiers with multiple definitions."""

        by_identifier = self.definitions.get(kind, {})

        return {
            identifier: len(definitions)
            for identifier, definitions in by_identifier.items()
            if len(definitions) > 1
        }

    def add_issue(
        self,
        path: str,
        message: str,
        severity: str = "error",
    ) -> None:
        """Register a parsing or indexing issue."""

        self.issues.append(
            ParseIssue(
                path=path,
                message=message,
                severity=severity,
            ),
        )
