"""Data models for render-controller geometry analysis."""

from __future__ import annotations

from dataclasses import dataclass

from ...models import ResourceDefinition
from ...parsers import Expression


@dataclass(frozen=True, slots=True)
class GeometryBranchCondition:
    """A condition that must evaluate to true or false for a branch."""

    expression: Expression
    expected: bool


@dataclass(frozen=True, slots=True)
class GeometryArraySelection:
    """A possible selection from a render-controller geometry array."""

    identifier: str
    index_expression: Expression
    selected_index: int | None


@dataclass(frozen=True, slots=True)
class GeometryResolution:
    """Resolve a geometry selection in one owner's context."""

    owner: ResourceDefinition | None
    controller: ResourceDefinition

    geometry_alias: str | None

    target_identifier: str | None
    target_definition: ResourceDefinition | None

    status: str

    target_source: str | None = None

    activation_condition: str | None = None

    conditions: tuple[GeometryBranchCondition, ...] = ()

    array_selections: tuple[GeometryArraySelection, ...] = ()


@dataclass(frozen=True, slots=True)
class GeometryIssue:
    """A problem encountered during geometry analysis."""

    controller: ResourceDefinition
    expression: str
    message: str

    position: int | None = None


@dataclass(frozen=True, slots=True)
class GeometryAnalysis:
    """Complete geometry-analysis result for one target pack."""

    resolutions: tuple[GeometryResolution, ...]
    issues: tuple[GeometryIssue, ...]


@dataclass(frozen=True, slots=True)
class GeometryCandidate:
    """An unresolved possible geometry selection."""

    geometry_alias: str | None

    conditions: tuple[GeometryBranchCondition, ...]

    array_selections: tuple[GeometryArraySelection, ...]

    status: str | None = None
