"""Vanilla resource-pack loading and compatibility."""

from __future__ import annotations

import json
import re

from dataclasses import dataclass
from pathlib import Path

from .indexer import build_index
from .models import ResourcePackIndex


class VanillaResourcePackError(ValueError):
    """Raised when a vanilla resource pack is invalid or incompatible."""


@dataclass(frozen=True, slots=True)
class VanillaResourcePack:
    """A validated vanilla resource pack and its independent index."""

    root: Path
    engine_version: tuple[int, int, int]
    index: ResourcePackIndex


def parse_engine_version(
    value: object,
    *,
    field_name: str,
) -> tuple[int, int, int]:
    """
    Parse a Bedrock engine version.

    Supported forms:

        [1, 26, 70]

        "1.26.70"
    """

    if isinstance(value, str):
        match = re.fullmatch(
            r"([0-9]+)\.([0-9]+)\.([0-9]+)",
            value.strip(),
        )

        if match is not None:
            return tuple(
                int(part)
                    for part in match.groups()
            )

    elif (
            isinstance(value, list)
            and len(value) == 3
            and all(
        isinstance(part, int)
        and not isinstance(part, bool)
        and part >= 0
                for part in value
    )
    ):
        return tuple(value)

    raise VanillaResourcePackError(
        f"{field_name} must be three non-negative integers "
        'such as [1, 20, 0], or a version string such as "1.20.0".',
    )


def read_manifest_engine_version(
    root: Path,
) -> tuple[int, int, int]:
    """Read header.min_engine_version from manifest.json."""

    manifest_path = root / "manifest.json"

    if not manifest_path.is_file():
        raise VanillaResourcePackError(
            f"Resource pack has no manifest.json: {root}",
        )

    try:
        with manifest_path.open(
                "r",
                encoding="utf-8-sig",
        ) as file:
            manifest = json.load(file)

    except (
            OSError,
            UnicodeDecodeError,
            json.JSONDecodeError,
    ) as exc:
        raise VanillaResourcePackError(
            f"Could not read manifest {manifest_path}: {exc}",
        ) from exc

    if not isinstance(manifest, dict):
        raise VanillaResourcePackError(
            f"Manifest must contain a JSON object: {manifest_path}",
        )

    header = manifest.get("header")

    if not isinstance(header, dict):
        raise VanillaResourcePackError(
            f"Manifest has no valid header: {manifest_path}",
        )

    return parse_engine_version(
        header.get("min_engine_version"),
        field_name=f"{manifest_path}: header.min_engine_version",
    )


def load_vanilla_resource_pack(
    root: Path,
    *,
    required_engine_version: tuple[int, int, int],
) -> VanillaResourcePack:
    """Validate and index an independent vanilla resource pack."""

    root = Path(root).expanduser().resolve()

    if not root.is_dir():
        raise VanillaResourcePackError(
            f"Vanilla resource-pack directory does not exist: {root}",
        )

    engine_version = read_manifest_engine_version(root)

    if engine_version > required_engine_version:
        required = ".".join(map(str, required_engine_version))
        actual = ".".join(map(str, engine_version))

        raise VanillaResourcePackError(
            "The supplied vanilla resource pack requires a newer "
            "Minecraft engine version than the add-on declares. "
            f"Add-on minimum: {required}; "
            f"vanilla pack minimum: {actual}.",
        )

    # This index is built independently.
    index = build_index(root)

    return VanillaResourcePack(
        root=root,
        engine_version=engine_version,
        index=index,
    )
