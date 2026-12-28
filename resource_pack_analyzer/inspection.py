import logging
import time

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .analysis import (
    RenderControllerGeometryAnalysis,
    analyze_render_controller_geometry,
)
from .indexer import build_index
from .models import ResourcePackIndex

logger = logging.getLogger(__name__)

ProgressCallback = Callable[
    [str, int, int | None],
    None,
]


@dataclass(frozen=True, slots=True)
class InspectionResult:
    """All results produced by inspecting a resource pack."""

    index: ResourcePackIndex

    render_controller_geometry: RenderControllerGeometryAnalysis


def inspect_resource_pack(
    root: Path,
    progress_callback: ProgressCallback | None = None,
) -> InspectionResult:
    """
    Build the resource-pack index and run supported analyses.

    This function does not print results or write reports.
    Those responsibilities belong to the CLI and reporting modules.
    """

    started_at = time.monotonic()

    logger.info(
        "Starting resource-pack inspection: %s",
        root,
    )

    # ---------------------------------------------------------
    # Indexing and reference resolution
    # ---------------------------------------------------------

    index = build_index(
        root,
        progress_callback=progress_callback,
    )

    # ---------------------------------------------------------
    # Render-controller geometry analysis
    # ---------------------------------------------------------

    geometry_stage = "Analyzing render-controller geometry"

    if progress_callback is not None:
        progress_callback(
            geometry_stage,
            0,
            1,
        )

    geometry_started_at = time.monotonic()

    geometry_analysis = analyze_render_controller_geometry(index)

    geometry_duration = time.monotonic() - geometry_started_at

    if progress_callback is not None:
        progress_callback(
            geometry_stage,
            1,
            1,
        )

    logger.info(
        (
            "Render-controller geometry analysis complete: "
            "selections=%d, issues=%d, duration=%.2fs"
        ),
        len(geometry_analysis.resolutions),
        len(geometry_analysis.issues),
        geometry_duration,
    )

    logger.info(
        "Resource-pack inspection completed in %.2f seconds.",
        time.monotonic() - started_at,
    )

    return InspectionResult(
        index=index,
        render_controller_geometry=geometry_analysis,
    )
