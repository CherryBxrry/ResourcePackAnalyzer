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

    Supports both:
        [1, 26, 70]
        "1.26.70"

    Returns:
        (1, 26, 70)
    """

    # Manifest format using a SemVer string.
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

    # Traditional manifest format using an integer array.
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
        f"{field_name} must be either three non-negative integers "
        'such as [1, 20, 0], or a version string such as "1.20.0".'
    )


def read_manifest_engine_version(root: Path) -> tuple[int, int, int]:
    """Read header.min_engine_version from a resource-pack manifest."""

    manifest_path = root / "manifest.json"

    if not manifest_path.is_file():
        raise VanillaResourcePackError(
            f"Resource pack has no manifest.json: {root}"
        )

    try:
        with manifest_path.open("r", encoding="utf-8-sig") as file:
            manifest = json.load(file)

    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VanillaResourcePackError(
            f"Could not read resource-pack manifest {manifest_path}: {exc}"
        ) from exc

    if not isinstance(manifest, dict):
        raise VanillaResourcePackError(
            f"Resource-pack manifest must contain a JSON object: {manifest_path}"
        )

    header = manifest.get("header")

    if not isinstance(header, dict):
        raise VanillaResourcePackError(
            f"Resource-pack manifest has no valid header: {manifest_path}"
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
    """
    Validate and index a separately supplied vanilla resource pack.

    The vanilla pack is never merged into the primary resource-pack index.
    """

    root = Path(root).expanduser().resolve()

    if not root.is_dir():
        raise VanillaResourcePackError(
            f"Vanilla resource-pack directory does not exist: {root}"
        )

    vanilla_engine_version = read_manifest_engine_version(root)

    if vanilla_engine_version > required_engine_version:
        required = ".".join(map(str, required_engine_version))
        actual = ".".join(map(str, vanilla_engine_version))

        raise VanillaResourcePackError(
            "The supplied vanilla resource pack is not compatible with "
            "the add-on's declared minimum engine version. "
            f"Add-on minimum: {required}; "
            f"vanilla pack minimum: {actual}."
        )

    index = build_index(root)

    return VanillaResourcePack(
        root=root,
        engine_version=vanilla_engine_version,
        index=index,
    )