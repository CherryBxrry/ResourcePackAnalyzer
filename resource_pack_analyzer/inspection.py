"""Complete resource-pack inspection orchestration."""

from __future__ import annotations

import logging
import time

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .analysis import (
    GeometryAnalysis,
    MolangValidationAnalysis,
    analyze_molang,
    analyze_render_controller_geometry,
)
from .indexer import build_index
from .models import ResourcePackIndex
from .vanilla import (
    VanillaResourcePack,
    load_vanilla_resource_pack,
    read_manifest_engine_version,
)

logger = logging.getLogger(__name__)

ProgressCallback = Callable[
    [str, int, int | None],
    None,
]


@dataclass(frozen=True, slots=True)
class InspectionResult:
    """Complete result of inspecting a resource pack."""

    index: ResourcePackIndex

    vanilla: VanillaResourcePack

    molang_validation: MolangValidationAnalysis

    vanilla_molang_validation: MolangValidationAnalysis

    geometry_analysis: GeometryAnalysis


def inspect_resource_pack(
    root: Path,
    vanilla_root: Path,
    progress_callback: ProgressCallback | None = None,
) -> InspectionResult:
    """
    Inspect a target resource pack against a vanilla reference pack.

    Target and vanilla indexes remain independent. Vanilla is used
    only as a fallback during target reference resolution and geometry
    resolution.
    """

    started_at = time.monotonic()

    root = Path(root).expanduser().resolve()
    vanilla_root = Path(vanilla_root).expanduser().resolve()

    if not root.is_dir():
        raise NotADirectoryError(root)

    logger.info(
        "Starting inspection: %s",
        root,
    )

    # ---------------------------------------------------------
    # Load target engine requirement
    # ---------------------------------------------------------

    required_engine_version = read_manifest_engine_version(root)

    # ---------------------------------------------------------
    # Load and index vanilla
    # ---------------------------------------------------------

    if progress_callback is not None:
        progress_callback(
            "Loading vanilla resource pack",
            0,
            1,
        )

    vanilla = load_vanilla_resource_pack(
        vanilla_root,
        required_engine_version=required_engine_version,
    )

    if progress_callback is not None:
        progress_callback(
            "Loading vanilla resource pack",
            1,
            1,
        )

    # ---------------------------------------------------------
    # Build target index with vanilla fallback
    # ---------------------------------------------------------

    index = build_index(
        root,
        progress_callback=progress_callback,
        fallback_index=vanilla.index,
    )

    # ---------------------------------------------------------
    # Validate Molang
    # ---------------------------------------------------------

    if progress_callback is not None:
        progress_callback(
            "Validating Molang expressions",
            0,
            2,
        )

    validation_started_at = time.monotonic()

    molang_validation = analyze_molang(index)

    if progress_callback is not None:
        progress_callback(
            "Validating Molang expressions",
            1,
            2,
        )

    vanilla_molang_validation = analyze_molang(
        vanilla.index,
    )

    if progress_callback is not None:
        progress_callback(
            "Validating Molang expressions",
            2,
            2,
        )

    logger.info(
        (
            "Molang validation complete: "
            "target_occurrences=%d, "
            "target_unique=%d, "
            "target_failed=%d, "
            "vanilla_occurrences=%d, "
            "vanilla_unique=%d, "
            "vanilla_failed=%d, "
            "duration=%.2fs"
        ),
        molang_validation.total_occurrences,
        molang_validation.unique_expressions,
        molang_validation.failed_occurrences,
        vanilla_molang_validation.total_occurrences,
        vanilla_molang_validation.unique_expressions,
        vanilla_molang_validation.failed_occurrences,
        time.monotonic() - validation_started_at,
    )

    # ---------------------------------------------------------
    # Analyse render-controller geometry
    # ---------------------------------------------------------

    if progress_callback is not None:
        progress_callback(
            "Analysing render-controller geometry",
            0,
            1,
        )

    geometry_started_at = time.monotonic()

    geometry_analysis = analyze_render_controller_geometry(
        index,
        fallback_index=vanilla.index,
    )

    logger.info(
        (
            "Geometry analysis complete: "
            "selections=%d, "
            "issues=%d, "
            "duration=%.2fs"
        ),
        len(geometry_analysis.resolutions),
        len(geometry_analysis.issues),
        time.monotonic() - geometry_started_at,
    )

    if progress_callback is not None:
        progress_callback(
            "Analysing render-controller geometry",
            1,
            1,
        )

    # ---------------------------------------------------------
    # Complete inspection
    # ---------------------------------------------------------

    result = InspectionResult(
        index=index,
        vanilla=vanilla,
        molang_validation=molang_validation,
        vanilla_molang_validation=vanilla_molang_validation,
        geometry_analysis=geometry_analysis,
    )

    logger.info(
        "Inspection completed in %.2f seconds.",
        time.monotonic() - started_at,
    )

    return result
