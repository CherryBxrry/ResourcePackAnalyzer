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
    """All results produced by inspecting a resource pack."""

    index: ResourcePackIndex
    vanilla: VanillaResourcePack
    render_controller_geometry: RenderControllerGeometryAnalysis


def inspect_resource_pack(
    root: Path,
    vanilla_root: Path,
    progress_callback: ProgressCallback | None = None,
) -> InspectionResult:
    """
    Build the add-on and vanilla indexes and run supported analyses.

    The two indexes remain separate. Vanilla is only used as a fallback.
    """

    started_at = time.monotonic()

    root = Path(root).expanduser().resolve()
    vanilla_root = Path(vanilla_root).expanduser().resolve()

    logger.info(
        "Starting resource-pack inspection: %s",
        root,
    )

    if not root.is_dir():
        raise NotADirectoryError(root)

    # ---------------------------------------------------------
    # Validate engine compatibility
    # ---------------------------------------------------------

    required_engine_version = read_manifest_engine_version(root)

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

    logger.info(
        "Vanilla resource pack loaded: root=%s, min_engine_version=%s",
        vanilla.root,
        ".".join(map(str, vanilla.engine_version)),
    )

    # ---------------------------------------------------------
    # Build the add-on index with vanilla fallback
    # ---------------------------------------------------------

    index = build_index(
        root,
        progress_callback=progress_callback,
        fallback_index=vanilla.index,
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

    geometry_analysis = analyze_render_controller_geometry(
        index,
        fallback_index=vanilla.index,
    )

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
        vanilla=vanilla,
        render_controller_geometry=geometry_analysis,
    )
