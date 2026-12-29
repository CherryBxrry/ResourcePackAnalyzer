from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class ParseIssue:
    """A problem encountered while reading a resource-pack file."""

    path: str
    message: str
    severity: str = "error"


@dataclass(slots=True)
class JsonDocument:
    """A successfully parsed JSON file."""

    path: Path
    relative_path: str
    data: Any
    subpack: str | None = None


@dataclass(slots=True)
class ResourceDefinition:
    """
    An individual resource definition inside a JSON document.

    A single document can contain multiple definitions.
    For example, an animations JSON file can contain hundreds
    of individual animations.
    """

    kind: str
    identifier: str
    document: JsonDocument

    # Location of the definition inside the JSON structure.
    # For example: ("animations", "animation.example.walk")
    json_path: tuple[str | int, ...]

    # The actual definition data, not the entire JSON document.
    data: dict[str, Any]


@dataclass(slots=True)
class ResourceReference:
    """A reference from one resource to another."""

    source: ResourceDefinition
    target_identifier: str
    relationship: str
    target_kind: str | None = None
    context: str | None = None
    status: str = "unresolved"
    condition: str | None = None
    resolution_source: str | None = None


@dataclass(slots=True)
class StateTransition:
    """A transition between animation-controller states."""

    controller: ResourceDefinition
    source_state: str
    target_state: str
    condition: str


@dataclass(slots=True)
class AnimationAliasResolution:
    """Resolve a controller-state alias in an owning entity's context."""

    owner: ResourceDefinition
    controller: ResourceDefinition
    state_name: str
    alias: str
    target_identifier: str | None
    target_kind: str | None
    condition: str | None = None
    status: str = "unresolved"


@dataclass(slots=True)
class MolangUse:
    """A Molang expression found in a resource definition."""

    source: ResourceDefinition
    purpose: str
    expression: str
    context: str | None = None

    # JSON paths to every original value contributing to this expression.
    #
    # Normally there is one path. Coalesced entity script expressions
    # may have several paths because a logical expression can span
    # multiple JSON array entries.
    #
    # Paths are rooted at the JSON document.
    json_paths: tuple[tuple[str | int, ...], ...] = ()


@dataclass(slots=True)
class ResourcePackIndex:
    """Central index of everything discovered in a resource pack."""

    root: Path

    # Number of JSON paths discovered, including files that could not be parsed.
    discovered_files: int = 0

    # Files that failed during JSON reading/parsing, not structural warnings.
    parse_failures: int = 0

    documents: list[JsonDocument] = field(default_factory=list)

    # kind -> identifier -> definitions
    #
    # We deliberately store lists because multiple definitions
    # can share the same identifier in different files/subpacks.
    definitions: dict[
        str,
        dict[str, list[ResourceDefinition]],
    ] = field(default_factory=dict)

    # Entity-specific resolutions of animation-controller state aliases.
    animation_alias_resolutions: list[AnimationAliasResolution] = field(
        default_factory=list,
    )

    references: list[ResourceReference] = field(default_factory=list)

    transitions: list[StateTransition] = field(default_factory=list)

    molang_uses: list[MolangUse] = field(default_factory=list)

    issues: list[ParseIssue] = field(default_factory=list)

    def add_definition(self, definition: ResourceDefinition) -> None:
        """Add a resource definition to the index."""

        kind_index = self.definitions.setdefault(
            definition.kind,
            {},
        )

        identifier_index = kind_index.setdefault(
            definition.identifier,
            [],
        )

        identifier_index.append(definition)

    def find(
        self,
        kind: str,
        identifier: str,
    ) -> list[ResourceDefinition]:
        """Find all definitions matching a kind and identifier."""

        return self.definitions.get(kind, {}).get(identifier, [])

    def definitions_of(self, kind: str) -> list[ResourceDefinition]:
        """Return every definition of a particular resource kind."""

        resources = self.definitions.get(kind, {})

        return [
            definition
            for definitions in resources.values()
            for definition in definitions
        ]

    def count(self, kind: str) -> int:
        """Count definitions, including duplicate identifiers."""

        return len(self.definitions_of(kind))

    def duplicate_identifiers(self, kind: str) -> dict[str, int]:
        """Return identifiers defined more than once."""

        resources = self.definitions.get(kind, {})

        return {
            identifier: len(definitions)
            for identifier, definitions in resources.items()
            if len(definitions) > 1
        }
