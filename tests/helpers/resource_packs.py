"""Helpers for constructing temporary Bedrock resource packs."""

from __future__ import annotations

import json

from pathlib import Path
from typing import Any


def write_json(
    root: Path,
    relative_path: str,
    data: Any,
) -> Path:
    """Write a JSON document and create its parent directories."""

    path = root / relative_path

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open(
            "w",
            encoding="utf-8",
            newline="\n",
    ) as file:
        json.dump(
            data,
            file,
            indent=2,
            ensure_ascii=False,
        )

    return path


def write_text(
    root: Path,
    relative_path: str,
    content: str,
) -> Path:
    """Write a text file and create its parent directories."""

    path = root / relative_path

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    path.write_text(
        content,
        encoding="utf-8",
    )

    return path


def write_manifest(
    root: Path,
    *,
    engine_version: list[int] | tuple[int, int, int] | str = (1, 20, 0),
    name: str = "Test Resource Pack",
) -> Path:
    """Create a minimal valid Bedrock resource-pack manifest."""

    manifest_version = (
        list(engine_version)
        if isinstance(engine_version, tuple)
        else engine_version
    )

    return write_json(
        root,
        "manifest.json",
        {
            "format_version": 2,
            "header": {
                "name": name,
                "description": "Automated test fixture",
                "uuid": "11111111-1111-4111-8111-111111111111",
                "version": [1, 0, 0],
                "min_engine_version": manifest_version,
            },
            "modules": [
                {
                    "type": "resources",
                    "uuid": "22222222-2222-4222-8222-222222222222",
                    "version": [1, 0, 0],
                },
            ],
        },
    )


def write_geometry(
    root: Path,
    *identifiers: str,
    relative_path: str = "models/geometries.json",
) -> Path:
    """Write modern geometry definitions."""

    return write_json(
        root,
        relative_path,
        {
            "minecraft:geometry": [
                {
                    "description": {
                        "identifier": identifier,
                    },
                    "bones": [],
                }
                for identifier in identifiers
            ],
        },
    )


def write_entity(
    root: Path,
    identifier: str,
    *,
    geometries: dict[str, str] | None = None,
    animations: dict[str, str] | None = None,
    render_controllers: list[Any] | None = None,
    scripts: dict[str, Any] | None = None,
    relative_path: str | None = None,
) -> Path:
    """Write a minimal client-entity definition."""

    if relative_path is None:
        filename = identifier.replace(":", "_")
        relative_path = f"entity/{filename}.json"

    description = {
        "identifier": identifier,
        "geometry": geometries or {},
        "animations": animations or {},
        "render_controllers": render_controllers or [],
        "scripts": scripts or {},
    }

    return write_json(
        root,
        relative_path,
        {
            "minecraft:client_entity": {
                "description": description,
            },
        },
    )


def write_render_controller(
    root: Path,
    identifier: str,
    geometry_expression: str,
    *,
    arrays: dict[str, Any] | None = None,
    relative_path: str = "render_controllers/test.json",
) -> Path:
    """Write a render-controller definition."""

    definition = {
        "geometry": geometry_expression,
    }

    if arrays is not None:
        definition["arrays"] = arrays

    return write_json(
        root,
        relative_path,
        {
            "render_controllers": {
                identifier: definition,
            },
        },
    )


def write_animation_controller(
    root: Path,
    identifier: str,
    states: dict[str, Any],
    *,
    relative_path: str = "animation_controllers/test.json",
) -> Path:
    """Write an animation-controller definition."""

    return write_json(
        root,
        relative_path,
        {
            "animation_controllers": {
                identifier: {
                    "states": states,
                },
            },
        },
    )
